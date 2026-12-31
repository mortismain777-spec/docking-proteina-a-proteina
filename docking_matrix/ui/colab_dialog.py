"""Pasos manuales para ColabFold: copiar, abrir el cuaderno e importar resultado."""

from __future__ import annotations
import tkinter as tk
import webbrowser
from tkinter import filedialog, ttk
from docking_matrix.structures.colab_handoff import (
    read_request,
    import_result,
    load_imported_result,
)


def show_colab_request(workspace, path):
    data, record, sequence, start = read_request(path)
    window = tk.Toplevel(workspace)
    window.title("ColabFold en Google Colab · pasos manuales")
    panel = ttk.Frame(window, padding=14)
    panel.pack(fill="both", expand=True)
    ttk.Label(
        panel,
        text=f"{record.name or record.accession} · {len(sequence)} residuos · intervalo {start}–{start+len(sequence)-1}",
        wraplength=790,
    ).pack(anchor="w")
    ttk.Label(
        panel,
        text="1. Abre tu cuaderno y pega la secuencia en query_sequence.\n2. Pega el nombre de trabajo en jobname. Usa GPU T4, num_relax=0, template_mode=none.\n3. Pulsa Ejecutar todas en Google Colab y descarga el ZIP cuando termine.\n4. Vuelve aquí e importa el ZIP o PDB. Luego incorpora la proteína a la matriz.\nLa app no envía ni recibe resultados automáticamente. La GPU gratuita está sujeta a cuotas.",
        wraplength=790,
    ).pack(anchor="w", pady=8)
    text = tk.Text(panel, height=5, width=85, wrap="word")
    text.pack(fill="x")
    text.insert("1.0", sequence)
    text.configure(state="disabled")
    ttk.Label(panel, text="Nombre del trabajo: " + data["jobname"]).pack(anchor="w", pady=5)
    status = tk.StringVar(value="Solicitud guardada en " + str(path))

    def copy(value):
        window.clipboard_clear()
        window.clipboard_append(value)
        status.set("Copiado. Pégalo en el campo correspondiente del cuaderno.")

    buttons = ttk.Frame(panel)
    buttons.pack(fill="x", pady=5)
    for label, command in (
        ("Copiar secuencia", lambda: copy(sequence)),
        ("Copiar nombre", lambda: copy(data["jobname"])),
        ("Abrir mi cuaderno", lambda: webbrowser.open(data["notebook_url"])),
        ("Abrir carpeta", lambda: workspace.app.open_folder(path.parent)),
    ):
        ttk.Button(buttons, text=label, command=command).pack(side="left", padx=3)

    def done(result):
        record, model = result
        workspace.put_records([record])
        if model.get("residue_range"):
            workspace.ranges[record.sha256] = model["residue_range"]
        else:
            workspace.ranges.pop(record.sha256, None)
        workspace.got_models({record.sha256: model})
        if workspace.table.exists(record.sha256):
            workspace.table.selection_set(record.sha256)
        if window.winfo_exists():
            status.set(
                f"Modelo importado: ColabFold · cobertura 100 % · pLDDT {model.get('mean_plddt')}. Añádelo a la matriz desde la ventana anterior."
            )

    def import_model():
        if workspace.busy:
            return
        source = filedialog.askopenfilename(
            parent=window,
            title="Resultado descargado de ColabFold",
            filetypes=[("ColabFold", "*.zip *.pdb"), ("Todos", "*.*")],
        )
        if source:
            workspace.run(lambda: import_result(path, source), done)

    ttk.Button(panel, text="Importar resultado Colab (ZIP/PDB)", command=import_model).pack(
        anchor="w", pady=7
    )
    ttk.Label(panel, textvariable=status, wraplength=790).pack(anchor="w")
    ttk.Label(
        panel,
        text="Para reabrir esta solicitud otro día, usa Abrir solicitud Colab y selecciona colab_request.json. No necesitas instalar ColabFold en tu PC.",
        wraplength=790,
    ).pack(anchor="w", pady=6)
    ttk.Button(panel, text="Cerrar", command=window.destroy).pack(anchor="e")
    try:
        previous = load_imported_result(path)
        if previous:
            done(previous)
    except (ValueError, OSError, KeyError) as exc:
        status.set("No se pudo reabrir el modelo anterior; puedes importarlo de nuevo. " + str(exc))
    return window
