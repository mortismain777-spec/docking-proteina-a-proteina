"""Motor OpenMM reutilizable en escritorio y en el cuaderno exportado."""

import csv
from dataclasses import asdict, dataclass
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import random
import shutil
import sys

import numpy as np


PROTOCOL = {"forcefield": ["amber14-all.xml", "amber14/tip3p.xml"], "temperature_K": 300,
            "timestep_fs": 2, "ionic_strength_M": 0.15, "contact_cutoff_A": 8,
            "ensemble": "NVT", "reference_contacts": "inicio de producción de cada réplica",
            "solvent": {"model": "tip3p", "padding_nm": 1.2, "box": "cube", "pH": 7.0},
            "system": {"nonbonded": "PME", "cutoff_nm": 1.0, "constraints": "HBonds"},
            "integrator": {"name": "LangevinMiddleIntegrator", "friction_per_ps": 1}}
COLUMNS = ("Replica", "Paso", "Tiempo_ps", "Contactos_CA", "Fraccion_contactos_iniciales", "Energia_kJ_mol")


@dataclass(frozen=True)
class SimulationSettings:
    steps: int = 1000
    equilibration_steps: int = 500
    interval: int = 100
    replicas: int = 1
    seed: int = 2026
    minimization_iterations: int = 200

    def __post_init__(self):
        if min(self.steps, self.interval, self.replicas, self.seed, self.minimization_iterations) < 1:
            raise ValueError("Pasos, intervalo, réplicas, semilla y minimización deben ser positivos.")
        if self.equilibration_steps < 0 or self.interval > self.steps:
            raise ValueError("Usa un equilibrado no negativo y un intervalo dentro de la producción.")
        if self.seed + 2 * self.replicas >= 2**31:
            raise ValueError("Reduce la semilla o el número de réplicas.")


def _sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(65536), b""):
            digest.update(data)
    return digest.hexdigest()


def _write(path, data):
    temp = path.with_name(path.name + ".tmp")
    with temp.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def _frame(path, **data):
    temp = path.with_name(path.name + ".tmp")
    with temp.open("wb") as stream:
        np.savez_compressed(stream, **data)
        stream.flush()
        os.fsync(stream.fileno())
    temp.replace(path)


def _check_stop(stop):
    if stop is not None and stop.is_set():
        raise InterruptedError("Simulación detenida. Reanuda desde el último punto de control guardado.")


def contact_map(positions, box, chain_a, chain_b):
    """Contactos intercadena entre Cα a menos de 8 Å con periodicidad."""
    delta = positions[chain_a, None, :] - positions[None, chain_b, :]
    fractional = delta @ np.linalg.inv(box)
    delta = (fractional - np.rint(fractional)) @ box
    return np.einsum("...i,...i->...", delta, delta) < 0.8**2


def _prepare(output, settings, manifest, mm, app, unit, PDBFixer):
    fixer = PDBFixer(filename=str(output / "entrada.pdb"), platform=mm.Platform.getPlatformByName("CPU"))
    fixer.findMissingResidues()
    fixer.missingResidues = {}  # Los tramos ausentes no se inventan.
    fixer.findNonstandardResidues()
    fixer.replaceNonstandardResidues()
    fixer.removeHeterogens(False)
    fixer.findMissingAtoms()
    fixer.addMissingAtoms(seed=settings.seed)
    forcefield = app.ForceField(*PROTOCOL["forcefield"])
    random_state = random.getstate()
    try:
        random.seed(settings.seed)
        solvent = PROTOCOL["solvent"]
        fixer.addMissingHydrogens(solvent["pH"])
        modeller = app.Modeller(fixer.topology, fixer.positions)
        modeller.addSolvent(forcefield, model=solvent["model"], padding=solvent["padding_nm"] * unit.nanometer,
                            ionicStrength=PROTOCOL["ionic_strength_M"] * unit.molar, boxShape=solvent["box"])
    finally:
        random.setstate(random_state)
    with (output / "sistema.pdb").open("w", encoding="ascii") as stream:
        app.PDBFile.writeFile(modeller.topology, modeller.positions, stream, keepIds=True)
    np.save(output / "posiciones_nm.npy", modeller.positions.value_in_unit(unit.nanometer))
    system = forcefield.createSystem(modeller.topology, nonbondedMethod=app.PME,
                                     nonbondedCutoff=PROTOCOL["system"]["cutoff_nm"] * unit.nanometer,
                                     constraints=app.HBonds)
    _write(output / "sistema.xml", mm.XmlSerializer.serialize(system).encode("utf-8"))
    manifest["prepared"] = {name: _sha(output / name) for name in
                            ("sistema.pdb", "sistema.xml", "posiciones_nm.npy")}


def _report(output, manifest, topology, settings, app, unit):
    from matplotlib.figure import Figure

    figure = Figure(figsize=(8, 4.5), layout="constrained")
    total, fraction = figure.subplots(2, 1, sharex=True)
    sampled = False
    with (output / "contactos.tmp").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        for replica, state in enumerate(manifest["progress"], 1):
            last = state["production"]
            if last is None:
                continue
            sampled = True
            times, counts, fractions = [], [], []
            frames = output / f"replica_{replica}_fotogramas"
            temporary = output / f"replica_{replica}.dcd.tmp"
            with temporary.open("wb") as stream_dcd:
                dcd = app.DCDFile(stream_dcd, topology, 2 * unit.femtoseconds, firstStep=0,
                                  interval=settings.interval)
                steps = list(range(0, last + 1, settings.interval))
                if last % settings.interval:
                    steps.append(last)
                for step in steps:
                    with np.load(frames / f"{step}.npz", allow_pickle=False) as frame:
                        count = int(frame["count"])
                        retained = float(frame["fraction"])
                        retained = retained if np.isfinite(retained) else None
                        writer.writerow(dict(zip(COLUMNS, (replica, step, step * .002, count,
                                                            retained, float(frame["energy"])))))
                        times.append(step * .002)
                        counts.append(count)
                        fractions.append(retained)
                        if step % settings.interval == 0:
                            dcd.writeModel(frame["positions"] * unit.nanometer,
                                           periodicBoxVectors=frame["box"] * unit.nanometer)
            temporary.replace(output / f"replica_{replica}.dcd")
            total.plot(times, counts, label=f"Réplica {replica}")
            fraction.plot(times, fractions)
    (output / "contactos.tmp").replace(output / "contactos.csv")
    if sampled:
        total.set(ylabel="Contactos Cα < 8 Å")
        total.legend()
        fraction.set(xlabel="Producción (ps)", ylabel="Fracción de contactos iniciales", ylim=(0, 1.05))
        figure.savefig(output / "contactos.png", dpi=160)


def simulate(pose, output, settings, progress=lambda _message: None, stop=None, platform="CPU", resume=False):
    """Corre o reanuda un protocolo fijo. El manifiesto confirma cada bloque guardado."""
    try:
        import openmm as mm
        from openmm import app, unit
        from pdbfixer import PDBFixer
        from filelock import FileLock, Timeout
    except ImportError as exc:
        raise ValueError("Instala las dependencias con python -m pip install -r requirements-md.txt.") from exc
    output = Path(output).resolve()
    if resume:
        if not (output / "configuracion.json").is_file():
            raise ValueError("Selecciona una carpeta con una simulación guardada.")
    else:
        output.mkdir(parents=True, exist_ok=False)

    def save():
        _write(output / "configuracion.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

    try:
        lock = FileLock(str(output / "simulacion.lock"), timeout=0)
        guard = lock.acquire()
    except Timeout as exc:
        raise ValueError("La simulación ya está abierta en otro proceso.") from exc
    with guard:
        if resume:
            manifest = json.loads((output / "configuracion.json").read_text(encoding="utf-8"))
            if manifest.get("schema") != 2:
                raise ValueError("Esa ejecución se guardó antes de que existieran puntos de control.")
            if manifest["OpenMM"] != mm.version.full_version:
                raise ValueError("Reanuda con la misma versión de OpenMM usada al iniciar.")
            if manifest["state"] == "completed":
                return
            platform = manifest["platform"]
            settings = SimulationSettings(**manifest["settings"])
            if _sha(output / "entrada.pdb") != manifest["pose_sha256"]:
                raise ValueError("El PDB de entrada cambió después de iniciar la simulación.")
            for name, digest in manifest.get("prepared", {}).items():
                if _sha(output / name) != digest:
                    raise ValueError(f"El archivo preparado {name} cambió.")
        else:
            source = Path(pose).resolve()
            shutil.copyfile(source, output / "entrada.pdb")
            manifest = {
                **PROTOCOL, "schema": 2, "state": "preparing", "pose": str(source),
                "pose_sha256": _sha(output / "entrada.pdb"), "settings": asdict(settings),
                "OpenMM": mm.version.full_version, "platform": platform, "replicas_completed": 0,
                "environment": {"python": ".".join(map(str, sys.version_info[:3])),
                                "packages": {name: metadata.version(name) for name in
                                             ("openmm", "pdbfixer", "numpy", "matplotlib", "filelock")}},
                "replica_seeds": [{"dynamics": settings.seed + 2 * i, "velocities": settings.seed + 2 * i + 1}
                                  for i in range(settings.replicas)],
                "progress": [{"equilibration": 0, "production": None, "slot": None}
                             for _ in range(settings.replicas)],
            }
            save()
        topology = None
        try:
            if not manifest.get("prepared"):
                _check_stop(stop)
                progress("Preparando átomos, agua e iones…")
                _prepare(output, settings, manifest, mm, app, unit, PDBFixer)
                save()
            pdb = app.PDBFile(str(output / "sistema.pdb"))
            topology = pdb.topology
            chains = [[atom.index for atom in chain.atoms() if atom.name == "CA"] for chain in topology.chains()]
            chain_a, chain_b = [indices for indices in chains if indices]
            manifest.update(state="running", residuos_CA=[len(chain_a), len(chain_b)],
                            atomos_totales=topology.getNumAtoms())
            manifest.pop("error", None)
            save()
            system = mm.XmlSerializer.deserialize((output / "sistema.xml").read_text(encoding="utf-8"))
            initial = np.load(output / "posiciones_nm.npy", allow_pickle=False) * unit.nanometer
            device = mm.Platform.getPlatformByName(platform)
            for replica, step_state in enumerate(manifest["progress"], 1):
                if step_state["production"] == settings.steps:
                    continue
                _check_stop(stop)
                frames = output / f"replica_{replica}_fotogramas"
                frames.mkdir(exist_ok=True)
                seed = settings.seed + 2 * (replica - 1)
                temperature = PROTOCOL["temperature_K"] * unit.kelvin
                integrator = mm.LangevinMiddleIntegrator(temperature,
                    PROTOCOL["integrator"]["friction_per_ps"] / unit.picosecond,
                    PROTOCOL["timestep_fs"] * unit.femtoseconds)
                integrator.setRandomNumberSeed(seed)
                properties = {"Threads": "2"} if platform == "CPU" else {}
                sim = app.Simulation(topology, system, integrator, device, properties)

                def commit(**updates):
                    # El manifiesto señala el último bloque confirmado. El slot anterior queda disponible
                    # si se interrumpe la escritura del nuevo checkpoint o del manifiesto.
                    slot = 1 if step_state["slot"] == 0 else 0
                    _write(frames / f"checkpoint_{slot}.chk", sim.context.createCheckpoint())
                    step_state.update(slot=slot, **updates)
                    save()

                if step_state["slot"] is None:
                    progress(f"Réplica {replica}/{settings.replicas}: minimización y equilibrado…")
                    sim.context.setPositions(initial)
                    sim.minimizeEnergy(maxIterations=settings.minimization_iterations)
                    sim.context.setVelocitiesToTemperature(temperature, seed + 1)
                    commit()
                else:
                    progress(f"Reanudando réplica {replica} en el paso {step_state['production'] or 0} de producción…")
                    sim.loadCheckpoint(str(frames / f"checkpoint_{step_state['slot']}.chk"))
                while step_state["equilibration"] < settings.equilibration_steps:
                    _check_stop(stop)
                    advanced = min(settings.interval, settings.equilibration_steps - step_state["equilibration"])
                    sim.step(advanced)
                    commit(equilibration=step_state["equilibration"] + advanced)

                def save_sample(step, baseline):
                    state = sim.context.getState(getPositions=True, getEnergy=True)
                    positions = state.getPositions(asNumpy=True).value_in_unit(unit.nanometer)
                    box = state.getPeriodicBoxVectors(asNumpy=True).value_in_unit(unit.nanometer)
                    energy = state.getPotentialEnergy().value_in_unit(unit.kilojoule_per_mole)
                    if not np.isfinite(positions).all() or not np.isfinite(energy):
                        raise ValueError("El sistema produjo coordenadas o energía no finitas.")
                    current = contact_map(positions, box, chain_a, chain_b)
                    baseline = current if baseline is None else baseline
                    count0 = baseline.sum()
                    retained = float((baseline & current).sum() / count0) if count0 else np.nan
                    _frame(frames / f"{step}.npz", positions=positions, box=box, energy=energy,
                           count=current.sum(), fraction=retained, baseline=baseline)
                    commit(production=step)
                    return baseline

                if step_state["production"] is None:
                    _check_stop(stop)
                    baseline = save_sample(0, None)
                else:
                    with np.load(frames / "0.npz", allow_pickle=False) as frame:
                        baseline = frame["baseline"]
                while step_state["production"] < settings.steps:
                    _check_stop(stop)
                    step = min(settings.steps, step_state["production"] + settings.interval)
                    sim.step(step - step_state["production"])
                    save_sample(step, baseline)
                    progress(f"Réplica {replica}/{settings.replicas} · paso {step}/{settings.steps} guardado")
                del sim, integrator
            manifest["state"] = "reporting"
        except (InterruptedError, KeyboardInterrupt):
            manifest["state"] = "stopped"
            raise
        except Exception as exc:
            manifest.update(state="failed", error=str(exc))
            raise
        finally:
            manifest["replicas_completed"] = sum(s["production"] == settings.steps for s in manifest["progress"])
            save()
            if topology is not None:
                _report(output, manifest, topology, settings, app, unit)
            if manifest["state"] == "reporting":
                manifest["state"] = "completed"
                save()


def resume_simulation(output, progress=lambda _message: None, stop=None):
    simulate(None, output, None, progress=progress, stop=stop, resume=True)
