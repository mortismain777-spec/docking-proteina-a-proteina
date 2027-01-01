"""Permite exportar una pose o simularla sin bloquear la ventana principal."""

from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from docking_matrix.results.molecular_dynamics import SimulationSettings, export_pose, simulate
from docking_matrix.results.pose_comparison import downloaded_poses


def show_dynamics(app, row):
    if not row["Carpeta_Modelos"]:
        raise ValueError("Descarga los modelos del par antes de exportarlos.")
    poses = dict(downloaded_poses(row["Carpeta_Modelos"]))
    if not poses:
        raise ValueError("Descarga al menos una pose del par.")
    dialog = tk.Toplevel(app)
    dialog.title("Exportar pose y dinámica molecular")
    dialog.transient(app)
    dialog.busy = False
    panel = ttk.Frame(dialog, padding=14)
    panel.pack(fill="both", expand=True)
    pose = tk.StringVar(value=str(next(iter(poses))))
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
    status = tk.StringVar(value="Simulación en CPU con agua explícita. La duración depende del tamaño del complejo.")
    ttk.Label(panel, textvariable=status, wraplength=510).grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
    actions = ttk.Frame(panel)
    actions.grid(row=7, column=0, columnspan=2, sticky="w")
    events = queue.Queue()
    cancel = threading.Event()

    def start(run_md):
        try:
            rank = int(pose.get())
            settings = SimulationSettings(**{k: int(f.get()) for k, f in fields.items()}) if run_md else None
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
        dialog.busy = True
        cancel.clear()
        for button in (export_button, run_button, folder_button):
            button.config(state="disabled")
        stop_button.config(state="normal" if run_md else "disabled")
        status.set("Exportando la pose…")

        def worker():
            try:
                pdb = export_pose(poses[rank], output, provenance)
                if run_md:
                    simulate(pdb, output / "simulacion", settings,
                             progress=lambda text: events.put(("progress", text)), stop=cancel)
                events.put(("done", "Simulación y gráfico guardados." if run_md else "PDB y procedencia guardados."))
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
                        export_button.config(state="normal")
                        run_button.config(state="normal")
                        stop_button.config(state="disabled")
                        if output.exists():
                            folder_button.config(state="normal", command=lambda: app.open_folder(output))
                        return
            except queue.Empty:
                dialog.after(120, poll)

        threading.Thread(target=worker, daemon=True).start()
        dialog.after(120, poll)

    export_button = ttk.Button(actions, text="Exportar pose", command=lambda: start(False))
    run_button = ttk.Button(actions, text="Simular con OpenMM", command=lambda: start(True))
    stop_button = ttk.Button(actions, text="Detener", state="disabled", command=cancel.set)
    folder_button = ttk.Button(actions, text="Abrir archivos", state="disabled")
    for button in (export_button, run_button, stop_button, folder_button):
        button.pack(side="left", padx=2)
    dialog.protocol("WM_DELETE_WINDOW", lambda: dialog.destroy() if not dialog.busy else None)
