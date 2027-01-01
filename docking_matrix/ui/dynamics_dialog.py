"""Permite exportar una pose o simularla sin bloquear la ventana principal."""

from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from docking_matrix.results.md_analysis import analyze_trajectory
from docking_matrix.results.md_colab import export_colab
from docking_matrix.results.md_comparison import compare_replicas
from docking_matrix.results.md_import import import_colab_results
from docking_matrix.results.molecular_dynamics import SimulationSettings, export_pose, resume_simulation, simulate
from docking_matrix.results.pose_comparison import downloaded_poses, protein_chains
from docking_matrix.results.study_archive import export_study


def show_dynamics(app, row=None):
    if row is None:
        row = {}
    folder = row.get("Carpeta_Modelos")
    poses = dict(downloaded_poses(folder)) if folder else {}
    dialog = tk.Toplevel(app)
    dialog.title("Exportar pose y dinámica molecular")
    dialog.transient(app)
    dialog.busy = False
    panel = ttk.Frame(dialog, padding=14)
    panel.pack(fill="both", expand=True)
    pose = tk.StringVar(value=str(next(iter(poses), "")))
    ttk.Label(panel, text="Pose según el rango original del docking").grid(row=0, column=0, sticky="w")
    ttk.Combobox(panel, textvariable=pose, values=list(poses), state="readonly", width=10).grid(row=0, column=1)
    fields = {}
    for row_number, (name, title, value) in enumerate((
        ("steps", "Pasos de producción (2 fs por paso)", 1000),
        ("equilibration_steps", "Pasos de equilibrado", 500),
        ("interval", "Guardar un fotograma cada (pasos)", 100),
        ("replicas", "Réplicas", 1),
        ("seed", "Semilla", 2026),
    ), start=1):
        ttk.Label(panel, text=title).grid(row=row_number, column=0, sticky="w", pady=2)
        field = fields[name] = tk.StringVar(value=str(value))
        ttk.Entry(panel, textvariable=field, width=12).grid(row=row_number, column=1)
    status = tk.StringVar(value=(
        "Simulación local en CPU con agua explícita. En Colab puedes elegir CPU o GPU."
        if poses else "Selecciona un par con poses descargadas para iniciar una simulación o reanuda una guardada."
    ))
    ttk.Label(panel, textvariable=status, wraplength=510).grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
    actions = ttk.Frame(panel)
    actions.grid(row=7, column=0, columnspan=2, sticky="w")
    events = queue.Queue()
    cancel = threading.Event()

    def start(mode):
        try:
            rank = int(pose.get())
            settings = SimulationSettings(**{k: int(f.get()) for k, f in fields.items()}) if mode != "pose" else None
        except ValueError as exc:
            messagebox.showerror("Configuración de dinámica", str(exc), parent=dialog)
            return
        parent = filedialog.askdirectory(parent=dialog, title="Carpeta para la pose y sus resultados")
        if not parent:
            return
        output = Path(parent) / datetime.now().strftime(f"dm_pose_{rank}_%Y%m%d_%H%M%S_%f")
        provenance = {name: str(row.get(name, "")) for name in (
            "Ligando", "Receptor", "Jobname", "Motor", "Fuente_Ligando", "Fuente_Receptor",
            "Intervalo_Ligando", "Intervalo_Receptor",
        )}
        provenance["pose"] = rank

        def work():
            pdb = export_pose(poses[rank], output, provenance)
            if mode == "local":
                simulate(pdb, output / "simulacion", settings, progress=progress, stop=cancel)
                return "Simulación y gráfico guardados."
            if mode == "colab":
                export_colab(pdb, settings)
                return "Abre el cuaderno .ipynb en Google Colab y sube el ZIP de entradas cuando lo pida."
            return "PDB y procedencia guardados."

        launch(work, output, pausable=mode == "local")

    def resume():
        folder = filedialog.askdirectory(parent=dialog, title="Elige la carpeta que contiene configuracion.json")
        if folder:
            def work():
                resume_simulation(Path(folder), progress=progress, stop=cancel)
                return "Simulación y gráfico guardados."

            launch(work, Path(folder), pausable=True)

    def analyze():
        folder = filedialog.askdirectory(parent=dialog, title="Carpeta simulacion con configuracion.json")
        if not folder:
            return
        run = Path(folder)
        system = run / "sistema.pdb"
        if not system.is_file():
            messagebox.showerror("Analizar trayectoria", "La carpeta debe contener sistema.pdb.", parent=dialog)
            return
        try:
            chains = ", ".join(protein_chains(system))
        except ValueError as exc:
            messagebox.showerror("Analizar trayectoria", str(exc), parent=dialog)
            return
        receptor = simpledialog.askstring(
            "Cadena receptora", f"Indica la cadena que se alinea. Cadenas disponibles: {chains}.",
            parent=dialog,
        )
        if receptor and receptor.strip():
            output = run / datetime.now().strftime("analisis_trayectoria_%Y%m%d_%H%M%S_%f")

            def work():
                analyze_trajectory(run, receptor.strip(), output)
                return "RMSD y contactos por residuo guardados."

            launch(work, output, pausable=False)

    def study():
        folder = filedialog.askdirectory(parent=dialog, title="Carpeta de simulación para exportar")
        if not folder:
            return
        run = Path(folder)
        analysis = next(iter(sorted(run.glob("analisis_trayectoria_*/analisis.json"), reverse=True)), None)
        dockq = None
        if messagebox.askyesno("Añadir DockQ", "¿Quieres incluir un informe DockQ de esta pose?", parent=dialog):
            dockq = filedialog.askopenfilename(parent=dialog, title="Selecciona la procedencia del informe DockQ",
                                               filetypes=[("Procedencia", "procedencia.json")])
            if not dockq:
                return
        trajectories = messagebox.askyesno(
            "Trayectorias", "¿Quieres incluir las trayectorias y los fotogramas? Pueden ocupar mucho espacio.",
            parent=dialog,
        )
        filename = filedialog.asksaveasfilename(
            parent=dialog, title="Guardar ZIP reproducible", defaultextension=".zip",
            initialfile=datetime.now().strftime("estudio_%Y%m%d_%H%M%S.zip"), filetypes=[("ZIP", "*.zip")],
            confirmoverwrite=False,
        )
        if filename:
            def work():
                export_study(run, filename, analysis=analysis.parent if analysis else None,
                             dockq=dockq, trajectories=trajectories)
                return f"ZIP reproducible guardado como {Path(filename).name}."

            launch(work, Path(filename).parent, pausable=False)

    def import_colab():
        archive = filedialog.askopenfilename(parent=dialog, title="Selecciona el ZIP de resultados de Colab",
                                              filetypes=[("ZIP", "*.zip")])
        if not archive:
            return
        folder = filedialog.askdirectory(parent=dialog, title="Carpeta donde guardar la simulación importada")
        if folder:
            output = Path(folder) / datetime.now().strftime("openmm_colab_%Y%m%d_%H%M%S_%f")

            def work():
                import_colab_results(archive, output)
                return "Importación completada. Abre los archivos o selecciona la carpeta simulacion para analizarla."

            launch(work, output, pausable=False)

    def progress(message):
        events.put(("progress", message))

    def launch(work, output, *, pausable):
        dialog.busy = True
        cancel.clear()
        for button in (*pose_buttons, *report_buttons, folder_button):
            button.config(state="disabled")
        stop_button.config(state="normal" if pausable else "disabled")
        status.set("Preparando archivos…")

        def worker():
            try:
                events.put(("done", work()))
            except InterruptedError as exc:
                events.put(("done", str(exc)))
            except Exception as exc:
                events.put(("done", f"No se completó la operación. {exc}"))

        def poll():
            try:
                while True:
                    kind, message = events.get_nowait()
                    status.set(message)
                    if kind == "done":
                        dialog.busy = False
                        for button in pose_buttons:
                            button.config(state="normal" if poses else "disabled")
                        for button in report_buttons:
                            button.config(state="normal")
                        stop_button.config(state="disabled")
                        if output.exists():
                            folder_button.config(state="normal", command=lambda: app.open_folder(output))
                        return
            except queue.Empty:
                dialog.after(120, poll)

        threading.Thread(target=worker, daemon=True).start()
        dialog.after(120, poll)

    pose_buttons = [
        ttk.Button(actions, text=title, command=command, state="normal" if poses else "disabled")
        for title, command in (
            ("Exportar pose", lambda: start("pose")),
            ("Simular con OpenMM", lambda: start("local")),
            ("Exportar para Google Colab", lambda: start("colab")),
        )
    ]
    report_buttons = [
        ttk.Button(actions, text=title, command=command)
        for title, command in (
            ("Reanudar simulación…", resume), ("Analizar trayectoria…", analyze),
            ("Exportar estudio reproducible…", study), ("Importar ZIP de Colab…", import_colab),
        )
    ]
    stop_button = ttk.Button(actions, text="Pausar", state="disabled", command=cancel.set)
    folder_button = ttk.Button(actions, text="Abrir archivos", state="disabled")
    for index, button in enumerate((*pose_buttons, *report_buttons, stop_button, folder_button)):
        button.grid(row=index // 3, column=index % 3, sticky="w", padx=2, pady=2)
    dialog.protocol("WM_DELETE_WINDOW", lambda: dialog.destroy() if not dialog.busy else None)


def show_replica_comparison(app):
    dialog = tk.Toplevel(app)
    dialog.title("Comparar réplicas de OpenMM")
    dialog.transient(app)
    panel = ttk.Frame(dialog, padding=14)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Añade dos o más carpetas con configuracion.json y contactos.csv.").pack(anchor="w")
    table = ttk.Treeview(panel, columns=("condition", "folder"), show="headings", height=5, selectmode="browse")
    table.heading("condition", text="Condición")
    table.heading("folder", text="Carpeta de simulación")
    table.column("condition", width=160)
    table.column("folder", width=480)
    table.pack(fill="both", expand=True, pady=8)

    def add():
        folder = filedialog.askdirectory(parent=dialog, title="Carpeta de simulación")
        if folder:
            folder = Path(folder)
            if not all((folder / name).is_file() for name in ("configuracion.json", "contactos.csv")):
                messagebox.showerror("Comparar réplicas", "Busca la carpeta simulacion que contiene ambos archivos.",
                                     parent=dialog)
                return
            label = simpledialog.askstring("Condición", "Nombre para el gráfico y la tabla",
                                           initialvalue=folder.parent.name, parent=dialog)
            if label and label.strip():
                table.insert("", "end", values=(label.strip(), str(folder)))

    def remove():
        if table.selection():
            table.delete(*table.selection())

    def save():
        conditions = [table.item(item, "values") for item in table.get_children()]
        if len(conditions) < 2:
            messagebox.showerror("Comparar réplicas", "Añade al menos dos condiciones.", parent=dialog)
            return
        folder = filedialog.askdirectory(parent=dialog, title="Carpeta para el informe comparativo")
        if folder:
            output = Path(folder) / datetime.now().strftime("comparacion_replicas_%Y%m%d_%H%M%S_%f")
            try:
                compare_replicas(conditions, output)
            except Exception as exc:
                messagebox.showerror("Comparar réplicas", str(exc), parent=dialog)
                return
            app.open_folder(output)

    actions = ttk.Frame(panel)
    actions.pack(anchor="w")
    for title, command in (("Añadir condición…", add), ("Quitar", remove), ("Exportar comparación…", save)):
        ttk.Button(actions, text=title, command=command).pack(side="left", padx=2)
