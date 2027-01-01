"""Selección de la interfaz experimental y resultados DockQ en Tkinter."""

from datetime import datetime
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from docking_matrix.results.pose_comparison import compare_poses, downloaded_poses, protein_chains


def show_pose_comparison(app, directory):
    poses = downloaded_poses(directory)
    if not poses:
        raise ValueError("Descarga los modelos del par antes de compararlos.")
    filename = filedialog.askopenfilename(
        parent=app, title="Estructura experimental del complejo",
        filetypes=[("PDB o mmCIF", "*.pdb *.cif *.mmcif"), ("Todos", "*.*")],
    )
    if not filename:
        return
    reference = Path(filename)
    model_chains = list(protein_chains(poses[0][1]))
    native_chains = list(protein_chains(reference))
    if min(len(model_chains), len(native_chains)) < 2:
        raise ValueError("Las poses y la estructura experimental deben tener dos cadenas proteicas.")

    dialog = tk.Toplevel(app)
    dialog.title("Comparar poses con DockQ")
    dialog.transient(app)
    dialog.grab_set()
    dialog.busy = False
    panel = ttk.Frame(dialog, padding=14)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text=f"{len(poses)} poses · Referencia experimental: {reference.name}").pack(anchor="w")
    ttk.Label(panel, text="Introduce dos cadenas en cada campo, en el mismo orden biológico.").pack(anchor="w")
    fields = []
    for label, names in (("Cadenas de la pose", model_chains), ("Cadenas experimentales", native_chains)):
        group = ttk.Frame(panel)
        group.pack(fill="x", pady=3)
        ttk.Label(group, text=f"{label} ({', '.join(names)})", width=48).pack(side="left")
        value = tk.StringVar(value=",".join(names) if len(names) == 2 else "")
        ttk.Entry(group, textvariable=value, width=13).pack(side="left")
        fields.append(value)
    offsets_text = tk.StringVar()
    ttk.Label(panel, text="Desfases pose − referencia. Vacío = por secuencia.").pack(anchor="w")
    offsets_row = ttk.Frame(panel)
    offsets_row.pack(fill="x")
    ttk.Entry(offsets_row, textvariable=offsets_text, width=13).pack(side="left")
    ttk.Label(offsets_row, text="Dos valores en el orden anterior, por ejemplo 0,42.").pack(side="left", padx=5)

    table = ttk.Treeview(panel, columns=("Pose", "DockQ", "f_nat", "iRMSD_A", "LRMSD_A", "Error"),
                         show="headings", height=min(len(poses), 10))
    for name, width in zip(table["columns"], (48, 76, 72, 90, 90, 280)):
        table.heading(name, text=name)
        table.column(name, width=width, anchor="w")
    table.pack(fill="both", expand=True, pady=6)
    status = tk.StringVar(value="DockQ compara geometría y contactos con la estructura experimental.")
    ttk.Label(panel, textvariable=status, wraplength=630).pack(anchor="w", pady=5)
    actions = ttk.Frame(panel)
    actions.pack(fill="x")
    folder_button = ttk.Button(actions, text="Abrir informe", state="disabled")
    folder_button.pack(side="right")
    results = queue.Queue()

    def run():
        model_ids, native_ids = [tuple(x.strip() for x in f.get().split(",")) for f in fields]
        raw_offsets = offsets_text.get().strip()
        try:
            offsets = tuple(int(v.strip()) if v.strip() else None for v in raw_offsets.split(",")) if raw_offsets else (None, None)
            if len(offsets) != 2:
                raise ValueError
        except ValueError:
            status.set("Escribe dos desfases enteros separados por coma, o deja el campo vacío.")
            return
        output = Path(directory) / "dockq" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        dialog.busy = True
        calculate.config(state="disabled")
        folder_button.config(state="disabled")
        status.set("Calculando DockQ…")

        def worker():
            try:
                results.put((compare_poses(poses, reference, native_ids, model_ids, output, offsets), None))
            except Exception as exc:
                results.put((None, str(exc)))

        def poll():
            try:
                rows, error = results.get_nowait()
            except queue.Empty:
                dialog.after(120, poll)
                return
            dialog.busy = False
            calculate.config(state="normal")
            if error:
                status.set(error)
                return
            table.delete(*table.get_children())
            for row in rows:
                values = [row[key] for key in table["columns"]]
                table.insert("", "end", values=[f"{v:.3f}" if isinstance(v, float) else v for v in values])
            valid = [row for row in rows if row["DockQ"] is not None]
            if valid:
                best = max(valid, key=lambda row: row["DockQ"])
                status.set(f"Mejor coincidencia con la referencia · pose {best['Pose']} · DockQ {best['DockQ']:.3f}.")
            else:
                status.set("No se obtuvo un DockQ válido. Revisa el detalle por pose.")
            folder_button.config(state="normal", command=lambda: app.open_folder(output))

        threading.Thread(target=worker, daemon=True).start()
        dialog.after(120, poll)

    calculate = ttk.Button(actions, text="Calcular DockQ", command=run)
    calculate.pack(side="left")
    dialog.protocol("WM_DELETE_WINDOW", lambda: dialog.destroy() if not dialog.busy else None)
