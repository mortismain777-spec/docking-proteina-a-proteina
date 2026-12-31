"""Conexión explícita, temporal y sin credenciales guardadas al cuaderno de Google."""

from __future__ import annotations
import queue
import os
import re
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk, messagebox
from urllib.parse import urlsplit, urlunsplit
from docking_matrix.project_paths import PROJECT_ROOT
from docking_matrix.structures.colab_bridge import ColabBridge, active_bridge, set_active_bridge


def connection_target(bridge_url, saved_notebook):
    """Reutiliza el cuaderno privado sin guardar ni mostrar el token del puente."""
    bridge = urlsplit(bridge_url)
    saved = urlsplit(saved_notebook or "")
    if not saved_notebook:
        return bridge_url
    if (
        saved.scheme != "https"
        or saved.netloc != "colab.research.google.com"
        or not re.fullmatch(r"/drive/[A-Za-z0-9_-]+/?", saved.path)
        or saved.fragment
    ):
        raise ValueError("Usa la URL HTTPS de un cuaderno de Drive de Google Colab, sin fragmento.")
    return urlunsplit((saved.scheme, saved.netloc, saved.path, saved.query, bridge.fragment))


def show_connection(parent, saved_notebook=""):
    window = tk.Toplevel(parent)
    window.title("Conectar Google Colab · puente oficial")
    panel = ttk.Frame(window, padding=18)
    panel.pack(fill="both", expand=True)
    ttk.Label(panel, text="Conexión gratuita a tu cuaderno", font=("Segoe UI", 13, "bold")).pack(
        anchor="w"
    )
    ttk.Label(
        panel,
        wraplength=600,
        text=(
            "1. Abre la conexión con el cuaderno que prefieras y acepta Connect.\n"
            "2. Si ya lo tienes abierto, usa Conectar pestañas independientes en el aviso del puente.\n"
            "   Comprueba la cuenta activa y que el entorno del cuaderno sea GPU T4.\n"
            "3. Mantén el cuaderno abierto. Vuelve aquí y comprueba la conexión.\n\n"
            "La app podrá añadir y ejecutar celdas en ese cuaderno y recibir los modelos. "
            "Usa un cuaderno dedicado. No necesita acceso a Drive ni guardar tu contraseña. "
            "Google puede pedir inicio de sesión, reconexión o limitar la GPU gratuita. "
            "Las secuencias se procesan en Google y el MSA consulta MMseqs2 remoto."
        ),
    ).pack(anchor="w", pady=10)
    status = tk.StringVar(value="Sin comprobar")
    ttk.Label(panel, textvariable=status, wraplength=600).pack(anchor="w", pady=5)
    events = queue.Queue()
    busy = False
    window.busy = False

    def work(action):
        nonlocal busy
        if busy:
            return
        busy = True
        window.busy = True
        parent.busy = True
        status.set("Comprobando conector…")

        def task():
            try:
                events.put((True, action()))
            except Exception as exc:
                events.put((False, str(exc)))

        threading.Thread(target=task, daemon=True).start()

    def open_bridge(target=""):
        try:
            bridge = active_bridge()
        except ValueError:
            python = (
                PROJECT_ROOT
                / "tools/colab-bridge/env"
                / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            )
            packaged = PROJECT_ROOT / "python" / "python.exe"
            if not python.is_file() and packaged.is_file():
                python = packaged
            bridge = ColabBridge(python, PROJECT_ROOT / "runs/colab_bridge")
            set_active_bridge(bridge)
        url = connection_target(bridge.start(), target)
        if bridge.request("status").get("connected"):
            return ("status", "Hay un cuaderno conectado. Desconecta el puente para cambiar de cuaderno.")
        return ("url", url)

    def check():
        connected = active_bridge().request("status").get("connected")
        return (
            "status",
            (
                "Conectado. Ya puedes usar ColabFold automático."
                if connected
                else "Esperando Connect en el cuaderno; comprueba la pestaña de Google."
            ),
        )

    def disconnect():
        from docking_matrix.structures.colab_remote import prediction_active

        if prediction_active():
            raise ValueError(
                "Hay una predicción activa. Detén la tarea y revisa Colab antes de desconectar el puente."
            )
        try:
            active_bridge().close()
        except ValueError:
            pass
        set_active_bridge(None)
        return (
            "status",
            "Puente desconectado. La GPU puede seguir activa; gestiona su sesión desde Colab.",
        )

    def poll():
        nonlocal busy
        try:
            ok, result = events.get_nowait()
            busy = False
            window.busy = False
            parent.busy = False
            if ok:
                kind, value = result
                if kind == "url":
                    webbrowser.open(value)
                    status.set("Cuaderno abierto. Autoriza Connect y configura GPU T4.")
                else:
                    status.set(value)
            else:
                status.set(result)
                messagebox.showerror("Conexión Colab", result, parent=window)
        except queue.Empty:
            pass
        if window.winfo_exists():
            window.after(200, poll)

    def close():
        if busy:
            status.set("Espera a que termine la operación de conexión.")
        else:
            window.destroy()

    actions = [
        ("Cuaderno temporal u otra pestaña", open_bridge),
        ("Comprobar conexión", check),
        ("Desconectar puente", disconnect),
    ]
    if saved_notebook:
        actions.insert(0, ("Abrir cuaderno de Drive", lambda: open_bridge(saved_notebook)))
    for label, action in actions:
        ttk.Button(panel, text=label, command=lambda a=action: work(a)).pack(side="left", padx=3)
    window.protocol("WM_DELETE_WINDOW", close)
    poll()
