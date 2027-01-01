"""Preparación, cálculo local/servidor, modelos y avisos de escritorio."""

from __future__ import annotations
import csv
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from docking_matrix.monitoring.desktop_notify import notify
from docking_matrix.engines.job_runner import BatchRunner, accepted, latest_jobs
from docking_matrix.engines.local_engine import LocalEngine
from docking_matrix.pipeline import Pipeline, protein_key, protein_label, read_inputs, write_json
from docking_matrix.monitoring.result_monitor import running, start_monitor
from docking_matrix.results.results_parser import COLUMNS, export
from docking_matrix.provider_settings import (
    PROVIDERS,
    DEFAULT_ORDER,
    validate_order,
    policy_from_config,
)

from docking_matrix.project_paths import PROJECT_ROOT as ROOT, EXAMPLES_DIR, DOCS_DIR
from docking_matrix.ui.layout import build_layout
from docking_matrix.ui.provider_dialog import show_provider_settings
from docking_matrix.structures.colab_remote import configuration as colab_configuration

STATE_LABELS = {
    "preparado": "Listo para ejecutar",
    "enviado": "Aceptado por HDOCK",
    "completado": "Score disponible",
    "pendiente_o_formato_desconocido": "Sin tabla de score todavía",
    "error_envio": "Falló el envío",
    "error_consulta": "Falló la consulta",
    "error_local": "Falló el cálculo local",
}


class App(tk.Tk):
    def __init__(self, allow_fallback=True):
        super().__init__()
        self.title("Docking Matrix · Proteína–proteína")
        self.geometry(
            f"{min(1240,self.winfo_screenwidth()-80)}x{min(800,self.winfo_screenheight()-100)}"
        )
        self.minsize(980, min(680, self.winfo_screenheight() - 100))
        self.pipeline, self.local, self.runner = None, {}, None
        self.events, self.stop_event = queue.Queue(), threading.Event()
        self.busy, self.actions, self.last_refresh = False, [], 0
        self.preferences = {}
        self.initial_fallback = bool(allow_fallback)
        try:
            self.preferences = json.loads((ROOT / "user_settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        try:
            self.provider_defaults = {
                "provider_order": validate_order(
                    [p for p in self.preferences.get("provider_order", DEFAULT_ORDER) if p != "esmfold"]
                    or list(DEFAULT_ORDER)
                ),
                "use_structure_cache": bool(self.preferences.get("use_structure_cache", True)),
                "continue_provider_errors": bool(
                    self.preferences.get("continue_provider_errors", True)
                ),
            }
        except ValueError:
            self.provider_defaults = {
                "provider_order": list(DEFAULT_ORDER),
                "use_structure_cache": True,
                "continue_provider_errors": True,
            }
        self.protocol("WM_DELETE_WINDOW", self.close_app)
        self._build()
        self.after(200, self.poll)

    def button(self, parent, text, command, grid=None):
        button = ttk.Button(parent, text=text, command=command)
        if grid:
            button.grid(row=grid[0], column=grid[1], padx=3, pady=3, sticky="w")
        else:
            button.pack(side="left", padx=3, pady=3)
        self.actions.append(button)
        return button

    def _build(self):
        """Construye la interfaz mediante los componentes de ui.layout."""
        build_layout(self)

    def current_mode(self):
        return "local" if self.mode.get().startswith("Este equipo") else "server"

    def open_provider_settings(self):
        """Abre el diálogo de prioridad de fuentes sin iniciar descargas."""
        show_provider_settings(self)

    def open_structure_workspace(self):
        """Abre importación universal sin modificar el lote que está ejecutándose."""
        from docking_matrix.ui.structure_workspace import StructureWorkspace

        if not self.busy:
            StructureWorkspace(self)

    def show_provenance(self):
        if not self.require_batch():
            return
        row = self.selected_row()
        if row is None:
            return
        sections = []
        import pandas as pd

        def display(value):
            return "No disponible" if value is None or pd.isna(value) or value == "" else str(value)

        for role in ("Ligando", "Receptor"):
            sections.append(
                f"{role}: {row[role]}\nFuente: {display(row['Fuente_'+role])}\nMétodo: {display(row['Metodo_'+role])}\nOrigen: {display(row['Origen_'+role])}\npLDDT: {display(row['pLDDT_'+role])}\nOtras métricas: {display(row['Calidad_'+role])}"
            )
        messagebox.showinfo(
            "Procedencia de las estructuras",
            "\n\n".join(sections)
            + "\n\nLa fuente de la estructura es independiente del motor de docking elegido.",
        )

    def mode_changed(self):
        local = self.current_mode() == "local"
        (self.cloud_frame if local else self.local_frame).pack_forget()
        (self.local_frame if local else self.cloud_frame).pack(fill="x", pady=8, after=self.modebar)
        self.run_button.config(
            text="Calcular pares en este equipo" if local else "Enviar pares a HDOCK"
        )
        for button in self.cloud_actions:
            button.config(state="disabled" if local else "normal")
        self.refresh()

    def guarded(self, operation):
        """Presenta errores de una acción de interfaz sin cerrar la ventana."""
        try:
            return operation()
        except Exception as exc:
            messagebox.showerror("No se pudo continuar", str(exc))

    def set_text(self, text):
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)

    def load_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv"), ("Todos", "*.*")])
        if path:

            def operation():
                source = Path(path).resolve()
                reader = csv.DictReader(io.StringIO(source.read_text(encoding="utf-8-sig")))
                rows = list(reader)
                for row in rows:
                    if (row.get("pdb_local") or "").strip():
                        local = Path(row["pdb_local"].strip()).expanduser()
                        row["pdb_local"] = str(
                            local if local.is_absolute() else source.parent / local
                        )
                output = io.StringIO()
                writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
                writer.writeheader()
                writer.writerows(rows)
                self.set_text(output.getvalue())

            self.guarded(operation)

    def example(self):
        self.set_text((EXAMPLES_DIR / "ejemplo_entrada.csv").read_text(encoding="utf-8-sig"))

    def paste_dialog(self):
        window = tk.Toplevel(self)
        window.title("Pegar proteínas · una por línea")
        panel = ttk.Frame(window, padding=12)
        panel.pack()
        widgets = []
        for col, title in enumerate(
            ("Ligandos: UniProt ID, gen o nombre", "Receptores: UniProt ID, gen o nombre")
        ):
            ttk.Label(panel, text=title).grid(row=0, column=col)
            widget = tk.Text(panel, width=39, height=12)
            widget.grid(row=1, column=col, padx=5)
            widgets.append(widget)

        def add():
            stream = io.StringIO()
            writer = csv.writer(stream)
            for kind, widget in zip(("ligando", "receptor"), widgets):
                for name in widget.get("1.0", "end").splitlines():
                    if name.strip():
                        writer.writerow(
                            [kind, name.strip(), name.strip(), "A" if kind == "receptor" else ""]
                        )
            self.editor.insert("end", "\n" + stream.getvalue())
            window.destroy()

        ttk.Button(panel, text="Añadir al CSV", command=add).grid(
            row=2, column=0, columnspan=2, pady=8
        )

    def local_dialog(self):
        def operation():
            items = (
                self.pipeline.config["proteins"]
                if self.pipeline
                else read_inputs(self.editor.get("1.0", "end"))
            )
            window = tk.Toplevel(self)
            window.title("Asignar PDB propio")
            keys = {protein_label(p): protein_key(p) for p in items}
            variable = tk.StringVar(value=protein_label(items[0]))
            ttk.Label(window, text="Selecciona la proteína y su estructura:", padding=10).pack()
            ttk.Combobox(
                window, textvariable=variable, values=list(keys), state="readonly", width=52
            ).pack(padx=12)

            def assign():
                path = filedialog.askopenfilename(parent=window, filetypes=[("PDB", "*.pdb")])
                if not path:
                    return
                key = keys[variable.get()]
                if self.pipeline and key in self.pipeline.config["structures"]:
                    messagebox.showinfo(
                        "Estructura fijada",
                        "Crea un lote nuevo para cambiar una estructura preparada.",
                    )
                    return
                self.local[key] = str(Path(path).resolve())
                if self.pipeline:
                    self.pipeline.config["local_pdb"][key] = self.local[key]
                    self.pipeline.save()
                self.local_label.config(text=f"PDB propios asignados: {len(self.local)}")
                window.destroy()

            ttk.Button(window, text="Elegir PDB…", command=assign).pack(pady=10)

        self.guarded(operation)

    def pick_script(self):
        path = filedialog.askopenfilename(filetypes=[("Python", "*.py")])
        if path:
            self.script.set(path)

    def pick_python(self):
        path = filedialog.askopenfilename(title="Python con pandas y Playwright")
        if path:
            self.python.set(path)

    def pick_tools(self):
        path = filedialog.askdirectory(title="Carpeta con hdock y createpl")
        if path:
            self.tool_directory.set(path)

    def local_guide(self):
        window = tk.Toplevel(self)
        window.title("Instalación del motor local y licencia")
        window.geometry("900x650")
        text = tk.Text(window, wrap="word", font=("Segoe UI", 11))
        text.pack(fill="both", expand=True, padx=12, pady=12)
        text.insert("1.0", (DOCS_DIR / "es" / "motor-local.md").read_text(encoding="utf-8"))
        text.config(state="disabled")
        ttk.Button(
            window,
            text="Abrir licencia oficial",
            command=lambda: webbrowser.open(
                "https://github.com/huang-laboratory/HDOCKlite/blob/main/LICENSE.txt"
            ),
        ).pack(pady=8)

    def check_local(self):
        tools, distribution = self.tool_directory.get(), self.distribution.get()

        def work():
            info = LocalEngine(tools, distribution).check()
            self.events.put({"kind": "message", "text": "Motor local disponible: " + str(info)})

        self.run_task(work, "Comprobando WSL y ejecutables…")

    def require_batch(self):
        if self.pipeline is None:
            messagebox.showinfo(
                "Selecciona un lote", "Prepara las proteínas o abre un lote guardado."
            )
            return False
        return True

    def prepare(self):
        """Recoge opciones visibles y crea un lote antes de iniciar preparación en segundo plano."""

        def operation():
            items = read_inputs(self.editor.get("1.0", "end"))
            taxon = int(self.taxon.get())
            if taxon <= 0:
                raise ValueError("El TaxID debe ser un entero positivo.")
            parent = filedialog.askdirectory(title="Dónde guardar un lote nuevo")
            if not parent:
                return
            folder = Path(parent) / datetime.now().strftime("lote_%Y%m%d_%H%M%S")
            region = "extracellular" if self.region.get().startswith("Región") else "full"
            self.pipeline = Pipeline.create(
                folder,
                items,
                taxon,
                dict(self.local),
                self.dummy.get(),
                self.email.get().strip(),
                albumin=self.albumin.get(),
                region_mode=region,
                allow_fallback=self.allow_fallback.get(),
                **self.provider_defaults,
                colabfold=colab_configuration(self.preferences),
            )
            self.run_task(
                lambda: self.pipeline.prepare(self.events.put, self.stop_event),
                "Descargando y preparando proteínas; todavía no se ejecuta docking…",
            )

        self.guarded(operation)

    def retry_structures(self):
        """Reintenta la preparación del lote abierto conservando las estructuras ya fijadas."""
        if self.require_batch():
            self.pipeline.config["allow_fallback"] = self.allow_fallback.get()
            self.pipeline.save()
            self.run_task(
                lambda: self.pipeline.prepare(self.events.put, self.stop_event),
                "Reintentando preparación fallida…",
            )

    def open_preparation(self):
        if self.require_batch():
            self.open_folder(self.pipeline.directory)

    def open_batch(self):
        """Abre configuración y resultados existentes sin preparar ni reenviar pares."""
        path = filedialog.askdirectory(title="Carpeta que contiene pipeline_config.json")
        if path:

            def operation():
                self.pipeline = Pipeline.load(Path(path))
                self.local = dict(self.pipeline.config["local_pdb"])
                self.allow_fallback.set(self.pipeline.config.get("allow_fallback", False))
                engine = self.pipeline.config.get("engine", {})
                self.script.set(engine.get("script", self.script.get()))
                self.python.set(engine.get("python", self.python.get()))
                self.local_label.config(text=f"PDB propios asignados: {len(self.local)}")
                self.mode.set(
                    "Este equipo · HDOCKlite"
                    if self.pipeline.config.get("active_mode") == "local"
                    else "Servidor HDOCK"
                )
                self.mode_changed()
                self.notebook.select(1)

            self.guarded(operation)

    def settings(self):
        """Valida el número de modelos y el intervalo del monitor."""
        count, interval = int(self.model_count.get()), int(self.minutes.get()) * 60
        if not 1 <= count <= 20 or not 60 <= interval <= 3600:
            raise ValueError("Modelos: 1–20; consulta automática: 1–60 minutos.")
        return count, interval

    def send(self):
        """Inicia el adaptador del motor seleccionado tras validar el lote y sus opciones."""

        def operation():
            if not self.require_batch():
                return
            self.pipeline.verify_structures()
            jobs = self.pipeline.config["jobs"]
            if not jobs:
                raise ValueError("No hay pares preparados. Revisa los errores de preparación.")
            count, interval = self.settings()
            mode = self.current_mode()
            notifications, automatic = self.notifications.get(), self.auto_monitor.get()
            self.pipeline.config["active_mode"] = mode
            self.pipeline.save()
            if mode == "local":
                if not self.academic_license.get():
                    raise ValueError(
                        "Revisa la licencia de HDOCKlite antes de ejecutar el modo local."
                    )
                tools, distribution = self.tool_directory.get(), self.distribution.get()
                self.runner = LocalEngine(tools, distribution, self.events.put)
                self.preferences.update(tools=tools, distribution=distribution)
                write_json(ROOT / "user_settings.json", self.preferences)
                self.pipeline.config.setdefault("local_results", {})

                def work():
                    self.runner.run(
                        jobs,
                        self.pipeline.directory,
                        self.pipeline.config["local_results"],
                        count,
                        self.pipeline.save,
                    )
                    if notifications and not self.stop_event.is_set():
                        completed = sum(
                            r.get("state") == "completado"
                            for r in self.pipeline.config["local_results"].values()
                        )
                        self.events.put(
                            {
                                "kind": "notify",
                                "title": "Lote local terminado",
                                "text": f"{completed} par(es) con resultados locales. Revisa la tabla y los modelos.",
                            }
                        )

                self.run_task(work, "Calculando docking global en este equipo…", mode)
            else:
                script, python, delay, retry = (
                    self.script.get().strip(),
                    self.python.get(),
                    float(self.delay.get()),
                    self.retry.get(),
                )
                if not Path(script).is_file():
                    raise ValueError("Selecciona hdock_batch.py instalado.")
                if not 0 <= delay <= 3600:
                    raise ValueError("Pausa entre envíos inválida.")
                logs = latest_jobs(self.pipeline.directory / "run-log.csv")
                pending = sum(
                    j["jobname"] not in logs or (retry and not accepted(logs[j["jobname"]]))
                    for j in jobs
                )
                if not messagebox.askyesno(
                    "Enviar estructuras a HDOCK",
                    f"Se intentarán {pending} pares sin envío aceptado.\nLos PDB saldrán de este equipo hacia HDOCK. Los ya aceptados se conservan.\n¿Iniciar el envío?",
                ):
                    return
                self.pipeline.config["engine"] = {
                    "script": str(Path(script).resolve()),
                    "python": python,
                    "delay": delay,
                }
                self.pipeline.config["email"] = self.email.get().strip()
                for job in jobs:
                    job["email"] = self.email.get().strip()
                self.pipeline.save()
                self.runner = BatchRunner(script, python, self.pipeline.directory, self.events.put)

                def work():
                    self.runner.run(jobs, delay, retry)
                    if not self.stop_event.is_set():
                        if automatic:
                            start_monitor(self.pipeline.directory, interval, count, notifications)
                        else:
                            self.pipeline.collect(
                                self.events.put, self.stop_event, download_count=count
                            )

                self.run_task(
                    work, "Enviando pares a HDOCK; el cálculo se realiza en el servidor…", mode
                )

        self.guarded(operation)

    def activate_monitor(self):
        def operation():
            if not self.require_batch():
                return
            count, interval = self.settings()
            start_monitor(self.pipeline.directory, interval, count, self.notifications.get())
            self.status.set(
                "Seguimiento activado. Continúa con la ventana cerrada mientras el equipo esté encendido y conectado."
            )

        self.guarded(operation)

    def pause_monitor(self):
        if self.require_batch():
            (self.pipeline.directory / "monitor_stop.request").touch()
            self.status.set(
                "Pausa de seguimiento solicitada. Los cálculos ya enviados siguen en HDOCK."
            )

    def collect(self):
        """Solicita una consulta al monitor activo o inicia una consulta independiente."""

        def operation():
            if not self.require_batch():
                return
            count, _ = self.settings()
            if running(self.pipeline.directory):
                (self.pipeline.directory / "monitor_refresh.request").touch()
                self.status.set(
                    "Consulta solicitada al seguimiento activo; no se enviarán nuevos trabajos."
                )
                return
            self.run_task(
                lambda: self.pipeline.collect(
                    self.events.put, self.stop_event, download_count=count
                ),
                "Consultando HDOCK y descargando modelos…",
                "server",
            )

        self.guarded(operation)

    def run_task(self, operation, status, mode=None):
        """Ejecuta trabajo fuera del hilo Tk y devuelve eventos a la cola de la interfaz."""
        if self.busy:
            return
        self.busy = True
        self.stop_event.clear()
        for button in self.actions:
            button.config(state="disabled")
        self.mode_combo.config(state="disabled")
        self.status.set(status)
        self.notebook.select(1)
        selected_mode = mode or self.current_mode()

        def worker():
            try:
                operation()
                if self.pipeline:
                    export(
                        self.pipeline.table(selected_mode),
                        self.pipeline.directory
                        / ("resumen_local" if selected_mode == "local" else "resumen"),
                    )
            except Exception as exc:
                self.events.put({"kind": "error", "text": str(exc)})
            finally:
                self.events.put({"kind": "done"})

        threading.Thread(target=worker, daemon=True).start()

    def stop(self):
        self.stop_event.set()
        if self.runner:
            self.runner.stop()
        self.status.set(
            "Detención solicitada. La preparación guarda lo completado; una petición en curso puede tardar hasta 300 s. El envío/cálculo activo termina antes de pausar."
        )

    def log(self, text):
        self.console.config(state="normal")
        self.console.insert("end", text + "\n")
        self.console.see("end")
        self.console.config(state="disabled")

    def show_notification(self, title, text):
        ok, error = notify(title, text)
        self.log(
            "Notificación solicitada a Windows."
            if ok
            else "No se pudo solicitar la notificación: " + error
        )

    def test_notification(self):
        self.show_notification(
            "Prueba de Docking Matrix",
            "Las notificaciones avisarán cuando haya resultados disponibles.",
        )

    def poll(self):
        """Consume eventos en el hilo Tk y actualiza botones, mensajes y resultados."""
        try:
            while True:
                event = self.events.get_nowait()
                kind = event["kind"]
                if kind in ("message", "error"):
                    self.log(event["text"])
                    if kind == "error":
                        messagebox.showerror("No se pudo completar la operación", event["text"])
                elif kind == "job":
                    row = event["row"]
                    self.log(
                        f"{row['jobname']} | token={row.get('token','')} | {row.get('error','')}"
                    )
                    self.refresh()
                elif kind == "local_job":
                    self.log(event["name"] + ": " + event["result"]["state"])
                    self.refresh()
                elif kind == "structure_progress":
                    self.progress.config(maximum=event["total"], value=event["completed"])
                elif kind == "result_ready":
                    if self.notifications.get():
                        self.show_notification(
                            "Resultado de HDOCK disponible",
                            event["name"] + ": score disponible; revisa los modelos.",
                        )
                    self.refresh()
                elif kind == "notify":
                    self.show_notification(event["title"], event["text"])
                elif kind == "done":
                    self.busy = False
                    for button in self.actions:
                        button.config(state="normal")
                    self.mode_combo.config(state="readonly")
                    self.status.set(
                        "Operación terminada. Revisa los contadores y cualquier detalle de error."
                    )
                    self.mode_changed()
        except queue.Empty:
            pass
        if self.pipeline and not self.busy and time.monotonic() - self.last_refresh > 5:
            self.refresh()
            self.last_refresh = time.monotonic()
        self.after(200, self.poll)

    def filtered(self):
        """Devuelve la tabla del motor actual aplicando el filtro de categoría visible."""
        frame = self.pipeline.table(self.current_mode())
        return (
            frame[frame["Categoria_Receptor"] == self.category.get()]
            if self.category.get() != "Todas"
            else frame
        )

    def refresh(self):
        """Actualiza contadores y tabla desde el lote sin iniciar envíos ni consultas remotas."""
        if not self.pipeline:
            return
        import pandas as pd

        frame = self.pipeline.table(self.current_mode())
        logs = latest_jobs(self.pipeline.directory / "run-log.csv")
        sent = sum(accepted(logs.get(j["jobname"], {})) for j in self.pipeline.config["jobs"])
        ready = int(frame["Docking_Score"].notna().sum())
        errors = len(self.pipeline.config["errors"]) + int(
            frame["Estado"].str.startswith("error").sum()
        )
        engine_label = "local" if self.current_mode() == "local" else "HDOCK"
        self.counts.set(
            f"Proteínas listas: {len(self.pipeline.config['structures'])} | Pares preparados: {len(frame)} | Pares enviados a HDOCK: {sent}\nResultados listos ({engine_label}): {ready} | Modelos descargados: {int(frame['Modelos_Descargados'].sum())} | Errores: {errors} | Pares omitidos: {len(self.pipeline.config.get('skipped_pairs',[]))}"
        )
        self.progress.config(maximum=max(1, len(frame)), value=ready)
        self.batch_label.config(text="Lote: " + str(self.pipeline.directory))
        path = self.pipeline.directory / "monitor_state.json"
        if path.exists():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
                self.monitor_status.set(
                    f"Seguimiento HDOCK: {state.get('status','')} · Última consulta: {state.get('updated_at','')}"
                    + (
                        " · Aviso: " + state["notification_error"]
                        if state.get("notification_error")
                        else ""
                    )
                )
            except (ValueError, OSError):
                pass
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for _, row in self.filtered().iterrows():
            values = ["" if pd.isna(row[col]) else row[col] for col in COLUMNS]
            for role in ("Ligando", "Receptor"):
                if row["Nombre_" + role]:
                    values[COLUMNS.index(role)] = row["Nombre_" + role]
            values[COLUMNS.index("Estado")] = STATE_LABELS.get(row["Estado"], row["Estado"])
            self.tree.insert(
                "",
                "end",
                iid=row["Jobname"],
                values=values,
                tags=("control",) if row["Categoria_Receptor"] == "control" else (),
            )
        for name in selected:
            if self.tree.exists(name):
                self.tree.selection_add(name)

    def selected_row(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showinfo("Selecciona un par", "Haz clic en una fila de la tabla.")
            return None
        frame = self.filtered()
        return frame[frame["Jobname"] == selection[0]].iloc[0]

    def export_view(self):
        if self.require_batch():
            path = filedialog.asksaveasfilename(
                defaultextension=".csv",
                initialfile="resultados.csv",
                filetypes=[("CSV y Excel", "*.csv")],
            )
            if path:
                self.guarded(lambda: export(self.filtered(), Path(path)))

    def open_result(self):
        if not self.require_batch():
            return
        row = self.selected_row()
        if row is not None:
            from urllib.parse import urlparse

            url = row["URL_Resultado"]
            if urlparse(url).hostname == "hdock.phys.hust.edu.cn":
                webbrowser.open(url)
            else:
                messagebox.showinfo(
                    "Resultado local",
                    "Este cálculo no tiene una página HDOCK. Abre su carpeta de modelos.",
                )

    def open_folder(self, path):
        path = Path(path).resolve()
        if not path.exists():
            messagebox.showinfo("Todavía no disponible", str(path))
            return
        if os.name == "nt":
            os.startfile(str(path))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])

    def open_models(self):
        if self.require_batch():
            row = self.selected_row()
            if row is not None:
                if row["Carpeta_Modelos"]:
                    self.open_folder(row["Carpeta_Modelos"])
                else:
                    messagebox.showinfo(
                        "Modelos pendientes", "Consulta y descarga los resultados primero."
                    )

    def open_viewer(self):
        if not self.require_batch():
            return
        row = self.selected_row()
        if row is None or not row["Carpeta_Modelos"]:
            return
        directory = Path(row["Carpeta_Modelos"])
        files = sorted(
            directory.glob("modelo_*_visor.pdb"), key=lambda p: int(p.name.split("_")[1])
        )
        if not files:
            messagebox.showinfo("Sin modelos", "No hay PDB descargados para este par.")
            return
        executable = self.preferences.get("viewer", "")
        if not Path(executable).is_file():
            candidate = Path("C:/Program Files/ChimeraX 1.12/bin/ChimeraX.exe")
            executable = (
                str(candidate)
                if candidate.is_file()
                else filedialog.askopenfilename(title="Selecciona PyMOL o ChimeraX")
            )
        if executable:
            self.preferences["viewer"] = executable
            write_json(ROOT / "user_settings.json", self.preferences)
            subprocess.Popen([executable, str(files[0])], cwd=str(directory))

    def compare_poses(self):
        if not self.require_batch():
            return
        row = self.selected_row()
        if row is None:
            return
        if not row["Carpeta_Modelos"]:
            messagebox.showinfo("Modelos pendientes", "Descarga los modelos del par antes de compararlos.")
            return
        from docking_matrix.ui.pose_dialog import show_pose_comparison

        self.guarded(lambda: show_pose_comparison(self, row["Carpeta_Modelos"]))

    def compare_conditions(self):
        from docking_matrix.ui.condition_dialog import ConditionDialog

        existing = getattr(self, "condition_window", None)
        if existing is not None and existing.winfo_exists():
            existing.lift()
            return
        self.condition_window = ConditionDialog(self)

    def open_dynamics(self):
        from docking_matrix.ui.dynamics_dialog import show_dynamics

        row = self.selected_row() if self.tree.selection() else None
        self.guarded(lambda: show_dynamics(self, row))

    def compare_md_replicas(self):
        from docking_matrix.ui.dynamics_dialog import show_replica_comparison

        self.guarded(lambda: show_replica_comparison(self))

    def close_app(self):
        """Impide cerrar durante una tarea activa para no perder un token o resultado."""
        if self.busy or any(getattr(child, "busy", None) is True for child in self.winfo_children()):
            messagebox.showinfo(
                "Par activo",
                "Hay una tarea activa. Usa el botón de detener o pausar de esa tarea y espera a que se guarde su progreso.",
            )
        else:
            from docking_matrix.structures.colab_bridge import active_bridge, set_active_bridge

            try:
                active_bridge().close()
            except ValueError:
                pass
            set_active_bridge(None)
            self.destroy()
