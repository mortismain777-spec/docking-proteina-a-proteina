"""Empaqueta entradas y resultados de una ejecución con un inventario verificable."""

from datetime import datetime, timezone
from importlib import metadata
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from docking_matrix.structures.data_fetcher import sha256


def dependency_versions(packages):
    versions = {}
    for name in packages:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return versions


def export_study(run, archive, *, analysis=None, dockq=None, trajectories=False):
    run, archive = Path(run).resolve(), Path(archive)
    manifest_path = run / "configuracion.json"
    run_info = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = {"openmm/configuracion.json": manifest_path}

    def include(path, name, expected_hash=None):
        path = Path(path)
        if not path.is_file():
            raise ValueError(f"Falta un archivo necesario: {path.name}")
        if expected_hash and sha256(path) != expected_hash:
            raise ValueError(f"El archivo {path.name} cambió desde que se registró su huella.")
        files[name] = path

    include(run / "entrada.pdb", "openmm/entrada.pdb", run_info["pose_sha256"])
    for name, digest in run_info.get("prepared", {}).items():
        if name in ("sistema.pdb", "sistema.xml", "posiciones_nm.npy"):
            include(run / name, f"openmm/{name}", digest)
    for name in ("sistema.pdb", "sistema.xml", "contactos.csv", "contactos.png"):
        if (run / name).is_file():
            include(run / name, f"openmm/{name}")

    pose_info = {}
    if (run.parent / "procedencia.json").is_file():
        source = run.parent / "procedencia.json"
        pose_info = json.loads(source.read_text(encoding="utf-8"))
        if pose_info.get("sha256_exportado") == run_info["pose_sha256"]:
            include(source, "pose/procedencia.json")
        else:
            pose_info = {}
    if pose_info.get("pose_origen"):
        source = Path(pose_info["pose_origen"])
        execution = source.parent.parent
        if (execution / "ejecucion.json").is_file():
            log = execution / "ejecucion.json"
            local = json.loads(log.read_text(encoding="utf-8"))
            include(log, "docking/ejecucion.json")
            for name, role in (("receptor", "receptor"), ("ligando", "ligand")):
                include(execution / "inputs" / f"{name}.pdb", f"docking/{name}.pdb", local.get(f"{role}_sha256"))

    if analysis is not None:
        analysis = Path(analysis)
        info = json.loads((analysis / "analisis.json").read_text(encoding="utf-8"))
        if (info["pose_sha256"] != run_info["pose_sha256"] or
                Path(info["source"]).resolve() != run or
                info["system_sha256"] != sha256(run / "sistema.pdb")):
            raise ValueError("El análisis seleccionado corresponde a otra simulación.")
        for name in ("analisis.json", "rmsd.csv", "rmsd.xlsx", "contactos_pares.csv", "contactos_pares.xlsx",
                     "contactos_residuos.csv", "contactos_residuos.xlsx", "rmsd_y_contactos.png"):
            include(analysis / name, f"analisis/{name}")

    if dockq is not None:
        dockq = Path(dockq)
        info = json.loads(dockq.read_text(encoding="utf-8"))
        if not any(pose["sha256"] == pose_info.get("sha256_origen") for pose in info["poses"]):
            raise ValueError("El informe DockQ no contiene la pose original de esta simulación.")
        reference = Path(info["reference"])
        include(reference, f"dockq/referencia{reference.suffix.lower()}", info["reference_sha256"])
        for index, pose in enumerate(info["poses"], start=1):
            source = Path(pose["pose"])
            include(source, f"dockq/poses/pose_{index:03d}{source.suffix.lower()}", pose["sha256"])
        for name in ("procedencia.json", "dockq.csv", "dockq.xlsx"):
            include(dockq.with_name(name), f"dockq/{name}")

    if trajectories:
        for path in sorted(run.glob("replica_*.dcd")):
            include(path, f"openmm/trayectorias/{path.name}")
        for directory in sorted(run.glob("replica_*_fotogramas")):
            # Incluye las muestras con sus pasos e ignora checkpoints y escrituras temporales.
            replica = int(directory.name.split("_")[1])
            last = run_info["progress"][replica - 1]["production"]
            if last is not None:
                for path in sorted(directory.glob("*.npz")):
                    if path.stem.isdigit() and int(path.stem) <= last:
                        include(path, f"openmm/{directory.name}/{path.name}")

    from docking_matrix.structures.structure_cache import APP_VERSION

    inventory = {"format": 1, "created_at": datetime.now(timezone.utc).isoformat(),
                 "app_version_at_export": APP_VERSION, "OpenMM_at_simulation": run_info["OpenMM"],
                 "packages_at_export": dependency_versions(("openmm", "pdbfixer", "numpy", "matplotlib", "pandas", "gemmi")),
                 "includes": {"analysis": analysis is not None, "DockQ": dockq is not None, "trajectories": trajectories},
                 "sha256": {name: sha256(path) for name, path in files.items()}}
    created = False
    try:
        with ZipFile(archive, "x", compression=ZIP_DEFLATED, compresslevel=3) as package:
            created = True
            for name, path in files.items():
                package.write(path, name)
                if sha256(path) != inventory["sha256"][name]:
                    raise ValueError(f"El archivo {path.name} cambió durante la exportación. Pausa la simulación o espera a que termine.")
            package.writestr("inventario.json", json.dumps(inventory, ensure_ascii=False, indent=2))
    except Exception:
        if created:
            archive.unlink()
        raise
    return archive
