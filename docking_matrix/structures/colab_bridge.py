"""Cliente determinista del puente oficial; tokens sólo en memoria, nunca en lotes."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

_active = None


def active_bridge():
    if _active is None:
        raise ValueError(
            "NEEDS_CONNECTION: conecta Google Colab antes de generar estructuras automáticamente."
        )
    return _active


def set_active_bridge(bridge):
    global _active
    _active = bridge


class ColabBridge:
    def __init__(self, python, log_directory):
        self.python = Path(python)
        self.log_directory = Path(log_directory)
        self.process = None
        self.url = ""
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._pending = {}
        self._counter = 0
        self._fatal = ""

    def start(self):
        if self.process and self.process.poll() is None:
            return self.url
        if not self.python.is_file():
            raise ValueError(
                "Falta instalar el conector Google Colab. Ejecuta .venv\\Scripts\\python setup_colab_bridge.py una sola vez desde la carpeta de la app."
            )
        self.log_directory.mkdir(parents=True, exist_ok=True)
        self._log = (self.log_directory / "bridge.log").open("a", encoding="utf-8")
        self._ready.clear()
        self._fatal = ""
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}
        self.process = subprocess.Popen(
            [str(self.python), "-u", str(Path(__file__).with_name("colab_bridge_worker.py"))],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._log,
            text=True,
            encoding="utf-8",
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        self._reader = threading.Thread(target=self._read, args=(self.process,), daemon=True)
        self._reader.start()
        if not self._ready.wait(45):
            self.close()
            raise RuntimeError("El conector no inició; revisa bridge.log.")
        if self._fatal:
            detail = self._fatal
            self.close()
            raise RuntimeError(detail)
        if not self.url:
            self.close()
            raise RuntimeError("El conector se cerró durante el inicio; revisa bridge.log.")
        return self.url

    def _read(self, process):
        try:
            for line in process.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if message.get("event") == "ready":
                    self.url = message["url"]
                    self._ready.set()
                elif message.get("event") == "fatal":
                    self._fatal = message["error"]
                    self._ready.set()
                elif "id" in message:
                    with self._lock:
                        pending = self._pending.get(message["id"])
                    if pending:
                        pending[1].update(message)
                        pending[0].set()
        finally:
            self._ready.set()
            with self._lock:
                for event, data in self._pending.values():
                    data.setdefault("error", "Se cerró la conexión con Google Colab.")
                    event.set()

    def request(self, operation, timeout=60, stop=None, **values):
        if stop is not None and stop.is_set():
            raise InterruptedError("Operación detenida antes de enviarse a Colab.")
        if not self.process or self.process.poll() is not None:
            raise RuntimeError("El conector no está iniciado.")
        event, data = threading.Event(), {}
        with self._lock:
            self._counter += 1
            identifier = self._counter
            self._pending[identifier] = (event, data)
            message = {"id": identifier, "op": operation, **values}
            if operation == "call":
                message["timeout"] = max(1, timeout - 1)
            try:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            except OSError:
                self._pending.pop(identifier, None)
                raise
        begun = time.monotonic()
        try:
            while not event.wait(0.2):
                if (stop is not None and stop.is_set()) or time.monotonic() - begun > timeout:
                    with self._lock:
                        self.process.stdin.write(
                            json.dumps({"op": "cancel", "target": identifier}) + "\n"
                        )
                        self.process.stdin.flush()
                    if stop is not None and stop.is_set():
                        raise InterruptedError(
                            "Operación detenida; comprueba el cuaderno de Colab."
                        )
                    raise TimeoutError("Google Colab no respondió a tiempo; comprueba su conexión.")
            if "error" in data:
                raise RuntimeError(data["error"])
            return data.get("result")
        finally:
            with self._lock:
                self._pending.pop(identifier, None)

    def close(self):
        if self.process and self.process.poll() is None:
            try:
                self.process.stdin.write('{"op":"close"}\n')
                self.process.stdin.flush()
                self.process.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait(timeout=5)
        if hasattr(self, "_reader"):
            self._reader.join(timeout=5)
        if self.process:
            for pipe in (self.process.stdin, self.process.stdout):
                if pipe:
                    pipe.close()
        self.url = ""
        if hasattr(self, "_log"):
            self._log.close()
