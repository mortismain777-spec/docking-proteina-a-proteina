"""Diálogo de proveedores: sólo aplica una política al guardar explícitamente."""

from __future__ import annotations
import tkinter as tk
from tkinter import messagebox, ttk
from docking_matrix.project_paths import PROJECT_ROOT as ROOT
from docking_matrix.pipeline import write_json
from docking_matrix.provider_settings import PROVIDERS, validate_order, policy_from_config


def show_provider_settings(self):
    """Edita preferencias y opcionalmente la política pendiente del lote abierto."""
    if self.busy:
        return
    window = tk.Toplevel(self)
    window.title("Configuración · proveedores de estructuras")
    width, height = min(850, self.winfo_screenwidth() - 80), min(
        660, self.winfo_screenheight() - 100
    )
    window.geometry(
        f"{width}x{height}+{max(20,(self.winfo_screenwidth()-width)//2)}+{max(20,(self.winfo_screenheight()-height)//2)}"
    )
    window.transient(self)
    window.grab_set()
    panel = ttk.Frame(window, padding=18)
    panel.pack(fill="both", expand=True)
    ttk.Label(
        panel, text="Fuentes gratuitas para nuevos lotes", font=("Segoe UI", 15, "bold")
    ).pack(anchor="w")
    ttk.Label(
        panel,
        text="La app prueba las fuentes activas en este orden. Selecciona una y usa Subir/Bajar.\nUn PDB elegido explícitamente siempre tiene prioridad. Los modelos ya preparados se conservan.",
        wraplength=790,
    ).pack(anchor="w", pady=8)
    enabled = self.provider_defaults["provider_order"]
    entries = [
        {"id": p, "enabled": p in enabled}
        for p in enabled + [p for p in PROVIDERS if p not in enabled]
    ]
    listing = tk.Listbox(panel, height=5, font=("Segoe UI", 11), exportselection=False)
    listing.pack(fill="x")

    def render(index=0):
        listing.delete(0, "end")
        for item in entries:
            listing.insert(
                "end",
                ("[Activo] " if item["enabled"] else "[Desactivado] ") + PROVIDERS[item["id"]],
            )
        listing.selection_set(index)
        listing.activate(index)

    def move(delta):
        selection = listing.curselection()
        if not selection:
            return
        index = selection[0]
        target = index + delta
        if 0 <= target < len(entries):
            entries[index], entries[target] = entries[target], entries[index]
            render(target)

    def toggle():
        selection = listing.curselection()
        if selection:
            index = selection[0]
            entries[index]["enabled"] = not entries[index]["enabled"]
            render(index)

    buttons = ttk.Frame(panel)
    buttons.pack(fill="x", pady=7)
    for label, command in [
        ("↑ Subir", lambda: move(-1)),
        ("↓ Bajar", lambda: move(1)),
        ("Activar / desactivar", toggle),
    ]:
        ttk.Button(buttons, text=label, command=command).pack(side="left", padx=3)
    cache = tk.BooleanVar(value=self.provider_defaults["use_structure_cache"])
    errors = tk.BooleanVar(value=self.provider_defaults["continue_provider_errors"])
    ttk.Checkbutton(
        panel, text="Usar caché validada antes de consultar las fuentes", variable=cache
    ).pack(anchor="w", pady=4)
    ttk.Label(
        panel,
        text="Dentro de la caché también se respeta el orden de fuentes. Desmárcalo para consultar de nuevo\nen un lote nuevo; no borra la caché ni reemplaza modelos de un lote existente.",
        wraplength=790,
    ).pack(anchor="w")
    ttk.Checkbutton(
        panel,
        text="Probar la siguiente fuente tras agotar reintentos de errores temporales (504, timeout…)",
        variable=errors,
    ).pack(anchor="w", pady=8)
    ttk.Label(
        panel,
        text="PDB: estructura experimental existente, cadena y secuencia verificadas.\nSWISS-MODEL Repository: descarga modelos existentes; no crea modelos nuevos ni requiere token.\nESMFold: genera un modelo nuevo en un servidor remoto, hasta el límite configurado.\nNo se han incorporado servicios de pago. GMQE/QMEAN no se interpretan como pLDDT.",
        wraplength=790,
    ).pack(anchor="w", pady=6)
    if self.pipeline:
        current = policy_from_config(self.pipeline.config)
        ttk.Label(
            panel,
            text="Lote abierto: "
            + " → ".join(PROVIDERS[p].split(" · ")[0] for p in current["provider_order"]),
            wraplength=790,
        ).pack(anchor="w", pady=6)
    apply_pending = tk.BooleanVar(value=False)
    if self.pipeline:
        ttk.Checkbutton(
            panel,
            text="Aplicar también a estructuras pendientes del lote abierto (conservar las ya preparadas)",
            variable=apply_pending,
        ).pack(anchor="w", pady=5)

    def save():
        try:
            policy = {
                "provider_order": validate_order(
                    [item["id"] for item in entries if item["enabled"]]
                ),
                "use_structure_cache": cache.get(),
                "continue_provider_errors": errors.get(),
            }
            updated = {**self.preferences, **policy}
            write_json(ROOT / "user_settings.json", updated)
            self.preferences = updated
            self.provider_defaults = policy
            if apply_pending.get() and self.pipeline:
                self.pipeline.config.update(policy)
                self.pipeline.save()
            self.status.set(
                "Configuración guardada. Orden: "
                + " → ".join(policy["provider_order"])
                + ". Se conserva la prioridad de los PDB propios."
            )
            window.destroy()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Configuración no guardada", str(exc), parent=window)

    footer = ttk.Frame(panel)
    footer.pack(side="bottom", fill="x", pady=8)
    ttk.Button(footer, text="Guardar configuración", command=save).pack(side="right", padx=3)
    ttk.Button(footer, text="Cancelar", command=window.destroy).pack(side="right", padx=3)
    render()
