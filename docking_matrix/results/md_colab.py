"""Exporta un cuaderno ejecutable en Colab y un ZIP de entradas sin credenciales."""

from dataclasses import asdict
import json
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from docking_matrix.project_paths import PROJECT_ROOT
from docking_matrix.structures.data_fetcher import sha256


def export_colab(pose, settings, openmm_version="8.6.1"):
    pose = Path(pose)
    out = pose.parent
    request = {"id": uuid4().hex, "settings": asdict(settings), "sha256": sha256(pose)}
    archive = out / "entrada_openmm_colab.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as package:
        package.write(pose, "complejo.pdb")
        package.write(out / "procedencia.json", "procedencia.json")
        package.writestr("solicitud.json", json.dumps(request, indent=2))

    def code(source):
        return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [],
                "source": source.splitlines(keepends=True)}

    def markdown(source):
        return {"cell_type": "markdown", "metadata": {}, "source": source.splitlines(keepends=True)}

    options = '''# Configuración de la sesión
USAR_GPU = False             # Activa GPU en Colab antes de cambiar a True.
GUARDAR_EN_DRIVE = False     # True conserva los checkpoints si se desconecta la sesión.
INSTALAR_PAQUETES = True
'''
    requirements = (PROJECT_ROOT / "requirements-md.txt").read_text(encoding="utf-8").splitlines()
    extras = [entry for entry in requirements if entry and not entry.startswith("openmm")]
    install = f'''import subprocess, sys
if INSTALAR_PAQUETES:
    openmm_requirement = "openmm" + ("[cuda12]" if USAR_GPU else "") + "=={openmm_version}"
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", openmm_requirement, *{extras!r}], check=True)
'''
    upload = '''import io, re
from google.colab import files
from zipfile import ZipFile

uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Sube solamente el ZIP de entradas de Docking Matrix.")
with ZipFile(io.BytesIO(next(iter(uploaded.values())))) as package:
    members = ("solicitud.json", "complejo.pdb", "procedencia.json")
    if any(package.getinfo(name).file_size > 20_000_000 for name in members):
        raise ValueError("El ZIP supera el tamaño esperado para una entrada.")
    request = json.loads(package.read("solicitud.json"))
    pose_bytes = package.read("complejo.pdb")
    provenance = package.read("procedencia.json")
if not re.fullmatch("[a-f0-9]{32}", request["id"]) or hashlib.sha256(pose_bytes).hexdigest() != request["sha256"]:
    raise ValueError("La solicitud o la huella del PDB no son válidas.")

if GUARDAR_EN_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    home = Path("/content/drive/MyDrive/DockingMatrix_MD")
else:
    home = Path("/content/DockingMatrix_MD")
workspace = home / request["id"]
workspace.mkdir(parents=True, exist_ok=True)
pose_file = workspace / "complejo.pdb"
pose_file.write_bytes(pose_bytes)
(workspace / "procedencia.json").write_bytes(provenance)
run_directory = workspace / "simulacion"
settings = SimulationSettings(**request["settings"])
'''
    run = '''platform = "CUDA" if USAR_GPU else "CPU"
if (run_directory / "configuracion.json").exists():
    saved = json.loads((run_directory / "configuracion.json").read_text(encoding="utf-8"))
    if saved["pose_sha256"] != request["sha256"] or saved["settings"] != request["settings"] or saved["platform"] != platform:
        raise ValueError("El PDB, los ajustes o el modo CPU/GPU difieren de la ejecución guardada.")
    resume_simulation(run_directory, progress=print)
else:
    simulate(pose_file, run_directory, settings, progress=print, platform=platform)
'''
    download = '''# Se puede descargar también después de interrumpir la celda de simulación.
if not (run_directory / "configuracion.json").exists():
    raise ValueError("Aún no hay resultados de la simulación.")
result = shutil.make_archive(str(Path.cwd() / ("OpenMM_" + request["id"])), "zip", workspace)
files.download(result)
'''
    engine = Path(__file__).with_name("md_engine.py").read_text(encoding="utf-8")
    notebook = {
        "nbformat": 4, "nbformat_minor": 4,
        "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
        "cells": [markdown(
            "# Docking Matrix · Dinámica molecular en Google Colab\n"
            "Ejecuta las celdas en orden y sube `entrada_openmm_colab.zip`. Por defecto usa CPU. "
            "Para CUDA, selecciona un entorno con GPU antes de activar `USAR_GPU`. "
            "Colab asigna recursos según disponibilidad. Si eliges Drive, conserva el ZIP original y "
            "vuelve a subirlo para abrir el mismo punto de control. OpenMM exige una versión y hardware compatibles. "
            "Interrumpe la celda de simulación para pausar y ejecuta la última celda para descargar el informe y las trayectorias."
        ), code(options), code(install), code(engine), code(upload), code(run), code(download)],
    }
    target = out / "OpenMM_Docking_Matrix_Colab.ipynb"
    target.write_text(json.dumps(notebook, ensure_ascii=False, indent=2), encoding="utf-8")
    return target, archive
