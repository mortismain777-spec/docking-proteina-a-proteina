"""Exportación de poses y simulación opcional de complejos proteína–proteína."""

import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import random

import gemmi
import numpy as np

from docking_matrix.results.pose_comparison import protein_chains
from docking_matrix.structures.data_fetcher import sha256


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


def export_pose(source, output, provenance):
    """Exporta una copia proteica con ambas cadenas y registra el modelo escogido."""
    source, output = Path(source).resolve(), Path(output).resolve()
    chains = protein_chains(source)
    if len(chains) != 2:
        raise ValueError("Para esta simulación la pose debe contener dos cadenas proteicas.")
    model = gemmi.Model("1")
    for name, residues in chains.items():
        chain = gemmi.Chain(name)
        for residue in residues:
            chain.add_residue(residue.clone())
        model.add_chain(chain)
    structure = gemmi.Structure()
    structure.add_model(model)
    output.mkdir(parents=True, exist_ok=False)
    pose = output / "complejo.pdb"
    structure.write_minimal_pdb(str(pose))
    (output / "procedencia.json").write_text(json.dumps({
        **provenance, "pose_origen": str(source), "sha256_origen": sha256(source),
        "sha256_exportado": sha256(pose), "cadenas": {k: len(v) for k, v in chains.items()},
        "preparacion": "Primer modelo, dos cadenas proteicas, sin aguas ni hidrógenos; conserva coordenadas pesadas.",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return pose


def contact_map(positions, box, chain_a, chain_b):
    """Matriz de contactos Cα entre cadenas a menos de 8 Å, con periodicidad."""
    delta = positions[chain_a, None, :] - positions[None, chain_b, :]
    fractional = delta @ np.linalg.inv(box)
    delta = (fractional - np.rint(fractional)) @ box
    return np.einsum("...i,...i->...", delta, delta) < 0.8**2


def _state_contacts(simulation, unit, chain_a, chain_b):
    state = simulation.context.getState(getPositions=True, getEnergy=True)
    positions = state.getPositions(asNumpy=True).value_in_unit(unit.nanometer)
    box = state.getPeriodicBoxVectors(asNumpy=True).value_in_unit(unit.nanometer)
    energy = state.getPotentialEnergy().value_in_unit(unit.kilojoule_per_mole)
    if not np.isfinite(positions).all() or not np.isfinite(energy):
        raise ValueError("La trayectoria contiene coordenadas o energía no finitas.")
    return contact_map(positions, box, chain_a, chain_b), float(energy), state


def simulate(pose, output, settings, progress=lambda _message: None, stop=None):
    """Corre réplicas NVT y mide contactos intercadena respecto del inicio de cada una."""
    try:
        import openmm as mm
        from openmm import app, unit
        from pdbfixer import PDBFixer
        from matplotlib.figure import Figure
    except ImportError as exc:
        raise ValueError("Instala las dependencias opcionales con python -m pip install -r requirements-md.txt.") from exc

    pose, output = Path(pose), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "state": "preparing", "pose": str(pose.resolve()), "pose_sha256": sha256(pose),
        "settings": asdict(settings), "OpenMM": mm.version.full_version, "platform": "CPU",
        "forcefield": ["amber14-all.xml", "amber14/tip3p.xml"], "temperature_K": 300,
        "timestep_fs": 2, "ionic_strength_M": 0.15, "contact_cutoff_A": 8,
        "solvent_preparation_seed": settings.seed, "reference_contacts": "inicio de producción de cada réplica",
        "replicas_completed": 0,
    }

    def save_manifest():
        temp = output / "configuracion.tmp"
        temp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(output / "configuracion.json")

    save_manifest()
    try:
        progress("Preparando átomos, hidrógenos, agua e iones…")
        if stop is not None and stop.is_set():
            raise InterruptedError("La simulación se detuvo antes de preparar el sistema.")
        fixer = PDBFixer(filename=str(pose), platform=mm.Platform.getPlatformByName("CPU"))
        fixer.findMissingResidues()
        fixer.missingResidues = {}  # No inventar tramos que faltaban en la estructura de entrada.
        fixer.findNonstandardResidues()
        fixer.replaceNonstandardResidues()
        fixer.removeHeterogens(False)
        fixer.findMissingAtoms()
        fixer.addMissingAtoms(seed=settings.seed)
        forcefield = app.ForceField(*manifest["forcefield"])
        random_state = random.getstate()
        try:
            random.seed(settings.seed)
            fixer.addMissingHydrogens(7.0)
            modeller = app.Modeller(fixer.topology, fixer.positions)
            modeller.addSolvent(forcefield, model="tip3p", padding=1.2 * unit.nanometer,
                                ionicStrength=0.15 * unit.molar, boxShape="cube")
        finally:
            random.setstate(random_state)
        protein_chains_ca = [[atom.index for atom in chain.atoms() if atom.name == "CA"]
                             for chain in modeller.topology.chains()]
        chain_a, chain_b = [indices for indices in protein_chains_ca if indices]
        manifest["residuos_CA"] = [len(chain_a), len(chain_b)]
        manifest["atomos_totales"] = modeller.topology.getNumAtoms()
        with (output / "sistema.pdb").open("w", encoding="ascii") as stream:
            app.PDBFile.writeFile(modeller.topology, modeller.positions, stream, keepIds=True)
        system = forcefield.createSystem(modeller.topology, nonbondedMethod=app.PME,
                                         nonbondedCutoff=1.0 * unit.nanometer, constraints=app.HBonds)
        (output / "sistema.xml").write_text(mm.XmlSerializer.serialize(system), encoding="utf-8")
        manifest["state"] = "running"
        save_manifest()
        figure = Figure(figsize=(8, 4.5), layout="constrained")
        total_ax, fraction_ax = figure.subplots(2, 1, sharex=True)
        columns = ("Replica", "Paso", "Tiempo_ps", "Contactos_CA", "Fraccion_contactos_iniciales", "Energia_kJ_mol")
        with (output / "contactos.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for replica in range(1, settings.replicas + 1):
                if stop is not None and stop.is_set():
                    raise InterruptedError("Simulación detenida.")
                progress(f"Réplica {replica}/{settings.replicas}: minimización y equilibrado…")
                integrator = mm.LangevinMiddleIntegrator(300 * unit.kelvin, 1 / unit.picosecond,
                                                         2 * unit.femtoseconds)
                replica_seed = settings.seed + 2 * (replica - 1)
                integrator.setRandomNumberSeed(replica_seed)
                simulation = app.Simulation(modeller.topology, system, integrator,
                                            mm.Platform.getPlatformByName("CPU"), {"Threads": "2"})
                simulation.context.setPositions(modeller.positions)
                simulation.minimizeEnergy(maxIterations=settings.minimization_iterations)
                simulation.context.setVelocitiesToTemperature(300 * unit.kelvin, replica_seed + 1)
                for start in range(0, settings.equilibration_steps, settings.interval):
                    if stop is not None and stop.is_set():
                        raise InterruptedError("Simulación detenida durante equilibrado.")
                    simulation.step(min(settings.interval, settings.equilibration_steps - start))
                baseline, energy, state = _state_contacts(simulation, unit, chain_a, chain_b)
                trajectory = output / f"replica_{replica}.dcd"
                samples = []
                with trajectory.open("wb") as dcd_stream:
                    dcd = app.DCDFile(dcd_stream, modeller.topology, 2 * unit.femtoseconds,
                                      firstStep=0, interval=settings.interval)
                    for step in range(0, settings.steps + 1, settings.interval):
                        if stop is not None and stop.is_set():
                            raise InterruptedError("Simulación detenida durante producción.")
                        if step:
                            simulation.step(settings.interval)
                        contacts, energy, state = _state_contacts(simulation, unit, chain_a, chain_b)
                        dcd.writeModel(state.getPositions(), periodicBoxVectors=state.getPeriodicBoxVectors())
                        nref = int(baseline.sum())
                        fraction = float((baseline & contacts).sum() / nref) if nref else None
                        sample = dict(zip(columns, (replica, step, step * 0.002, int(contacts.sum()), fraction, energy)))
                        writer.writerow(sample)
                        stream.flush()
                        samples.append(sample)
                remainder = settings.steps % settings.interval
                if remainder:
                    simulation.step(remainder)
                    contacts, energy, _ = _state_contacts(simulation, unit, chain_a, chain_b)
                    nref = int(baseline.sum())
                    sample = dict(zip(columns, (replica, settings.steps, settings.steps * 0.002,
                                                int(contacts.sum()), float((baseline & contacts).sum() / nref) if nref else None, energy)))
                    writer.writerow(sample)
                    stream.flush()
                    samples.append(sample)  # El DCD se mantiene espaciado uniformemente.
                label = f"Réplica {replica}"
                total_ax.plot([r["Tiempo_ps"] for r in samples], [r["Contactos_CA"] for r in samples], label=label)
                fraction_ax.plot([r["Tiempo_ps"] for r in samples],
                                 [r["Fraccion_contactos_iniciales"] for r in samples], label=label)
                manifest["replicas_completed"] = replica
                save_manifest()
                del simulation, integrator
        total_ax.set(ylabel="Contactos Cα < 8 Å")
        total_ax.legend()
        fraction_ax.set(xlabel="Producción (ps)", ylabel="Fracción de contactos iniciales", ylim=(0, 1.05))
        figure.savefig(output / "contactos.png", dpi=160)
        manifest["state"] = "completed"
    except InterruptedError:
        manifest["state"] = "stopped"
        raise
    except Exception as exc:
        manifest.update(state="failed", error=str(exc))
        raise
    finally:
        save_manifest()
