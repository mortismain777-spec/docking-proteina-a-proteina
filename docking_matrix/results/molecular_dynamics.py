"""Exporta poses para el motor opcional de dinamica molecular."""

import json
from pathlib import Path

import gemmi

from docking_matrix.results.md_engine import SimulationSettings, contact_map, resume_simulation, simulate
from docking_matrix.results.pose_comparison import protein_chains
from docking_matrix.structures.data_fetcher import sha256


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
