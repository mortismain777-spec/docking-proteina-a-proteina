"""Ventana no modal para comparar pares de distintos lotes y motores."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from docking_matrix.results.condition_comparison import FIELDS, condition_record, export_conditions


class ConditionDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Comparar condiciones")
        self.geometry("920x350")
        self.records = {}
        panel = ttk.Frame(self, padding=12)
        panel.pack(fill="both", expand=True)
        controls = ttk.Frame(panel)
        controls.pack(fill="x", pady=(0, 8))
        for text, callback in (
            ("Añadir par seleccionado", self.add_pair),
            ("Quitar fila", self.remove_pair),
            ("Exportar CSV y Excel", self.export),
        ):
            ttk.Button(controls, text=text, command=callback).pack(side="left", padx=3)
        area = ttk.Frame(panel)
        area.pack(fill="both", expand=True)
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(area, columns=FIELDS, show="headings")
        self.table.grid(row=0, column=0, sticky="nsew")
        for name in FIELDS:
            self.table.heading(name, text=name)
            self.table.column(name, width=165 if name == "Condición" else 110, stretch=False)
        vertical = ttk.Scrollbar(area, orient="vertical", command=self.table.yview)
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal = ttk.Scrollbar(area, orient="horizontal", command=self.table.xview)
        horizontal.grid(row=1, column=0, sticky="ew")
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.status = tk.StringVar(value="Selecciona un par en Resultados y modelos y añádelo a la tabla.")
        ttk.Label(panel, textvariable=self.status, wraplength=880).pack(anchor="w", pady=(7, 0))

    def add_pair(self):
        if not self.app.require_batch():
            return
        row = self.app.selected_row()
        if row is None:
            return
        label = simpledialog.askstring("Nombre de la condición", "Por ejemplo, TRF2 silvestre · fragmento.", parent=self)
        if not label or not label.strip():
            return
        directory = row.get("Carpeta_Modelos")
        report = ""
        if directory and messagebox.askyesno("Informe DockQ", "¿Añadir un informe DockQ de este par?", parent=self):
            report = filedialog.askopenfilename(
                parent=self, title="CSV de DockQ", initialdir=directory, filetypes=[("CSV", "*.csv")],
            )
            if not report:
                return
        try:
            record = condition_record(label, row, self.app.pipeline.directory, report)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            messagebox.showerror("No se pudo añadir el par", str(exc), parent=self)
            return
        values = [f"{v:.3f}" if isinstance(v, float) else v for v in record.values()]
        key = self.table.insert("", "end", values=values)
        self.records[key] = record
        references = {(item["SHA256 referencia"], item["Cadenas referencia"]) for item in self.records.values()
                      if item["SHA256 referencia"]}
        if len(references) > 1:
            self.status.set("Hay referencias o cadenas DockQ distintas. Interpreta cada informe con su referencia.")
        else:
            self.status.set(f"Condiciones añadidas: {len(self.records)}.")

    def remove_pair(self):
        for key in self.table.selection():
            self.records.pop(key, None)
            self.table.delete(key)
        self.status.set(f"Condiciones añadidas: {len(self.records)}.")

    def export(self):
        if not self.records:
            self.status.set("Añade al menos una condición para exportar.")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                            initialfile="comparacion_condiciones.csv")
        if path:
            try:
                export_conditions(list(self.records.values()), Path(path))
            except (OSError, ValueError) as exc:
                messagebox.showerror("No se pudo exportar", str(exc), parent=self)
                return
            self.status.set("CSV y Excel guardados.")
