"""Mide desplazamiento y contactos a partir de fotogramas confirmados por OpenMM."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from docking_matrix.results.md_engine import contact_map
from docking_matrix.results.results_parser import export
from docking_matrix.structures.data_fetcher import sha256


def _minimum_image(delta, box, inverse):
    fractional = delta @ inverse
    return (fractional - np.rint(fractional)) @ box


def _unwrap(points, box, inverse):
    # Reconstruye la continuidad de los Cα en el orden de la cadena.
    return np.vstack((points[0], points[0] + np.cumsum(
        _minimum_image(np.diff(points, axis=0), box, inverse), axis=0
    )))


def _coordinates(positions, box, receptor, ligand):
    inverse = np.linalg.inv(box)
    receptor_points = _unwrap(positions[receptor], box, inverse)
    ligand_points = _unwrap(positions[ligand], box, inverse)
    separation = ligand_points.mean(axis=0) - receptor_points.mean(axis=0)
    ligand_points += _minimum_image(separation, box, inverse) - separation
    return receptor_points, ligand_points


def aligned_rmsds(receptor, ligand, reference_receptor, reference_ligand):
    center = receptor.mean(axis=0)
    reference_center = reference_receptor.mean(axis=0)
    mobile = receptor - center
    target = reference_receptor - reference_center
    u, _, vt = np.linalg.svd(mobile.T @ target)
    if np.linalg.det(u @ vt) < 0:
        u[:, -1] *= -1
    rotation = u @ vt

    def rmsd(delta):
        return 10 * np.sqrt(np.mean(np.sum(delta**2, axis=1)))

    return (rmsd(mobile @ rotation - target),
            rmsd((ligand - center) @ rotation + reference_center - reference_ligand))


def _chain_atoms(topology):
    chains = {}
    for chain in topology.chains():
        for atom in chain.atoms():
            if atom.name == "CA":
                residue = atom.residue
                if not chain.id.strip():
                    raise ValueError("La estructura debe identificar ambas cadenas.")
                label = f"{residue.name} {residue.id}{residue.insertionCode.strip()}"
                chains.setdefault(chain.id, []).append((atom.index, label))
    return chains


def analyze_trajectory(run, receptor_chain, output):
    """Analiza las réplicas con producción iniciada, incluidas las pausadas."""
    try:
        from openmm.app import PDBFile
        from matplotlib.figure import Figure
    except ImportError as exc:
        raise ValueError("Instala las dependencias opcionales de dinámica molecular.") from exc

    run = Path(run)
    manifest_path = run / "configuracion.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != 2:
        raise ValueError("Esta ejecución carece de los fotogramas guardados necesarios para el análisis.")
    topology_path = run / "sistema.pdb"
    if not topology_path.is_file():
        raise ValueError("La simulación todavía está preparando sus archivos.")
    chains = _chain_atoms(PDBFile(str(topology_path)).topology)
    if len(chains) != 2 or receptor_chain not in chains:
        raise ValueError(f"Selecciona la cadena receptora entre: {', '.join(chains)}.")
    ligand_chain = next(chain for chain in chains if chain != receptor_chain)
    receptor, receptor_labels = zip(*chains[receptor_chain])
    ligand, ligand_labels = zip(*chains[ligand_chain])
    receptor, ligand = np.array(receptor), np.array(ligand)
    if len(receptor) < 3:
        raise ValueError("La alineación requiere al menos tres Cα del receptor.")

    timeline, interactions, residues, replicas = [], [], [], []
    for replica, state in enumerate(manifest["progress"], 1):
        last = state["production"]
        if last is None:
            continue
        interval = manifest["settings"]["interval"]
        steps = list(range(0, last + 1, interval))
        if steps[-1] != last:
            steps.append(last)
        counts = np.zeros((len(receptor), len(ligand)), dtype=int)
        receptor_counts = np.zeros(len(receptor), dtype=int)
        ligand_counts = np.zeros(len(ligand), dtype=int)
        frames = run / f"replica_{replica}_fotogramas"
        for step in steps:
            with np.load(frames / f"{step}.npz", allow_pickle=False) as frame:
                positions, box = frame["positions"], frame["box"]
            rec, lig = _coordinates(positions, box, receptor, ligand)
            if step == 0:
                reference = (rec, lig)
                if np.linalg.matrix_rank(rec - rec.mean(axis=0)) < 2:
                    raise ValueError("Los Cα del receptor no definen una alineación estable.")
            rec_rmsd, lig_rmsd = aligned_rmsds(rec, lig, *reference)
            current = contact_map(positions, box, receptor, ligand)
            if step == 0:
                baseline = current
            counts += current
            receptor_counts += current.any(axis=1)
            ligand_counts += current.any(axis=0)
            timeline.append({"Replica": replica, "Paso": step, "Tiempo_ps": step * manifest["timestep_fs"] / 1000,
                             "RMSD_Receptor_A": rec_rmsd, "RMSD_Ligando_A": lig_rmsd,
                             "Contactos_iniciales_conservados": int((baseline & current).sum())})
        samples = len(steps)
        replicas.append({"replica": replica, "steps": steps, "completed": last == manifest["settings"]["steps"]})
        for i, j in zip(*counts.nonzero()):
            interactions.append({"Replica": replica, "Residuo_Receptor": receptor_labels[i],
                                 "Residuo_Ligando": ligand_labels[j], "Contacto_inicial": bool(baseline[i, j]),
                                 "Fraccion_fotogramas": counts[i, j] / samples, "Fotogramas": samples})
        for chain, labels, residue_counts in (
                (receptor_chain, receptor_labels, receptor_counts), (ligand_chain, ligand_labels, ligand_counts)):
            for label, count in zip(labels, residue_counts):
                residues.append({"Replica": replica, "Cadena": chain, "Residuo": label,
                                 "Fraccion_con_contacto": count / samples, "Fotogramas": samples})
    if not timeline:
        raise ValueError("La simulación todavía no tiene fotogramas de producción.")

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    frame = pd.DataFrame(timeline)
    export(frame, output / "rmsd")
    export(pd.DataFrame(interactions, columns=["Replica", "Residuo_Receptor", "Residuo_Ligando",
           "Contacto_inicial", "Fraccion_fotogramas", "Fotogramas"]), output / "contactos_pares")
    export(pd.DataFrame(residues), output / "contactos_residuos")
    evidence = {"source": str(run.resolve()), "pose_sha256": manifest["pose_sha256"],
                "system_sha256": sha256(topology_path), "receptor_chain": receptor_chain, "ligand_chain": ligand_chain,
                "replicas": replicas, "alignment": "Cα del receptor frente al primer fotograma de cada réplica",
                "periodicity": "cadenas continuas por Cα consecutivos e imagen más próxima de sus centroides",
                "contacts": "distancia Cα entre cadenas menor a 8 Å", "occupancy": "fracción de fotogramas muestreados"}
    (output / "analisis.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    figure = Figure(figsize=(8, 5), layout="constrained")
    rmsd_plot, contacts_plot = figure.subplots(2, 1, sharex=True)
    for key, values in frame.groupby("Replica"):
        rmsd_plot.plot(values.Tiempo_ps, values.RMSD_Ligando_A, marker=".", label=f"Réplica {key}")
        contacts_plot.plot(values.Tiempo_ps, values.Contactos_iniciales_conservados, marker=".")
    rmsd_plot.set(ylabel="RMSD Cα del ligando (Å)")
    rmsd_plot.legend()
    contacts_plot.set(xlabel="Producción (ps)", ylabel="Contactos iniciales conservados")
    figure.savefig(output / "rmsd_y_contactos.png", dpi=160)
    return frame
