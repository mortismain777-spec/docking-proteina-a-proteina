"""Intercambio manual con el notebook de ColabFold; no controla servicios de Google."""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from docking_matrix.structures.colabfold_provider import COLABFOLD_NOTEBOOK
from docking_matrix.structures.sequence_models import exact_chain_pdb, selected_sequence
from docking_matrix.structures.sequences import ProteinSequence
from docking_matrix.structures.structure_cache import pdb_info


def preferred_mode(preferences):
    """Un usuario que ya activó el proveedor local conserva esa modalidad."""
    return preferences.get("colabfold_mode") or (
        "local" if "colabfold" in preferences.get("provider_order", []) else "google_colab"
    )


def notebook_url(value=None):
    url = value or COLABFOLD_NOTEBOOK
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname != "colab.research.google.com"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise ValueError("Usa una URL HTTPS de colab.research.google.com para el cuaderno.")
    return url


def prepare_request(directory, record, residue_range=None, url=None):
    """Guarda identidad y rango para volver del notebook sin perder numeración."""
    sequence, start = selected_sequence(record, residue_range)
    folder = Path(directory) / ("colab_" + uuid.uuid4().hex[:12])
    folder.mkdir(parents=True)
    jobname = f"dm_{record.sha256[:12]}_{start}_{start+len(sequence)-1}"
    request = {
        "schema": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "jobname": jobname,
        "record": record.to_dict(),
        "residue_range": list(residue_range) if residue_range else None,
        "modeled_sequence_sha256": hashlib.sha256(sequence.encode()).hexdigest(),
        "notebook_url": notebook_url(url),
        "status": "awaiting_notebook",
    }
    path = folder / "colab_request.json"
    path.write_text(json.dumps(request, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "input.fasta").write_text(f">{jobname}\n{sequence}\n", encoding="ascii")
    (folder / "secuencia.txt").write_text(sequence, encoding="ascii")
    (folder / "INSTRUCCIONES.txt").write_text(
        "1. Abre el cuaderno: " + request["notebook_url"] + "\n"
        "2. Pega secuencia.txt en query_sequence (sin encabezado FASTA).\n"
        "3. Usa jobname: " + jobname + "\n"
        "4. Usa GPU T4 si está disponible, num_relax=0, template_mode=none y model_type=alphafold2_ptm.\n"
        "5. Ejecuta todas las celdas. No actives planes pagos ni montes Drive para esta tarea.\n"
        "6. Descarga el ZIP de resultados y usa Importar resultado Colab en Docking Matrix.\n"
        "La app no inicia la ejecución ni recibe automáticamente los resultados. Google puede limitar la GPU gratuita.\n",
        encoding="utf-8",
    )
    return path


def read_request(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != 1:
        raise ValueError("Versión de solicitud Colab no compatible.")
    fields = set(ProteinSequence.__dataclass_fields__)
    record = ProteinSequence(**{k: v for k, v in data["record"].items() if k in fields})
    sequence, start = selected_sequence(record, data.get("residue_range"))
    if (
        record.sha256 != data["record"]["sha256"]
        or hashlib.sha256(sequence.encode()).hexdigest() != data["modeled_sequence_sha256"]
    ):
        raise ValueError("La secuencia o intervalo de la solicitud cambió; prepara otra solicitud.")
    notebook_url(data["notebook_url"])
    return data, record, sequence, start


def import_result(request_path, result_path):
    """Lee ZIP/PDB, verifica identidad exacta y conserva el original sin ejecutar archivos."""
    data, record, sequence, start = read_request(request_path)
    source = Path(result_path).resolve()
    if source.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("Resultado supera el límite local de 512 MiB.")
    folder = Path(request_path).resolve().parent / ("result_" + uuid.uuid4().hex[:10])
    folder.mkdir()
    selected_name = source.name
    artifacts = []
    if source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as archive:
            files = [i for i in archive.infolist() if not i.is_dir()]
            if (
                len(files) > 2000
                or sum(i.file_size for i in files) > 512 * 1024 * 1024
                or any(i.file_size > 100 * 1024 * 1024 for i in files)
            ):
                raise ValueError(
                    "ZIP demasiado grande; importa sólo el PDB o reduce los artefactos."
                )
            for entry in files:
                parts = PurePosixPath(entry.filename.replace("\\", "/"))
                if parts.is_absolute() or ".." in parts.parts or ":" in entry.filename:
                    raise ValueError("ZIP con rutas no seguras; no se extrajo ningún archivo.")
            models = [
                i
                for i in files
                if "rank_001" in PurePosixPath(i.filename).name
                and i.filename.lower().endswith(".pdb")
            ]
            if not models:
                raise ValueError("El ZIP no contiene un modelo rank_001 PDB reconocible.")
            models.sort(key=lambda i: ("unrelaxed" in i.filename, i.filename))
            selected_name = models[0].filename
            model_text = archive.read(models[0]).decode("utf-8")
            # Se conservan datos, no scripts del archivo recibido. No se usa extractall.
            for index, entry in enumerate(files):
                if PurePosixPath(entry.filename).suffix.lower() in (
                    ".json",
                    ".a3m",
                    ".txt",
                    ".log",
                    ".bib",
                ):
                    name = f"{index:04d}_" + PurePosixPath(entry.filename).name
                    (folder / name).write_bytes(archive.read(entry))
                    artifacts.append({"original": entry.filename, "saved": name})
    elif source.suffix.lower() == ".pdb":
        model_text = source.read_text(encoding="utf-8")
    else:
        raise ValueError("Selecciona el PDB o ZIP de resultados descargado desde ColabFold.")
    target = folder / "colabfold.pdb"
    mapping = exact_chain_pdb(model_text, "PDB", sequence, start, target)
    original = folder / ("original" + source.suffix.lower())
    shutil.copyfile(source, original)
    info = pdb_info(target, "ColabFold", sequence)
    result = {
        "path": str(target),
        "source": data["notebook_url"],
        "structure_source": "ColabFold",
        "provider_id": "colabfold",
        "structure_status": "FALLBACK_OK",
        "prediction_method": "ColabFold / AlphaFold 2; notebook Google Colab ejecutado manualmente",
        "execution_mode": "google_colab_manual",
        "user_declared_provider": True,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "input_sequence_sha256": record.sha256,
        "modeled_sequence_sha256": data["modeled_sequence_sha256"],
        "sequence_record": record.to_dict(),
        "residue_range": data.get("residue_range"),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "jobname": data["jobname"],
        "selected_model": selected_name,
        "original_result": str(original),
        "original_result_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
        "artifacts": artifacts,
        **mapping,
        **{k: v for k, v in info.items() if k != "sequence"},
    }
    (folder / "model_metadata.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    data.update(status="imported", last_result=str(folder / "model_metadata.json"))
    temporary = Path(request_path).with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temporary.replace(request_path)
    return record, result


def load_imported_result(request_path):
    """Reabre un modelo archivado sólo si identidad, ubicación y huella siguen válidas."""
    data, record, sequence, start = read_request(request_path)
    if not data.get("last_result"):
        return None
    root = Path(request_path).resolve().parent
    metadata = Path(data["last_result"]).resolve()
    if not metadata.is_relative_to(root):
        raise ValueError("Los metadatos del modelo no están dentro de la solicitud.")
    result = json.loads(metadata.read_text(encoding="utf-8"))
    path = Path(result["path"]).resolve()
    if (
        not path.is_relative_to(root)
        or hashlib.sha256(path.read_bytes()).hexdigest() != result["sha256"]
        or result["input_sequence_sha256"] != record.sha256
    ):
        raise ValueError("El modelo archivado cambió; importa de nuevo un resultado verificado.")
    pdb_info(path, "ColabFold", sequence)
    return record, result
