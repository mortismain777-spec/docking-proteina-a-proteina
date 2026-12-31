"""Importación y selección explícita de proteínas; las tareas lentas no bloquean Tk."""

from __future__ import annotations
import csv
import io
import json
import queue
import re
import threading
import uuid
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from docking_matrix.pipeline import write_json
from docking_matrix.project_paths import PROJECT_ROOT
from docking_matrix.structures.data_fetcher import StructureFetcher
from docking_matrix.structures.sequences import parse_fasta, SequenceResolver, mutate
from docking_matrix.structures.universal import UniversalStructureManager
from docking_matrix.structures.workspace_inputs import excel_entries, matrix_group, resolve_excel_entry

WORKSPACE_SOURCES = ("Preferencias", "alphafold", "pdb", "swissmodel", "colabfold", "esmfold2")


class StructureWorkspace(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Obtener estructuras · secuencias, NCBI y variantes")
        self.geometry(
            f"{min(1100,self.winfo_screenwidth()-80)}x{min(860,self.winfo_screenheight()-100)}"
        )
        self.records, self.models, self.candidates_list, self.ranges = {}, {}, [], {}
        self.states = {}
        self.groups = {}
        self.messages, self.cancel = queue.Queue(), threading.Event()
        self.busy = False
        # Fuera del repositorio: FASTA y modelos del usuario nunca se publican con el código.
        self.session_dir = PROJECT_ROOT / "runs" / ("estructuras_" + uuid.uuid4().hex[:12])
        self.session_dir.mkdir(parents=True)
        self.fetcher = StructureFetcher(
            self.session_dir,
            int(app.taxon.get() or 9606),
            cache_directory=PROJECT_ROOT / "pdb_cache",
            provider_order=app.provider_defaults["provider_order"],
            use_structure_cache=app.provider_defaults["use_structure_cache"],
            allow_fallback=app.allow_fallback.get(),
            continue_provider_errors=app.provider_defaults["continue_provider_errors"],
            callback=lambda event: self.messages.put(("log", event.get("text", ""))),
            stop=self.cancel,
        )
        from docking_matrix.structures.colab_remote import configuration

        self.manager = UniversalStructureManager(self.fetcher, configuration(app.preferences))
        canvas = tk.Canvas(self, highlightthickness=0)
        scroll = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.configure(yscrollcommand=scroll.set)
        panel = ttk.Frame(canvas, padding=12)
        interior = canvas.create_window((0, 0), window=panel, anchor="nw")
        panel.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(interior, width=event.width))
        ttk.Label(
            panel,
            text="Pega identificadores (uno por línea) o FASTA. Para un genoma: NCBI_GENOME:accesión#ALL_CDS.",
        ).pack(anchor="w")
        self.input = tk.Text(panel, height=5, wrap="none")
        self.input.pack(fill="x")
        options = ttk.Frame(panel)
        options.pack(fill="x", pady=5)
        self.role, self.category, self.organism, self.taxid, self.filter, self.variants = [
            tk.StringVar(value=v) for v in ("ligando", "A", "", "", "", "")
        ]
        for label, variable, width in (
            ("Grupo", self.role, 10),
            ("Categoría", self.category, 8),
            ("Organismo opcional", self.organism, 20),
            ("TaxID opcional", self.taxid, 9),
        ):
            ttk.Label(options, text=label).pack(side="left", padx=2)
            if variable is self.role or variable is self.category:
                ttk.Combobox(
                    options,
                    textvariable=variable,
                    values=(
                        ["ligando", "receptor"]
                        if variable is self.role
                        else ["A", "B", "C", "control"]
                    ),
                    state="readonly",
                    width=width,
                ).pack(side="left")
            else:
                ttk.Entry(options, textvariable=variable, width=width).pack(side="left")
        ttk.Button(options, text="Aplicar grupo/categoría", command=self.assign_group).pack(
            side="left", padx=4
        )
        bar = ttk.Frame(panel)
        bar.pack(fill="x")
        for label, command in (
            ("Leer entrada", self.resolve),
            ("Cargar FASTA", self.load_fasta),
            ("Cargar Excel", self.load_excel),
            ("Cargar GenBank", self.load_genbank),
            ("Importar PDB", self.import_pdb),
        ):
            ttk.Button(bar, text=label, command=command).pack(side="left", padx=3)
        ttk.Label(bar, text="Filtrar CDS/nombre:").pack(side="left")
        ttk.Entry(bar, textvariable=self.filter, width=24).pack(side="left")
        self.filter.trace_add("write", lambda *args: self.render())
        self.table = ttk.Treeview(
            panel,
            columns=("name", "mutations", "range", "role", "category", "origin", "organism",
                     "taxid", "length", "coverage", "state"),
            show="headings",
            height=7,
            selectmode="extended",
        )
        for col, label, width in (
            ("name", "Proteína", 165),
            ("mutations", "Variante", 82),
            ("range", "Intervalo", 78),
            ("role", "Grupo", 82),
            ("category", "Categoría", 68),
            ("origin", "Fuente de secuencia", 125),
            ("organism", "Organismo", 150),
            ("taxid", "TaxID", 65),
            ("length", "Residuos", 70),
            ("coverage", "Cobertura", 70),
            ("state", "Estructura / pLDDT", 240),
        ):
            self.table.heading(col, text=label)
            self.table.column(col, width=width)
        self.table.pack(fill="both", expand=True, pady=(6, 0))
        columns_scroll = ttk.Scrollbar(panel, orient="horizontal", command=self.table.xview)
        self.table.configure(xscrollcommand=columns_scroll.set)
        columns_scroll.pack(fill="x", pady=(0, 6))
        actions = ttk.Frame(panel)
        actions.pack(fill="x")
        for label, command in (
            ("Ver secuencia", self.preview),
            ("Buscar modelos", self.search),
            ("Buscar en todas las bases", self.search_all),
            ("Obtener estructuras", self.fetch),
            ("Asignar PDB", self.local_pdb),
            ("Exportar FASTA", self.export_fasta),
        ):
            ttk.Button(actions, text=label, command=command).pack(side="left", padx=2)
        source_row = ttk.Frame(panel)
        source_row.pack(fill="x", pady=(0, 4))
        ttk.Label(source_row, text="Fuente:").pack(side="left")
        saved_source = app.preferences.get("workspace_source")
        self.provider = tk.StringVar(
            value=saved_source if saved_source in WORKSPACE_SOURCES else "Preferencias"
        )
        ttk.Combobox(
            source_row,
            textvariable=self.provider,
            values=WORKSPACE_SOURCES,
            state="readonly",
            width=13,
        ).pack(side="left")
        ttk.Button(source_row, text="Recordar esta fuente", command=self.remember_source).pack(
            side="left", padx=4
        )
        changes = ttk.Frame(panel)
        changes.pack(fill="x", pady=5)
        ttk.Label(changes, text="Mutaciones (secuencia completa; ej. A1V,G5D):").pack(side="left")
        ttk.Entry(changes, textvariable=self.variants, width=22).pack(side="left")
        ttk.Button(changes, text="Crear variante", command=self.variant).pack(side="left", padx=4)
        ttk.Button(
            changes,
            text="ColabFold en Google Colab",
            command=self.colab_request,
        ).pack(side="left")
        ttk.Button(changes, text="Abrir solicitud Colab", command=self.open_colab_request).pack(
            side="left", padx=3
        )
        regions = ttk.Frame(panel)
        regions.pack(fill="x", pady=4)
        self.region_start, self.region_end = tk.StringVar(), tk.StringVar()
        ttk.Label(regions, text="Dominio para seleccionadas (vacío = completo): inicio").pack(
            side="left"
        )
        ttk.Entry(regions, textvariable=self.region_start, width=6).pack(side="left")
        ttk.Label(regions, text="fin").pack(side="left")
        ttk.Entry(regions, textvariable=self.region_end, width=6).pack(side="left")
        ttk.Button(regions, text="Aplicar intervalo", command=self.set_range).pack(
            side="left", padx=4
        )
        imports = ttk.Frame(panel)
        imports.pack(fill="x", pady=3)
        self.import_source = tk.StringVar(value="Local")
        ttk.Label(
            imports, text="Origen del PDB importado (si se conoce; declaración del usuario):"
        ).pack(side="left")
        ttk.Combobox(
            imports,
            textvariable=self.import_source,
            values=["Local", "AlphaFold", "ColabFold", "ESMFold", "ESMFold2"],
            state="readonly",
            width=13,
        ).pack(side="left")
        self.candidate_table = ttk.Treeview(
            panel,
            columns=("protein", "id", "source", "identity", "coverage", "quality"),
            show="headings",
            height=4,
        )
        for col, label, width in (
            ("protein", "Proteína", 155),
            ("id", "Modelo", 155),
            ("source", "Origen", 250),
            ("identity", "Identidad", 100),
            ("coverage", "Cobertura", 100),
            ("quality", "Confianza", 200),
        ):
            self.candidate_table.heading(col, text=label)
            self.candidate_table.column(col, width=width)
        self.candidate_table.pack(fill="x")
        ttk.Button(
            panel,
            text="Descargar modelo seleccionado (sólo secuencia exacta)",
            command=self.fetch_candidate,
        ).pack(anchor="w", pady=4)
        self.status = tk.StringVar(
            value="Selecciona las proteínas que incorporarás. Buscar/obtener modelos envía la secuencia al proveedor elegido."
        )
        ttk.Label(panel, textvariable=self.status, wraplength=1040).pack(anchor="w", pady=4)
        self.log = tk.Text(panel, height=3, wrap="word", state="disabled")
        self.log.pack(fill="x")
        footer = ttk.Frame(panel)
        footer.pack(fill="x", pady=5)
        ttk.Button(
            footer, text="Añadir seleccionadas a la matriz", command=self.add_to_matrix
        ).pack(side="right")
        ttk.Button(footer, text="Detener tarea", command=self.cancel.set).pack(side="left")
        ttk.Button(
            footer, text="Ver carpeta de modelos", command=lambda: app.open_folder(self.session_dir)
        ).pack(side="left")
        ttk.Button(footer, text="Abrir PDB en visor", command=self.open_model).pack(side="left")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(150, self.poll)

    def close(self):
        self.cancel.set()
        if self.busy:
            self.closing = True
            self.status.set(
                "Deteniendo la tarea antes de cerrar; se conservan archivos y registros…"
            )
            return
        self.destroy()

    def run(self, operation, completed):
        if self.busy:
            return
        self.busy = True
        self.cancel.clear()
        self.status.set("Procesando…")

        def work():
            try:
                self.messages.put(("done", (completed, operation())))
            except Exception as exc:
                self.messages.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.messages.get_nowait()
                if kind == "done":
                    self.busy = False
                    callback, result = value
                    try:
                        callback(result)
                    except Exception as exc:
                        messagebox.showerror("No se pudo continuar", str(exc), parent=self)
                elif kind == "error":
                    self.busy = False
                    self.status.set(value)
                    messagebox.showerror("Revisar entrada o proveedor", value, parent=self)
                elif kind == "state":
                    key, state = value
                    self.states[key] = state
                    self.render()
                else:
                    self.log.config(state="normal")
                    self.log.insert("end", str(value) + "\n")
                    self.log.see("end")
                    self.log.config(state="disabled")
        except queue.Empty:
            pass
        if getattr(self, "closing", False) and not self.busy:
            self.destroy()
            return
        if self.winfo_exists():
            self.after(150, self.poll)

    def put_records(self, records):
        for record in records:
            if (
                record.sha256 in self.records
                and record.to_dict() != self.records[record.sha256].to_dict()
            ):
                self.messages.put(
                    (
                        "log",
                        f"Secuencia duplicada: {record.name}. Se conserva la anotación de {self.records[record.sha256].name}; revisa organismo y procedencia antes de incorporarla.",
                    )
                )
            self.records.setdefault(record.sha256, record)
        self.render()
        self.status.set(
            f"{len(records)} secuencias leídas; {len(self.records)} únicas. Ninguna predicción se inicia sin pulsar Obtener estructuras."
        )

    def render(self):
        selected = set(self.table.selection())
        self.table.delete(*self.table.get_children())
        text = self.filter.get().casefold()
        for key, record in self.records.items():
            name = " | ".join(
                v for v in (record.name, record.protein_id, record.locus_tag, record.gene) if v
            )
            if text and text not in (name + record.annotation).casefold():
                continue
            model = self.models.get(key, {})
            interval = self.ranges.get(key)
            group, category = self.groups.get(key, ("Sin asignar", ""))
            state = (
                self.states.get(key)
                or f"{model.get('structure_source','Sin modelo')} · pLDDT={model.get('mean_plddt','NA')}"
            )
            self.table.insert(
                "",
                "end",
                iid=key,
                values=(
                    name,
                    ", ".join(record.mutations) or "Original",
                    f"{interval[0]}–{interval[1]}" if interval else "Completo",
                    group,
                    category,
                    record.source,
                    record.organism,
                    record.taxid or "",
                    len(record.sequence),
                    model.get("coverage", ""),
                    state,
                ),
            )
            if key in selected:
                self.table.selection_add(key)

    def selected(self):
        keys = list(self.table.selection())
        if not keys:
            raise ValueError("Selecciona una o varias proteínas de la tabla.")
        return keys

    def assign_group(self):
        def apply():
            group = matrix_group(self.role.get(), self.category.get())
            keys = self.selected()
            for key in keys:
                self.groups[key] = group
            self.render()
            self.status.set(f"Grupo y categoría guardados para {len(keys)} filas.")

        self.guard(apply)

    def load_excel(self):
        def start():
            path = filedialog.askopenfilename(parent=self, filetypes=[("Excel", "*.xlsx")])
            if not path:
                return

            def work():
                resolved = []
                seen = {}
                for line, item in excel_entries(path):
                    if self.cancel.is_set():
                        raise InterruptedError("Carga de Excel detenida.")
                    try:
                        record, group, interval = resolve_excel_entry(self.manager.resolver, item)
                        if record.sha256 in seen:
                            if seen[record.sha256] != (group, interval):
                                raise ValueError("La secuencia ya figura en el Excel con otro grupo o intervalo.")
                            continue
                        seen[record.sha256] = (group, interval)
                        resolved.append((record, group, interval))
                    except (ValueError, OSError, KeyError, RuntimeError) as exc:
                        self.messages.put(("log", f"Excel, fila {line}: {exc}"))
                return resolved

            def done(rows):
                for record, group, interval in rows:
                    key = record.sha256
                    if group:
                        self.groups[key] = group
                    if self.ranges.get(key) != interval:
                        self.models.pop(key, None)
                        self.states.pop(key, None)
                    if interval:
                        self.ranges[key] = interval
                    else:
                        self.ranges.pop(key, None)
                self.put_records([record for record, _, _ in rows])
                self.status.set(f"{len(rows)} proteínas leídas del Excel. Revisa el registro si faltan filas.")

            self.run(work, done)

        self.guard(start)

    def guard(self, operation):
        try:
            if not self.busy:
                return operation()
        except Exception as exc:
            messagebox.showerror("Revisar selección", str(exc), parent=self)

    def resolve(self):
        def start():
            text = self.input.get("1.0", "end").strip()
            organism, taxid = self.organism.get().strip(), self.taxid.get().strip()
            if taxid and (not taxid.isdigit() or int(taxid) <= 0):
                raise ValueError("TaxID debe ser positivo o vacío.")

            def work():
                if text.startswith(">"):
                    records = parse_fasta(text)
                    for r in records:
                        r.organism, r.taxid = organism, int(taxid) if taxid else None
                    return records
                records = []
                for identifier in text.splitlines():
                    if self.cancel.is_set():
                        raise InterruptedError("Lectura detenida.")
                    if not identifier.strip():
                        continue
                    if identifier.upper().startswith(
                        "NCBI_GENOME:"
                    ) and identifier.upper().endswith("#ALL_CDS"):
                        records.extend(self.manager.resolver.genome(identifier[12:].split("#")[0]))
                    else:
                        records.append(
                            self.manager.resolver.resolve(
                                {"identificador": identifier, "organismo": organism, "taxid": taxid}
                            )
                        )
                return records

            self.run(work, self.put_records)

        self.guard(start)

    def load_fasta(self):
        path = filedialog.askopenfilename(
            parent=self, filetypes=[("FASTA", "*.fasta *.fa *.faa"), ("Todos", "*.*")]
        )
        if path:
            self.input.delete("1.0", "end")
            self.input.insert("1.0", Path(path).read_text(encoding="utf-8-sig"))
            self.resolve()

    def load_genbank(self):
        path = filedialog.askopenfilename(
            parent=self, filetypes=[("GenBank", "*.gb *.gbk *.genbank"), ("Todos", "*.*")]
        )
        if path:

            def work():
                from Bio import SeqIO

                issues = []
                records = [
                    r
                    for entry in SeqIO.parse(path, "genbank")
                    for r in SequenceResolver.cds_from_record(entry, issues)
                ]
                for issue in issues:
                    self.messages.put(
                        ("log", "CDS no incorporada: " + json.dumps(issue, ensure_ascii=False))
                    )
                return records

            self.run(work, self.put_records)

    def item(self, key):
        r = self.records[key]
        role, category = self.groups.get(key, ("ligando", ""))
        label = re.sub(
            r"[^A-Za-z0-9_.-]+", "_", r.protein_id or r.name.split(" ")[0] or "proteina"
        )[:28]
        item = {
            "tipo": role,
            "identificador": "SEQ:" + label + "_" + r.sha256[:12],
            "nombre_comun": r.name or r.accession or key[:12],
            "categoria": category,
            "secuencia": r.sequence,
            "organismo": r.organism,
            "taxid": str(r.taxid or ""),
            "metadatos_secuencia": json.dumps(r.to_dict(), ensure_ascii=False),
        }
        if key in self.ranges:
            item.update(residuo_inicio=self.ranges[key][0], residuo_fin=self.ranges[key][1])
        return item

    def colab_request(self):
        def prepare():
            from docking_matrix.structures.colab_handoff import prepare_request
            from docking_matrix.ui.colab_dialog import show_colab_request

            key = self.selected()[0]
            path = prepare_request(
                self.session_dir,
                self.records[key],
                self.ranges.get(key),
                self.app.preferences.get("colabfold_notebook_url"),
            )
            self.remember_colab_request(path)
            show_colab_request(self, path)
            self.status.set(
                "Solicitud Colab preparada; copia la secuencia y ejecuta el cuaderno manualmente."
            )

        self.guard(prepare)

    def open_colab_request(self):
        def open_previous():
            from docking_matrix.ui.colab_dialog import show_colab_request

            previous = Path(
                self.app.preferences.get(
                    "last_colabfold_request", str(self.session_dir / "colab_request.json")
                )
            )
            path = filedialog.askopenfilename(
                parent=self,
                title="Solicitud Colab guardada",
                initialdir=str(previous.parent),
                initialfile=previous.name,
                filetypes=[("Solicitud", "*.json")],
            )
            if path:
                show_colab_request(self, Path(path))
                self.remember_colab_request(Path(path))

        self.guard(open_previous)

    def remember_colab_request(self, path):
        self.app.preferences["last_colabfold_request"] = str(path)
        write_json(PROJECT_ROOT / "user_settings.json", self.app.preferences)

    def remember_source(self):
        selected = self.provider.get()
        updated = {**self.app.preferences, "workspace_source": selected}
        try:
            write_json(PROJECT_ROOT / "user_settings.json", updated)
        except OSError as exc:
            messagebox.showerror("No se guardó la fuente", str(exc), parent=self)
            return
        self.app.preferences = updated
        messagebox.showinfo("Fuente guardada", f"La ventana volverá a abrir con {selected}.", parent=self)

    def preview(self):
        def show():
            r = self.records[self.selected()[0]]
            win = tk.Toplevel(self)
            win.title("Secuencia y procedencia")
            text = tk.Text(win, width=90, height=25, wrap="word")
            text.pack()
            text.insert(
                "1.0", r.fasta() + "\n" + json.dumps(r.to_dict(), indent=2, ensure_ascii=False)
            )
            text.config(state="disabled")

        self.guard(show)

    def search(self):
        provider = self.provider.get()
        self.search_sources((provider if provider in ("alphafold", "pdb", "swissmodel") else "alphafold",))

    def search_all(self):
        self.search_sources(("alphafold", "pdb", "swissmodel"))

    def search_sources(self, providers):
        def start():
            keys = self.selected()

            def show(candidates):
                self.candidates_list = candidates
                self.candidate_table.delete(*self.candidate_table.get_children())
                for i, (key, _, c) in enumerate(candidates):
                    self.candidate_table.insert(
                        "",
                        "end",
                        iid=str(i),
                        values=(
                            self.records[key].name,
                            c["id"],
                            c["origin_provider"],
                            c.get("identity"),
                            c.get("coverage"),
                            f"{c.get('confidence_type')} {c.get('confidence')}",
                        ),
                    )
                self.status.set(
                    f"{len(candidates)} candidatos; la descarga verificará secuencia y cobertura atómica. No se aceptan homólogos como sustitutos."
                )

            def work():
                candidates = []
                for key in keys:
                    record = self.records[key]
                    interval = self.ranges.get(key)
                    for provider in providers:
                        if self.cancel.is_set():
                            raise InterruptedError("Búsqueda detenida.")
                        try:
                            for candidate in self.manager.candidates(record, provider, interval):
                                candidates.append((key, interval, candidate))
                        except InterruptedError:
                            raise
                        except (ValueError, OSError, KeyError, RuntimeError) as exc:
                            self.messages.put(("log", f"{record.name} / {provider}: {exc}"))
                return candidates

            self.run(work, show)

        self.guard(start)

    def fetch(self):
        def start():
            from docking_matrix.structures.colab_remote import configuration

            self.manager.colabfold = configuration(self.app.preferences)
            keys = self.selected()
            items = {key: self.item(key) for key in keys}
            provider = self.provider.get()
            from docking_matrix.structures.colab_handoff import preferred_mode

            if provider == "colabfold" and preferred_mode(self.app.preferences) == "google_colab":
                self.colab_request()
                return
            order = (
                list(self.app.provider_defaults["provider_order"])
                if provider == "Preferencias"
                else [provider]
            )
            self.fetcher.allow_fallback = self.app.allow_fallback.get()
            if not self.fetcher.allow_fallback and provider not in ("Preferencias", "alphafold"):
                raise ValueError(
                    "Las fuentes alternativas están desactivadas en la ventana principal; actívalas para usar este proveedor."
                )
            self.fetcher.provider_order = order
            self.fetcher.use_structure_cache = self.app.provider_defaults["use_structure_cache"]
            self.fetcher.continue_provider_errors = self.app.provider_defaults["continue_provider_errors"]

            def work():
                results = {}
                for key in keys:
                    self.messages.put(("state", (key, "Recuperando/prediciendo…")))
                    try:
                        results[key] = self.manager.fetch(items[key])
                    except InterruptedError:
                        self.messages.put(("state", (key, "Detenida; puedes reintentar")))
                        raise
                    except Exception as exc:
                        self.messages.put(("state", (key, "Fallida: " + str(exc))))
                        self.messages.put(("log", f"{items[key]['nombre_comun']}: {exc}"))
                return results

            self.run(work, self.got_models)

        self.guard(start)

    def fetch_candidate(self):
        def start():
            selected = self.candidate_table.selection()
            if not selected:
                raise ValueError("Selecciona un modelo de la tabla inferior.")
            key, interval, candidate = self.candidates_list[int(selected[0])]
            if self.ranges.get(key) != interval:
                raise ValueError("El intervalo cambió. Vuelve a buscar modelos para esa fila.")
            item = self.item(key)
            item["modelo_id"] = candidate["id"]
            self.fetcher.provider_order = [candidate["provider"]]
            if not self.fetcher.allow_fallback and candidate["provider"] != "alphafold":
                raise ValueError("Activa las fuentes alternativas en la ventana principal.")
            self.run(lambda: {key: self.manager.fetch(item)}, self.got_models)

        self.guard(start)

    def got_models(self, models):
        self.models.update(models)
        for key in models:
            self.states.pop(key, None)
        self.render()
        self.status.set(
            f"{len(models)} modelos obtenidos. Selecciona proteínas y pulsa Añadir seleccionadas a la matriz. Los originales están en {self.session_dir}."
        )

    def local_pdb(self):
        def start():
            key = self.selected()[0]
            item = self.item(key)
            path = filedialog.askopenfilename(parent=self, filetypes=[("PDB", "*.pdb")])
            if path:
                source = self.import_source.get()
                self.run(
                    lambda: {key: self.annotate_import(self.manager.fetch(item, path), source)},
                    self.got_models,
                )

        self.guard(start)

    @staticmethod
    def annotate_import(result, source):
        if source != "Local":
            from docking_matrix.structures.structure_cache import pdb_info

            result.update(
                structure_source=source,
                provider_id={
                    "AlphaFold": "alphafold",
                    "ColabFold": "colabfold",
                    "ESMFold": "esmfold",
                    "ESMFold2": "esmfold2",
                }[source],
                prediction_method=source + "; importación manual, origen declarado por el usuario",
                user_declared_provider=True,
            )
            result.update(
                {k: v for k, v in pdb_info(result["path"], source).items() if k != "sequence"}
            )
        return result

    def import_pdb(self):
        def start():
            path = filedialog.askopenfilename(parent=self, filetypes=[("PDB", "*.pdb")])
            if not path:
                return
            source = self.import_source.get()

            def work():
                import gemmi
                from docking_matrix.structures.structure_cache import AA
                from docking_matrix.structures.sequences import ProteinSequence

                structure = gemmi.read_pdb(path)
                if len(structure) != 1:
                    raise ValueError("Selecciona un PDB de un único modelo.")
                records, models = [], {}
                try:
                    for chain in structure[0]:
                        sequence = "".join(
                            AA.get(r.name, "X")
                            for r in chain
                            if r.het_flag == "A" and r.find_atom("CA", "*")
                        )
                        if not sequence:
                            continue
                        r = ProteinSequence(
                            sequence, name=Path(path).stem + "_" + chain.name, source="PDB local"
                        )
                        r.warnings.append(
                            "Secuencia derivada de residuos observados en PDB; puede faltar parte de la proteína original. Revisa el constructo."
                        )
                        self.fetcher.chains = chain.name
                        item = {
                            "identificador": "SEQ:" + r.sha256[:24],
                            "secuencia": sequence,
                            "nombre_comun": r.name,
                            "metadatos_secuencia": json.dumps(r.to_dict(), ensure_ascii=False),
                        }
                        result = self.annotate_import(self.manager.fetch(item, path), source)
                        records.append(r)
                        models[r.sha256] = result
                finally:
                    self.fetcher.chains = ""
                if not records:
                    raise ValueError("No hay cadenas proteicas con Cα utilizables.")
                return records, models

            def done(result):
                records, models = result
                self.put_records(records)
                self.got_models(models)

            self.run(work, done)

        self.guard(start)

    def export_fasta(self):
        def save():
            keys = self.selected()
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".fasta")
            if path:
                from docking_matrix.structures.sequence_models import selected_sequence

                entries = []
                for key in keys:
                    sequence, start = selected_sequence(self.records[key], self.ranges.get(key))
                    entries.append(f">seq_{key[:16]}_{start}_{start+len(sequence)-1}\n{sequence}\n")
                Path(path).write_text("".join(entries), encoding="ascii")

        self.guard(save)

    def variant(self):
        self.guard(
            lambda: self.put_records(
                [mutate(self.records[self.selected()[0]], self.variants.get())]
            )
        )

    def set_range(self):
        def apply():
            from docking_matrix.structures.sequence_models import selected_sequence

            keys = self.selected()
            start, end = self.region_start.get().strip(), self.region_end.get().strip()
            interval = (int(start), int(end)) if start or end else None
            for key in keys:
                selected_sequence(self.records[key], interval)
            for key in keys:
                if interval:
                    self.ranges[key] = interval
                else:
                    self.ranges.pop(key, None)
                self.models.pop(key, None)
                self.states.pop(key, None)
            self.status.set(
                "Intervalo aplicado; se conserva el modelo anterior en disco, pero debes obtener uno correspondiente al nuevo intervalo."
            )
            self.render()

        self.guard(apply)

    def open_model(self):
        def show():
            import subprocess

            model = self.models.get(self.selected()[0])
            if not model:
                raise ValueError("Primero obtén o asigna una estructura para esa proteína.")
            executable = self.app.preferences.get("viewer", "")
            if not Path(executable).is_file():
                executable = filedialog.askopenfilename(
                    parent=self, title="Selecciona el ejecutable de PyMOL o ChimeraX"
                )
            if executable:
                subprocess.Popen([executable, model["path"]], cwd=str(Path(model["path"]).parent))

        self.guard(show)

    def add_to_matrix(self):
        def add():
            if self.app.busy:
                raise ValueError("Espera a que termine la tarea de la ventana principal.")
            keys = self.selected()
            if any(key not in self.groups for key in keys):
                raise ValueError("Aplica grupo/categoría en las filas seleccionadas antes de añadirlas.")
            reader = csv.DictReader(io.StringIO(self.app.editor.get("1.0", "end")))
            existing = list(reader)
            fields = list(
                reader.fieldnames or ["tipo", "identificador", "nombre_comun", "categoria"]
            )
            for key in keys:
                item = self.item(key)
                if key in self.models:
                    model = self.models[key]
                    item.update(
                        pdb_local=model["path"],
                        modelo_metadatos=json.dumps(model, ensure_ascii=False),
                    )
                existing = [
                    row for row in existing
                    if (row.get("identificador") or "").casefold() != item["identificador"].casefold()
                ]
                existing.append(item)
                fields.extend(k for k in item if k not in fields)
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            writer.writerows(existing)
            self.app.set_text(output.getvalue())
            self.status.set(
                f"{len(keys)} proteínas incorporadas al CSV. Revisa grupo/categoría y prepara un lote nuevo en la ventana principal."
            )

        self.guard(add)
