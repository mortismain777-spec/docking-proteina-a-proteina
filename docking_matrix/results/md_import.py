"""Importa un ZIP de resultados de OpenMM generado por el cuaderno de Colab."""

import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from docking_matrix.structures.data_fetcher import sha256


_MEMBER = re.compile(
    r"(?:complejo\.pdb|procedencia\.json|entorno_colab\.jsonl|"
    r"simulacion/(?:configuracion\.json|entrada\.pdb|sistema\.(?:xml|pdb)|posiciones_nm\.npy|"
    r"contactos\.(?:csv|png)|replica_[1-9]\d*\.dcd|replica_[1-9]\d*_fotogramas/"
    r"(?:\d+\.npz|checkpoint_[01]\.chk)))"
)


def import_colab_results(archive, output):
    output = Path(output).resolve()
    if output.exists():
        raise FileExistsError(f"Ya existe la carpeta {output.name}.")
    with ZipFile(archive) as package, TemporaryDirectory(dir=output.parent) as staging:
        temp = Path(staging) / "resultado"
        members = {}
        for member in package.infolist():
            if _MEMBER.fullmatch(member.filename):
                if member.filename in members:
                    raise ValueError(f"El ZIP contiene dos copias de {member.filename}.")
                members[member.filename] = member
        required = {"simulacion/configuracion.json", "simulacion/entrada.pdb",
                    "simulacion/sistema.pdb", "simulacion/contactos.csv"}
        if not required.issubset(members):
            raise ValueError("El ZIP debe contener una simulación de Colab con fotogramas de producción.")
        if sum(member.file_size for member in members.values()) > shutil.disk_usage(staging).free:
            raise ValueError("Falta espacio libre para importar la simulación.")
        for name, member in members.items():
            path = temp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.open(member) as source, path.open("xb") as target:
                shutil.copyfileobj(source, target)
        run = temp / "simulacion"
        manifest = json.loads((run / "configuracion.json").read_text(encoding="utf-8"))
        if manifest.get("schema") != 2 or not any(p["production"] is not None for p in manifest["progress"]):
            raise ValueError("El ZIP no contiene fotogramas de una ejecución compatible.")
        if sha256(run / "entrada.pdb") != manifest["pose_sha256"]:
            raise ValueError("El PDB de entrada difiere de la huella registrada por Colab.")
        for name in ("sistema.pdb", "sistema.xml", "posiciones_nm.npy"):
            if sha256(run / name) != manifest["prepared"][name]:
                raise ValueError(f"La huella de {name} no coincide con la registrada por Colab.")
        interval = manifest["settings"]["interval"]
        for replica, state in enumerate(manifest["progress"], start=1):
            last = state["production"]
            if last is None:
                continue
            steps = set(range(0, last + 1, interval)) | {last}
            frames = run / f"replica_{replica}_fotogramas"
            if any(not (frames / f"{step}.npz").is_file() for step in steps):
                raise ValueError(f"Faltan fotogramas confirmados de la réplica {replica}.")
        temp.rename(output)
    return output / "simulacion"
