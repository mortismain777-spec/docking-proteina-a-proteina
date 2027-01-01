"""Construcción de las tres pestañas; las acciones pertenecen a App."""

from __future__ import annotations
import sys
import tkinter as tk
from tkinter import ttk
from typing import TYPE_CHECKING
from docking_matrix.project_paths import PROJECT_ROOT as ROOT
from docking_matrix.results.results_parser import COLUMNS

if TYPE_CHECKING:
    from docking_matrix.ui.application import App


def build_layout(self: "App") -> None:
    """Construye contenedores y delega cada pestaña, sin ejecutar el pipeline."""
    style = ttk.Style(self)
    style.theme_use("clam")
    style.configure("TFrame", background="#edf3f7")
    style.configure("TLabel", background="#edf3f7", foreground="#183b50")
    style.configure("TButton", padding=(9, 6))
    style.configure("TNotebook.Tab", padding=(16, 8))
    style.configure("Treeview", rowheight=28)
    self.configure(background="#edf3f7")
    header = ttk.Frame(self, padding=(20, 12))
    header.pack(fill="x")
    self.gear = ttk.Button(header, text="⚙ Configuración", command=self.open_provider_settings)
    self.gear.pack(side="right", anchor="n")
    self.actions.append(self.gear)
    ttk.Label(header, text="Docking Matrix", font=("Segoe UI", 23, "bold")).pack(anchor="w")
    ttk.Label(
        header,
        text="Preparar proteínas → Calcular en el equipo o enviar a HDOCK → Ver modelos y exportar",
    ).pack(anchor="w")
    self.notebook = ttk.Notebook(self)
    self.notebook.pack(fill="both", expand=True, padx=18)
    inputs, execution, results = [ttk.Frame(self.notebook, padding=12) for _ in range(3)]
    for panel, label in zip(
        (inputs, execution, results),
        ("1 · Proteínas", "2 · Ejecución y seguimiento", "3 · Resultados y modelos"),
    ):
        self.notebook.add(panel, text=label)
    build_inputs(self, inputs)
    build_execution(self, execution)
    build_results(self, results)
    self.status = tk.StringVar(
        value="Introduce nombres/genes o UniProt IDs. Las búsquedas ambiguas requieren elección explícita."
    )
    ttk.Label(self, textvariable=self.status, padding=(20, 9), wraplength=1150).pack(fill="x")


def build_inputs(self: "App", inputs: ttk.Frame) -> None:
    """Crea la entrada de proteínas, regiones y opciones de preparación."""
    toolbar = ttk.Frame(inputs)
    toolbar.pack(fill="x")
    for label, command in [
        ("Cargar CSV", self.load_csv),
        ("Pegar listas de proteínas", self.paste_dialog),
        ("Cargar ejemplo", self.example),
        ("Asignar PDB propio", self.local_dialog),
        ("Obtener estructuras · FASTA / NCBI", self.open_structure_workspace),
    ]:
        self.button(toolbar, label, command)
    ttk.Label(
        inputs,
        text="CSV: tipo, identificador, nombre_comun, categoria. Tipo: ligando/receptor. Categoría: A/B/C/control.",
    ).pack(anchor="w", pady=(10, 4))
    self.editor = tk.Text(inputs, height=9, font=("Consolas", 11), wrap="none", undo=True)
    self.editor.pack(fill="both", expand=True)
    self.editor.insert("1.0", "tipo,identificador,nombre_comun,categoria\n")
    options = ttk.Frame(inputs)
    options.pack(fill="x", pady=8)
    self.taxon, self.email = tk.StringVar(value="9606"), tk.StringVar()
    ttk.Label(options, text="Organismo (TaxID):").pack(side="left")
    ttk.Entry(options, textvariable=self.taxon, width=9).pack(side="left", padx=6)
    ttk.Label(options, text="9606 = humano; se usa al buscar por nombre o gen.").pack(side="left")
    self.albumin, self.dummy = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
    refs = ttk.Frame(inputs)
    refs.pack(fill="x")
    ttk.Checkbutton(
        refs, text="Añadir albúmina como referencia provisional", variable=self.albumin
    ).pack(side="left")
    ttk.Checkbutton(
        refs, text="Añadir ubiquitina 1UBQ como referencia provisional", variable=self.dummy
    ).pack(side="left", padx=12)
    selection = ttk.Frame(inputs)
    selection.pack(fill="x", pady=6)
    self.region = tk.StringVar(value="Estructura completa")
    ttk.Label(selection, text="Región a preparar:").pack(side="left")
    ttk.Combobox(
        selection,
        textvariable=self.region,
        values=["Estructura completa", "Región extracelular anotada en UniProt"],
        state="readonly",
        width=44,
    ).pack(side="left", padx=6)
    self.allow_fallback = tk.BooleanVar(value=self.initial_fallback)
    ttk.Checkbutton(
        inputs,
        text="Permitir fuentes alternativas según Configuración (las fuentes remotas reciben la secuencia)",
        variable=self.allow_fallback,
    ).pack(anchor="w")
    ttk.Label(
        inputs,
        text="Columnas opcionales: residuo_inicio,residuo_fin,cadenas,pdb_local,secuencia,organismo,taxid. Para secuencias propias usa SEQ:nombre.\nImporta FASTA, NCBI o CDS desde Obtener estructuras. Revisa cobertura y confianza antes del docking.",
        wraplength=1120,
    ).pack(anchor="w", pady=5)
    self.local_label = ttk.Label(inputs, text="PDB propios asignados: 0")
    self.local_label.pack(anchor="w")
    prepbar = ttk.Frame(inputs)
    prepbar.pack(fill="x", pady=6)
    for label, command in [
        ("Preparar proteínas y crear pares", self.prepare),
        ("Reintentar preparación que falló", self.retry_structures),
        ("Ver informe de preparación", self.open_preparation),
    ]:
        self.button(prepbar, label, command)
    ttk.Button(prepbar, text="Detener preparación", command=self.stop).pack(side="left", padx=3)


def build_execution(self: "App", execution: ttk.Frame) -> None:
    """Crea los controles de motores, seguimiento, progreso y consola."""
    self.modebar = ttk.Frame(execution)
    self.modebar.pack(fill="x")
    self.mode = tk.StringVar(value="Servidor HDOCK")
    ttk.Label(self.modebar, text="Dónde realizar el cálculo:").pack(side="left")
    self.mode_combo = ttk.Combobox(
        self.modebar,
        textvariable=self.mode,
        values=["Servidor HDOCK", "Este equipo · HDOCKlite"],
        state="readonly",
        width=30,
    )
    self.mode_combo.pack(side="left", padx=8)
    self.mode_combo.bind("<<ComboboxSelected>>", lambda event: self.mode_changed())
    self.button(self.modebar, "Abrir lote guardado", self.open_batch)
    self.cloud_frame = ttk.LabelFrame(
        execution, text="Servidor: los PDB se envían a HDOCK", padding=8
    )
    self.cloud_frame.pack(fill="x", pady=8)
    script = ROOT / "hdock_batch/hdock_batch.py"
    self.script = tk.StringVar(value=str(script) if script.exists() else "")
    self.python, self.delay = tk.StringVar(value=sys.executable), tk.StringVar(value="5")
    for row, (label, variable, command) in enumerate(
        [
            ("Script hdock_batch.py:", self.script, self.pick_script),
            ("Python del motor:", self.python, self.pick_python),
        ]
    ):
        ttk.Label(self.cloud_frame, text=label).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(self.cloud_frame, textvariable=variable).grid(
            row=row, column=1, sticky="ew", padx=8
        )
        self.button(self.cloud_frame, "Buscar…", command, grid=(row, 2))
    self.cloud_frame.columnconfigure(1, weight=1)
    ttk.Label(self.cloud_frame, text="Pausa entre envíos (s):").grid(row=2, column=0, sticky="w")
    ttk.Entry(self.cloud_frame, textvariable=self.delay, width=8).grid(
        row=2, column=1, sticky="w", padx=8
    )
    ttk.Label(self.cloud_frame, text="Email opcional para HDOCK:").grid(row=3, column=0, sticky="w")
    ttk.Entry(self.cloud_frame, textvariable=self.email, width=28).grid(
        row=3, column=1, sticky="w", padx=8
    )
    self.retry = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        self.cloud_frame,
        text="Incluir envíos con error al volver a pulsar «Enviar pares a HDOCK»",
        variable=self.retry,
    ).grid(row=4, column=0, columnspan=3, sticky="w", pady=4)
    self.local_frame = ttk.LabelFrame(
        execution, text="Local: HDOCKlite global ab initio (Linux o WSL)", padding=8
    )
    self.tool_directory = tk.StringVar(
        value=self.preferences.get("tools", str(ROOT / "tools/hdocklite"))
    )
    self.distribution = tk.StringVar(value=self.preferences.get("distribution", ""))
    self.academic_license = tk.BooleanVar(value=False)
    ttk.Label(self.local_frame, text="Carpeta con hdock y createpl:").grid(
        row=0, column=0, sticky="w"
    )
    ttk.Entry(self.local_frame, textvariable=self.tool_directory).grid(
        row=0, column=1, sticky="ew", padx=8
    )
    self.button(self.local_frame, "Buscar…", self.pick_tools, grid=(0, 2))
    ttk.Label(self.local_frame, text="WSL: distribución (vacío = predeterminada):").grid(
        row=1, column=0, sticky="w", pady=4
    )
    ttk.Entry(self.local_frame, textvariable=self.distribution).grid(
        row=1, column=1, sticky="ew", padx=8
    )
    self.button(self.local_frame, "Comprobar motor local", self.check_local, grid=(2, 0))
    self.button(self.local_frame, "Instalación y licencia", self.local_guide, grid=(2, 1))
    ttk.Checkbutton(
        self.local_frame,
        text="He revisado la licencia de HDOCKlite y mi uso está autorizado por ella",
        variable=self.academic_license,
    ).grid(row=3, column=0, columnspan=3, sticky="w", pady=5)
    ttk.Label(
        self.local_frame,
        text="Búsqueda global: no requiere grid box manual. No incluye la búsqueda de plantillas del servidor.\nSe calcula un par a la vez usando CPU/RAM del equipo; revisa dominios y calidad.",
        wraplength=1050,
    ).grid(row=4, column=0, columnspan=3, sticky="w")
    self.local_frame.columnconfigure(1, weight=1)
    follow = ttk.Frame(execution)
    follow.pack(fill="x", pady=4)
    self.auto_monitor, self.notifications = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
    self.minutes, self.model_count = tk.StringVar(value="5"), tk.StringVar(value="5")
    ttk.Checkbutton(
        follow, text="Consultar HDOCK automáticamente cada", variable=self.auto_monitor
    ).pack(side="left")
    ttk.Spinbox(follow, from_=1, to=60, textvariable=self.minutes, width=4).pack(
        side="left", padx=3
    )
    ttk.Label(follow, text="min. Modelos por par:").pack(side="left")
    ttk.Spinbox(follow, from_=1, to=20, textvariable=self.model_count, width=4).pack(
        side="left", padx=3
    )
    ttk.Checkbutton(
        follow, text="Avisar en el escritorio al estar listos", variable=self.notifications
    ).pack(side="left", padx=10)
    commands = ttk.Frame(execution)
    commands.pack(fill="x", pady=5)
    self.run_button = self.button(commands, "Enviar pares a HDOCK", self.send)
    consult_button = self.button(commands, "Consultar HDOCK y descargar modelos", self.collect)
    ttk.Button(commands, text="Pausar tras el par activo", command=self.stop).pack(
        side="left", padx=3
    )
    monitoring = ttk.Frame(execution)
    monitoring.pack(fill="x")
    self.cloud_actions = [consult_button]
    for label, command in [
        ("Activar seguimiento en segundo plano", self.activate_monitor),
        ("Pausar seguimiento", self.pause_monitor),
        ("Probar notificación", self.test_notification),
    ]:
        button = self.button(monitoring, label, command)
        if command != self.test_notification:
            self.cloud_actions.append(button)
    self.batch_label = ttk.Label(execution, text="Ningún lote seleccionado", wraplength=1120)
    self.batch_label.pack(anchor="w", pady=(8, 3))
    self.counts = tk.StringVar(
        value="Proteínas listas: 0 | Pares preparados: 0 | Pares enviados a HDOCK: 0 | Resultados listos: 0"
    )
    ttk.Label(
        execution, textvariable=self.counts, font=("Segoe UI", 10, "bold"), wraplength=1120
    ).pack(anchor="w", pady=4)
    self.monitor_status = tk.StringVar(
        value="El seguimiento consulta y descarga; no vuelve a enviar trabajos."
    )
    ttk.Label(execution, textvariable=self.monitor_status, wraplength=1120).pack(anchor="w")
    self.progress = ttk.Progressbar(execution, mode="determinate")
    self.progress.pack(fill="x", pady=6)
    self.console = tk.Text(
        execution,
        height=7,
        background="#132d3d",
        foreground="#dcebf4",
        font=("Consolas", 10),
        state="disabled",
        wrap="word",
    )
    self.console.pack(fill="both", expand=True)


def build_results(self: "App", results: ttk.Frame) -> None:
    """Crea filtros y tabla; conserva nombres de columnas y callbacks."""
    filters = ttk.Frame(results)
    filters.pack(fill="x", pady=(0, 8))
    self.category = tk.StringVar(value="Todas")
    ttk.Label(filters, text="Categoría:").pack(side="left")
    combo = ttk.Combobox(
        filters,
        textvariable=self.category,
        values=["Todas", "A", "B", "C", "control"],
        state="readonly",
        width=10,
    )
    combo.pack(side="left", padx=6)
    combo.bind("<<ComboboxSelected>>", lambda event: self.refresh())
    self.button(filters, "Exportar tabla CSV + Excel", self.export_view)
    self.button(filters, "Ver página en HDOCK", self.open_result)
    tools = ttk.Frame(results)
    tools.pack(fill="x", pady=(0, 8))
    self.button(tools, "Abrir carpeta de modelos", self.open_models)
    self.button(tools, "Abrir mejor modelo en visor", self.open_viewer)
    self.button(tools, "Ver procedencia del par", self.show_provenance)
    self.button(tools, "Comparar poses con DockQ", self.compare_poses)
    extra = ttk.Frame(results)
    extra.pack(fill="x", pady=(0, 8))
    self.button(extra, "Comparar condiciones", self.compare_conditions)
    self.button(extra, "Exportar pose / Dinámica molecular", self.open_dynamics)
    self.button(extra, "Comparar réplicas de OpenMM", self.compare_md_replicas)
    ttk.Label(
        results,
        text="Las filas aparecen al preparar pares. «Score disponible» indica un cálculo con resultado.\n«Detalle de error» explica un fallo; «Última consulta» es una fecha. El score no es afinidad experimental.",
        wraplength=1120,
    ).pack(anchor="w", pady=(0, 8))
    area = ttk.Frame(results)
    area.pack(fill="both", expand=True)
    area.rowconfigure(0, weight=1)
    area.columnconfigure(0, weight=1)
    self.tree = ttk.Treeview(area, columns=COLUMNS, show="headings")
    labels = {
        "Estado": "Etapa del par",
        "Error": "Detalle de error",
        "URL_Resultado": "Página HDOCK",
        "Modelos_Descargados": "Modelos descargados",
        "Carpeta_Modelos": "Carpeta de modelos",
        "Error_Descarga": "Problema al descargar",
        "Ultima_Consulta": "Última consulta",
    }
    for col in COLUMNS:
        self.tree.heading(col, text=labels.get(col, col))
        self.tree.column(
            col, width=180 if col not in ("URL_Resultado", "Carpeta_Modelos") else 340, minwidth=100
        )
    self.tree.tag_configure("control", background="#fff0cb")
    self.tree.grid(row=0, column=0, sticky="nsew")
    vertical = ttk.Scrollbar(area, orient="vertical", command=self.tree.yview)
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal = ttk.Scrollbar(area, orient="horizontal", command=self.tree.xview)
    horizontal.grid(row=1, column=0, sticky="ew")
    self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
