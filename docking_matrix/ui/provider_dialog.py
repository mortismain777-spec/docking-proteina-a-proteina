"""Diálogo de proveedores: sólo aplica una política al guardar explícitamente."""

from __future__ import annotations
import json
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from docking_matrix.project_paths import PROJECT_ROOT as ROOT
from docking_matrix.pipeline import write_json
from docking_matrix.provider_settings import PROVIDERS, validate_order, policy_from_config
from docking_matrix.structures import biohub_credentials
from docking_matrix.structures.colab_handoff import notebook_url, preferred_mode
from docking_matrix.structures.esmfold2 import api_key, set_session_key


def show_provider_settings(self):
    """Edita preferencias y opcionalmente la política pendiente del lote abierto."""
    if self.busy:
        return
    window = tk.Toplevel(self)
    window.title("Configuración · proveedores de estructuras")
    width, height = min(850, self.winfo_screenwidth() - 80), min(
        850, self.winfo_screenheight() - 100
    )
    window.geometry(
        f"{width}x{height}+{max(20,(self.winfo_screenwidth()-width)//2)}+{max(20,(self.winfo_screenheight()-height)//2)}"
    )
    window.transient(self)
    window.grab_set()
    footer = ttk.Frame(window, padding=(18, 8))
    footer.pack(side="bottom", fill="x")
    body = ttk.Frame(window)
    body.pack(fill="both", expand=True)
    canvas = tk.Canvas(body, highlightthickness=0)
    scrollbar = ttk.Scrollbar(body, orient="vertical", command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    canvas.configure(yscrollcommand=scrollbar.set)
    panel = ttk.Frame(canvas, padding=18)
    interior = canvas.create_window((0, 0), window=panel, anchor="nw")
    panel.bind("<Configure>", lambda event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(interior, width=event.width))
    ttk.Label(
        panel, text="Fuentes de estructuras para nuevos lotes", font=("Segoe UI", 15, "bold")
    ).pack(anchor="w")
    ttk.Label(
        panel,
        text="La app prueba las fuentes activas en este orden. Selecciona una y usa Subir/Bajar.\nUn PDB elegido explícitamente siempre tiene prioridad. Los modelos ya preparados se conservan.",
        wraplength=790,
    ).pack(anchor="w", pady=8)
    enabled = self.provider_defaults["provider_order"]
    entries = [
        {"id": p, "enabled": p in enabled}
        for p in enabled + [p for p in PROVIDERS if p not in enabled and p != "esmfold"]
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
        text="PDB y SWISS-MODEL descargan estructuras existentes. GMQE/QMEAN no se interpretan como pLDDT. Las predicciones de ESMFold2 usan tu cuenta de Biohub y su cuota.",
        wraplength=790,
    ).pack(anchor="w", pady=6)
    biohub = ttk.LabelFrame(panel, text="ESMFold2 · Biohub", padding=6)
    biohub.pack(fill="x", pady=5)
    biohub_status = tk.StringVar()
    remember = tk.BooleanVar(value=False)

    def refresh_biohub_status():
        try:
            if biohub_credentials.read_key():
                status = "Hay una clave recordada en este equipo."
            elif api_key():
                status = "Clave disponible para esta sesión."
            else:
                status = "Sin clave de Biohub."
        except OSError as exc:
            status = str(exc)
        biohub_status.set(status)

    def change_biohub_key():
        key = simpledialog.askstring(
            "Clave de Biohub",
            "Introduce tu clave de Biohub. Se recordará solo si marcaste la opción de guardarla.",
            show="*",
            parent=window,
        )
        if not key or not key.strip():
            return
        try:
            set_session_key(key, remember=remember.get())
        except (ValueError, OSError) as exc:
            messagebox.showerror("Clave de Biohub", str(exc), parent=window)
            return
        refresh_biohub_status()

    def remove_biohub_key():
        try:
            if biohub_credentials.available():
                biohub_credentials.forget_key()
            set_session_key("")
        except OSError as exc:
            messagebox.showerror("Clave de Biohub", str(exc), parent=window)
            return
        refresh_biohub_status()

    if biohub_credentials.available():
        ttk.Checkbutton(biohub, text="Recordar esta clave en este equipo", variable=remember).pack(
            anchor="w"
        )
    credential_buttons = ttk.Frame(biohub)
    credential_buttons.pack(anchor="w")
    ttk.Button(credential_buttons, text="Introducir clave de Biohub…", command=change_biohub_key).pack(
        side="left"
    )
    ttk.Button(credential_buttons, text="Quitar clave", command=remove_biohub_key).pack(side="left", padx=6)
    ttk.Label(biohub, textvariable=biohub_status).pack(anchor="w")
    refresh_biohub_status()
    ttk.Label(
        panel,
        text="Para usar ESMFold2 en el orden automático, actívalo arriba y guarda la configuración.",
        wraplength=750,
    ).pack(anchor="w")
    cf = self.preferences.get("colabfold", {})
    remote = ttk.LabelFrame(
        panel, text="ColabFold en Google Colab · gratuito, sujeto a cuotas", padding=6
    )
    remote.pack(fill="x", pady=5)
    modes = {
        "Google Colab automático": "google_colab_auto",
        "Google Colab manual": "google_colab",
        "Local": "local",
    }
    mode = tk.StringVar(
        value=next(
            (label for label, value in modes.items() if value == preferred_mode(self.preferences)),
            "Google Colab manual",
        )
    )
    notebook = tk.StringVar(value=notebook_url(self.preferences.get("colabfold_notebook_url")))
    ttk.Label(remote, text="Modalidad preferida para ColabFold:").pack(anchor="w")
    ttk.Combobox(remote, textvariable=mode, values=list(modes), state="readonly", width=29).pack(
        anchor="w"
    )
    ttk.Label(remote, text="URL del cuaderno (usa tu enlace de Drive para conexión directa):").pack(anchor="w")
    ttk.Entry(remote, textvariable=notebook).pack(fill="x")
    ttk.Label(
        remote,
        text="Automático: abre tu cuaderno de Drive o conecta una pestaña ya abierta desde el aviso del puente. Usa la sesión del navegador con la cuenta elegida y una GPU T4. Mantén Colab abierto. El modo manual conserva el intercambio ZIP/PDB.",
        wraplength=750,
    ).pack(anchor="w", pady=3)
    from docking_matrix.ui.colab_connection import show_connection

    ttk.Button(remote, text="Conectar Google Colab…", command=lambda: show_connection(
        window, notebook.get().strip() if notebook.get().strip().startswith(
            "https://colab.research.google.com/drive/"
        ) else ""
    )).pack(
        anchor="w", pady=4
    )
    colab_command = tk.StringVar(value=json.dumps(cf.get("command", ["colabfold_batch"])))
    colab_wsl = tk.StringVar(value=cf.get("wsl_distribution", ""))
    colab_cpu = tk.BooleanVar(value=cf.get("allow_cpu", False))
    colab_recycles = tk.StringVar(value=str(cf.get("num_recycle", 3)))
    colab_seed = tk.StringVar(value=str(cf.get("random_seed", 0)))
    colab_revision = tk.StringVar(value=cf.get("installation_revision", ""))
    local = ttk.LabelFrame(
        panel, text="ColabFold opcional · no se instala automáticamente", padding=6
    )
    local.pack(fill="x", pady=5)
    ttk.Label(
        local, text='Comando JSON, por ejemplo ["/home/usuario/colabfold/bin/colabfold_batch"]:'
    ).pack(anchor="w")
    ttk.Entry(local, textvariable=colab_command).pack(fill="x")
    row = ttk.Frame(local)
    row.pack(fill="x", pady=3)
    for label, variable, width in (
        ("WSL (vacío = nativo)", colab_wsl, 12),
        ("Reciclados", colab_recycles, 4),
        ("Semilla", colab_seed, 5),
    ):
        ttk.Label(row, text=label).pack(side="left", padx=3)
        ttk.Entry(row, textvariable=variable, width=width).pack(side="left")
    ttk.Checkbutton(
        local, text="Permitir CPU si no se detecta GPU (muy lento)", variable=colab_cpu
    ).pack(anchor="w")
    versionrow = ttk.Frame(local)
    versionrow.pack(fill="x")
    ttk.Label(
        versionrow, text="Versión/revisión de instalación y pesos (para reutilizar caché):"
    ).pack(side="left")
    ttk.Entry(versionrow, textvariable=colab_revision, width=25).pack(side="left")
    ttk.Label(
        local,
        text="Puede descargar pesos y consultar un MSA remoto al ejecutarse. Se conserva FASTA, log, parámetros, PAE y modelos disponibles.",
        wraplength=750,
    ).pack(anchor="w")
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
            if getattr(window, "busy", None) is True:
                raise ValueError("Espera a que termine la operación de conexión a Colab.")
            policy = {
                "provider_order": validate_order(
                    [item["id"] for item in entries if item["enabled"]]
                ),
                "use_structure_cache": cache.get(),
                "continue_provider_errors": errors.get(),
            }
            url = notebook_url(notebook.get().strip())
            selected_mode = modes[mode.get()]
            if selected_mode == "google_colab" and "colabfold" in policy["provider_order"]:
                raise ValueError(
                    "Google Colab es un flujo manual. Desactiva ColabFold local en la lista automática y usa el botón ColabFold en Google Colab para generar modelos."
                )
            command = json.loads(colab_command.get())
            if (
                not isinstance(command, list)
                or not command
                or not all(isinstance(v, str) and v for v in command)
            ):
                raise ValueError("Comando ColabFold debe ser una lista JSON no vacía de cadenas.")
            recycles, seed = int(colab_recycles.get()), int(colab_seed.get())
            if not 0 <= recycles <= 100 or not 0 <= seed <= 2147483647:
                raise ValueError("Reciclados: 0–100; semilla: 0–2147483647.")
            colabfold = {
                **cf,
                "command": command,
                "wsl_distribution": colab_wsl.get().strip(),
                "allow_cpu": colab_cpu.get(),
                "num_recycle": recycles,
                "random_seed": seed,
                "installation_revision": colab_revision.get().strip() or "unverified",
                "execution_mode": selected_mode,
            }
            updated = {
                **self.preferences,
                **policy,
                "colabfold": colabfold,
                "colabfold_mode": selected_mode,
                "colabfold_notebook_url": url,
            }
            write_json(ROOT / "user_settings.json", updated)
            self.preferences = updated
            self.provider_defaults = policy
            if apply_pending.get() and self.pipeline:
                self.pipeline.config.update(policy)
                self.pipeline.config["colabfold"] = colabfold
                self.pipeline.save()
            self.status.set(
                "Configuración guardada. Orden: "
                + " → ".join(policy["provider_order"])
                + ". Se conserva la prioridad de los PDB propios."
            )
            window.destroy()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Configuración no guardada", str(exc), parent=window)

    ttk.Button(footer, text="Guardar configuración", command=save).pack(side="right", padx=3)

    def close():
        if getattr(window, "busy", None) is not True:
            window.destroy()

    window.protocol("WM_DELETE_WINDOW", close)
    ttk.Button(footer, text="Cancelar", command=close).pack(side="right", padx=3)
    render()
