"""ColabFold opcional por subprocess; nunca instala pesos ni automatiza Google Colab."""

from __future__ import annotations
import hashlib
import json
import os
import shutil
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from docking_matrix.structures.sequence_models import exact_chain_pdb

COLABFOLD_NOTEBOOK = (
    "https://colab.research.google.com/github/sokrypton/ColabFold/blob/main/AlphaFold2.ipynb"
)


class ColabFoldProvider:
    def __init__(self, settings=None):
        self.settings = dict(settings or {})

    def command(self):
        command = self.settings.get("command", ["colabfold_batch"])
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(v, str) and v for v in command)
        ):
            raise ValueError(
                "ColabFold: command debe ser una lista de ejecutable y argumentos, sin shell."
            )
        distribution = self.settings.get("wsl_distribution")
        return (["wsl", "-d", distribution, "--exec"] if distribution else []) + command

    def check(self):
        command = self.command()
        if not Path(command[0]).is_file() and not shutil.which(command[0]):
            raise ValueError(
                "ColabFold no instalado/configurado. Usa exportación FASTA para el notebook oficial o configura colabfold_batch."
            )
        kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        check = subprocess.run(
            command + ["--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            **kwargs,
        )
        if check.returncode:
            raise ValueError("ColabFold no está disponible: " + check.stderr[-1200:])
        prefix = (
            ["wsl", "-d", self.settings["wsl_distribution"], "--exec"]
            if self.settings.get("wsl_distribution")
            else []
        )
        try:
            gpu = subprocess.run(
                prefix + ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True,
                text=True,
                timeout=15,
                **kwargs,
            )
            gpu_info = gpu.stdout.strip() if gpu.returncode == 0 else "No detectada por nvidia-smi"
        except (OSError, subprocess.TimeoutExpired):
            gpu_info = "No detectada por nvidia-smi"
        return {
            "command": command,
            "gpu": gpu_info,
            "help_sha256": hashlib.sha256(check.stdout.encode()).hexdigest(),
            "installation_revision": self.settings.get("installation_revision") or "unverified",
            "note": "nvidia-smi no confirma compatibilidad JAX/CUDA. El cálculo puede consultar un MSA remoto.",
        }

    def _path(self, path):
        if not self.settings.get("wsl_distribution"):
            return str(Path(path).resolve())
        result = subprocess.run(
            [
                "wsl",
                "-d",
                self.settings["wsl_distribution"],
                "--exec",
                "wslpath",
                "-a",
                str(Path(path).resolve()),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if result.returncode or not result.stdout.strip():
            raise ValueError("No se pudo traducir la ruta para WSL: " + result.stderr)
        return result.stdout.strip()

    def predict(self, fetcher, record, sequence, start, available=None):
        if len(sequence) > int(self.settings.get("max_length", 1000)):
            raise ValueError("ColabFold: secuencia supera el límite configurado; no se truncó.")
        available = available or self.check()
        if available["gpu"].startswith("No detectada") and not self.settings.get(
            "allow_cpu", False
        ):
            raise ValueError(
                "No se detectó GPU NVIDIA. Revisa ColabFold/JAX o activa explícitamente CPU (puede ser muy lento)."
            )
        job = "colabfold_" + uuid.uuid4().hex
        directory = fetcher.directory / job
        directory.mkdir()
        fasta, output = directory / "input.fasta", directory / "output"
        fasta.write_text(f">query\n{sequence}\n", encoding="ascii")
        command = self.command() + [
            self._path(fasta),
            self._path(output),
            "--model-type",
            "alphafold2_ptm",
            "--num-recycle",
            str(int(self.settings.get("num_recycle", 3))),
            "--random-seed",
            str(int(self.settings.get("random_seed", 0))),
        ]
        if self.settings.get("allow_cpu", False) and available["gpu"].startswith("No detectada"):
            # ColabFold actual no ofrece --cpu; JAX permite seleccionar la plataforma.
            if self.settings.get("wsl_distribution"):
                command = command[:4] + ["env", "JAX_PLATFORMS=cpu"] + command[4:]
        environment = dict(os.environ)
        if self.settings.get("allow_cpu", False) and available["gpu"].startswith("No detectada"):
            environment["JAX_PLATFORMS"] = "cpu"
        manifest = {
            "job_id": job,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": "running",
            "settings": self.settings,
            "command": command,
            "environment": available,
            "sequence_sha256": record.sha256,
            "modeled_sequence_sha256": hashlib.sha256(sequence.encode()).hexdigest(),
        }
        path = directory / "prediction.json"
        path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        fetcher.callback(
            {
                "kind": "message",
                "text": f"ColabFold: iniciando {len(sequence)} residuos; registro en {directory}",
            }
        )
        begun = time.monotonic()
        timeout = int(self.settings.get("timeout_seconds", 14400))
        try:
            with (directory / "process.log").open("w", encoding="utf-8") as log:
                process = subprocess.Popen(
                    command,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env=environment,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                while process.poll() is None:
                    if (
                        fetcher.stop is not None and fetcher.stop.is_set()
                    ) or time.monotonic() - begun > timeout:
                        process.terminate()
                        try:
                            process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                        if fetcher.stop is not None and fetcher.stop.is_set():
                            raise InterruptedError(
                                "Predicción detenida. Revisa procesos de WSL si usaste un lanzador externo."
                            )
                        raise TimeoutError(
                            "ColabFold agotó el tiempo configurado; consulta process.log."
                        )
                    time.sleep(0.2)
                if process.returncode:
                    raise ValueError(
                        f"ColabFold terminó con código {process.returncode}; consulta {directory / 'process.log'}"
                    )
            models = sorted(output.glob("*rank_001*.pdb"))
            if not models:
                raise ValueError(
                    "ColabFold no generó un modelo rank_001 PDB reconocible; no se eligió otro archivo arbitrariamente."
                )
            # El modelo relajado tiene prioridad si existe; conservar todos los originales.
            models.sort(key=lambda p: ("unrelaxed" in p.name, p.name))
            target = directory / "selected.pdb"
            mapping = exact_chain_pdb(models[0].read_text(), "PDB", sequence, start, target)
            manifest.update(
                status="completed",
                selected_model=str(models[0]),
                artifacts=[str(p.relative_to(directory)) for p in output.rglob("*") if p.is_file()],
            )
            return {
                "path": str(target.resolve()),
                "source": str(models[0].resolve()),
                "provider_id": "colabfold",
                "structure_source": "ColabFold",
                "structure_status": "FALLBACK_OK",
                "prediction_method": "ColabFold / AlphaFold2 PTM; nueva predicción de monómero",
                "prediction": manifest,
                "prediction_directory": str(directory.resolve()),
                **mapping,
            }
        except BaseException as exc:
            manifest.update(
                status="interrupted" if isinstance(exc, InterruptedError) else "failed",
                error=str(exc),
            )
            raise
        finally:
            manifest["elapsed_seconds"] = round(time.monotonic() - begun, 3)
            path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
