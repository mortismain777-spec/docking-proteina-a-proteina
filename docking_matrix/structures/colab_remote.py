"""Predicción en un cuaderno autorizado mediante el puente oficial de Google."""

from __future__ import annotations

import base64
import hashlib
import json
import threading
from pathlib import Path

from docking_matrix.structures.colab_bridge import active_bridge
from docking_matrix.structures.colab_handoff import prepare_request, import_result

VERSION = "1.6.3"
PROTOCOL = "colab-mcp-af2-ptm-v1"
_prediction_lock = threading.Lock()


def prediction_active():
    return _prediction_lock.locked()


def configuration(preferences):
    """Sólo parámetros reproducibles; ninguna URL de conexión ni credencial."""
    return {
        **preferences.get("colabfold", {}),
        "execution_mode": preferences.get("colabfold_mode", "local"),
    }


def payload(result):
    if result.get("is_error") or result.get("isError"):
        raise RuntimeError("Colab rechazó la operación: " + str(result.get("content", ""))[:1500])
    data = result.get("structured_content") or result.get("structuredContent") or result.get("data")
    if isinstance(data, dict):
        return data
    for block in result.get("content", []):
        if block.get("type") == "text":
            try:
                value = json.loads(block["text"])
                if isinstance(value, dict):
                    return value
            except ValueError:
                pass
    raise RuntimeError("Respuesta del puente Colab no reconocida.")


def output_value(result, marker="DM_RESULT:"):
    outputs = payload(result).get("outputs", [])
    for output in outputs:
        if output.get("output_type") == "error":
            raise RuntimeError(
                str(output.get("ename", "Error")) + ": " + str(output.get("evalue", ""))
            )
    text = "".join("".join(o.get("text", [])) for o in outputs if o.get("output_type") == "stream")
    for line in reversed(text.splitlines()):
        if line.startswith(marker):
            return json.loads(line[len(marker) :])
    raise RuntimeError(
        "Colab no devolvió la confirmación esperada. Revisa el cuaderno antes de reintentar. "
        + text[-1200:]
    )


def execute(bridge, code, stop=None, timeout=14400):
    # Cada operación añade su propia celda; nunca sobrescribe código del usuario.
    cell = payload(
        bridge.request(
            "call",
            name="add_code_cell",
            arguments={"cellIndex": 0, "language": "python", "code": code},
            stop=stop,
        )
    )["newCellId"]
    return output_value(
        bridge.request(
            "call", name="run_code_cell", arguments={"cellId": cell}, timeout=timeout, stop=stop
        )
    )


def setup_code():
    return """# Docking Matrix: instalación en el disco temporal de Google, sin montar Drive.
import subprocess, sys, json, importlib.metadata, shutil
if shutil.which("nvidia-smi") is None:
    raise RuntimeError("Colab no asignó una GPU NVIDIA. Elige GPU T4 en Entorno de ejecución y reconecta el mismo cuaderno.")
gpu = subprocess.check_output(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"], text=True).strip()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "colabfold[alphafold-minus-jax]==1.6.3"], check=True)
print("DM_RESULT:" + json.dumps({"version": importlib.metadata.version("colabfold"), "gpu": gpu}))
"""


def prediction_code(sequence, job, recycles, seed):
    # Valores interpolados como JSON, nunca concatenados en órdenes de shell.
    parameters = json.dumps(dict(sequence=sequence, job=job, recycles=recycles, seed=seed))
    return (
        """# Docking Matrix: proteína individual; MSA remoto MMseqs2; sin plantillas.
import json, pathlib, subprocess, hashlib, zipfile
p = json.loads("""
        + repr(parameters)
        + """)
root = pathlib.Path("/content/docking_matrix") / p["job"]
root.mkdir(parents=True, exist_ok=False)
fasta = root / "input.fasta"
fasta.write_text(">query\\n" + p["sequence"] + "\\n")
out = root / "models"
with (root / "prediction.log").open("w") as log:
    run = subprocess.run(["colabfold_batch", str(fasta), str(out), "--model-type", "alphafold2_ptm", "--num-models", "5", "--num-recycle", str(p["recycles"]), "--random-seed", str(p["seed"])], stdout=log, stderr=subprocess.STDOUT)
if run.returncode:
    raise RuntimeError((root / "prediction.log").read_text()[-6000:])
archive = root / "result.zip"
with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
    for path in root.rglob("*"):
        if path.is_file() and path != archive and path.suffix.lower() in (".pdb", ".json", ".a3m", ".log", ".bib", ".txt"):
            z.write(path, path.relative_to(root))
size = archive.stat().st_size
if size > 80*1024*1024:
    raise RuntimeError("Resultado supera 80 MiB; descargar manualmente desde el cuaderno.")
print("DM_RESULT:" + json.dumps({"size": size, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "job": p["job"]}))
"""
    )


def download_code(job, offset, length):
    # Ruta generada por la app, sin aceptar rutas arbitrarias del servidor.
    return (
        "import pathlib,base64,json\n"
        f"p=pathlib.Path('/content/docking_matrix')/{job!r}/'result.zip'\n"
        f"with p.open('rb') as f:\n    f.seek({offset})\n    data=f.read({length})\n"
        "print('DM_RESULT:'+json.dumps({'data':base64.b64encode(data).decode('ascii')}))"
    )


class RemoteColabFoldProvider:
    def __init__(self, settings=None):
        self.settings = settings or {}

    def check(self):
        bridge = active_bridge()
        if not bridge.request("status").get("connected"):
            raise ValueError(
                "NEEDS_CONNECTION: abre Conectar Google Colab y autoriza Connect en el cuaderno."
            )
        names = {t["name"] for t in bridge.request("tools")}
        if not {"add_code_cell", "run_code_cell"} <= names:
            raise ValueError(
                "El cuaderno no ofrece las herramientas oficiales de ejecución esperadas."
            )
        return {
            "installation_revision": f"colabfold-{VERSION}/{PROTOCOL}",
            "execution_mode": "google_colab_auto",
        }

    def cache_identity(self):
        return {
            "installation_revision": f"colabfold-{VERSION}/{PROTOCOL}",
            "execution_mode": "google_colab_auto",
        }

    def predict(self, fetcher, record, sequence, start, available=None):
        if not 1 <= len(sequence) <= int(self.settings.get("max_length", 1000)):
            raise ValueError(
                "ColabFold: longitud fuera del límite configurado (predeterminado 1000)."
            )
        recycles = int(self.settings.get("num_recycle", 3))
        seed = int(self.settings.get("random_seed", 0))
        if not 0 <= recycles <= 100 or not 0 <= seed <= 2147483647:
            raise ValueError("Reciclados o semilla fuera de rango.")
        if not _prediction_lock.acquire(blocking=False):
            raise RuntimeError(
                "Ya hay una predicción Colab activa en esta app; espera a que termine."
            )
        try:
            bridge = active_bridge()
            self.check()
            interval = (start, start + len(sequence) - 1)
            request = prepare_request(fetcher.directory, record, interval)
            data = json.loads(request.read_text(encoding="utf-8"))
            job = data["jobname"] + "_" + request.parent.name.removeprefix("colab_")
            data.update(
                jobname=job,
                execution_mode="google_colab_auto",
                notebook_url="https://colab.research.google.com/",
            )
            request.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            (request.parent / "INSTRUCCIONES.txt").write_text(
                "Solicitud automática mediante el puente oficial de Google. Conserva el cuaderno abierto.\n"
                "Si se interrumpe la conexión, revisa el cuaderno antes de reintentar; el cálculo puede seguir activo.\n",
                encoding="utf-8",
            )
            fetcher.callback(
                {
                    "kind": "message",
                    "text": "ColabFold: preparando GPU y dependencias en Google; puede tardar varios minutos.",
                }
            )
            runtime = execute(bridge, setup_code(), fetcher.stop, 1200)
            if runtime.get("version") != VERSION:
                raise RuntimeError("Versión ColabFold inesperada; no se inició la predicción.")
            code = prediction_code(sequence, job, recycles, seed)
            (request.parent / "prediction.py").write_text(code, encoding="utf-8")
            fetcher.callback(
                {
                    "kind": "message",
                    "text": f"ColabFold: calculando {job} en {runtime['gpu']}. Conserva abierto Colab.",
                }
            )
            manifest = execute(
                bridge, code, fetcher.stop, int(self.settings.get("timeout_seconds", 14400))
            )
            size = manifest.get("size")
            if (
                type(size) is not int
                or not 0 < size <= 80 * 1024 * 1024
                or manifest.get("job") != job
            ):
                raise RuntimeError("Manifest de resultados inválido.")
            target = request.parent / "result.zip"
            digest = hashlib.sha256()
            with target.open("wb") as stream:
                for offset in range(0, size, 192 * 1024):
                    length = min(192 * 1024, size - offset)
                    part = execute(bridge, download_code(job, offset, length), fetcher.stop, 120)
                    chunk = base64.b64decode(part["data"], validate=True)
                    if len(chunk) != length:
                        raise RuntimeError(
                            "Transferencia Colab incompleta; resultado no importado."
                        )
                    stream.write(chunk)
                    digest.update(chunk)
            if digest.hexdigest() != manifest.get("sha256"):
                raise RuntimeError(
                    "La huella del ZIP recibido no coincide; resultado no importado."
                )
            _, result = import_result(request, target)
            result.update(available or {})
            result.update(
                execution_mode="google_colab_auto",
                user_declared_provider=False,
                prediction_method="ColabFold / AlphaFold 2; Google Colab, puente oficial MCP",
                protocol=PROTOCOL,
                colabfold_version=VERSION,
                runtime=runtime,
                parameters={
                    "model_type": "alphafold2_ptm",
                    "num_models": 5,
                    "num_recycle": recycles,
                    "random_seed": seed,
                    "templates": False,
                    "msa_mode": "mmseqs2",
                    "relax": False,
                },
            )
            (Path(result["path"]).parent / "model_metadata.json").write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            return result
        finally:
            _prediction_lock.release()
