"""Compara las poses de un par con dos cadenas experimentales mediante DockQ."""

from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from Bio.Align import PairwiseAligner
import gemmi
import pandas as pd

from docking_matrix.project_paths import PROJECT_ROOT
from docking_matrix.results.results_parser import export
from docking_matrix.structures.data_fetcher import sha256


def downloaded_poses(directory):
    files = Path(directory).glob("modelo_*_visor.pdb")
    ranked = [(int(m[1]), path) for path in files
              if (m := re.fullmatch(r"modelo_(\d+)_visor\.pdb", path.name))]
    return sorted(ranked)


def protein_chains(path):
    structure = gemmi.read_structure(str(path))
    if not len(structure):
        raise ValueError(f"El archivo {Path(path).name} no contiene modelos estructurales.")
    structure.remove_alternative_conformations()
    structure.remove_hydrogens()
    chains = {}
    for chain in structure[0]:
        residues = [r for r in chain if r.find_atom("CA", "*") and
                    gemmi.find_tabulated_residue(r.name).is_amino_acid()]
        if residues:
            chains[chain.name] = residues
    return chains


def sequence(residues):
    return "".join(gemmi.find_tabulated_residue(r.name).one_letter_code.upper() for r in residues)


def correspondences(native, predicted, chain_label, offset=None):
    # El alineamiento conserva sustituciones y separa los huecos de las posiciones homólogas.
    a, b = sequence(native), sequence(predicted)
    if offset is None:
        aligner = PairwiseAligner(match_score=5, mismatch_score=-1, open_gap_score=-5,
                                 extend_gap_score=-0.5)
        alternatives = iter(aligner.align(a, b))
        alignment = next(alternatives)
        alternate = next(alternatives, None)
        if alternate is not None and alignment.aligned.tolist() != alternate.aligned.tolist():
            raise ValueError(f"Correspondencia ambigua en {chain_label}. Indica el desfase de numeración verificado.")
        pairs = [(i, j) for (start_a, end_a), (start_b, end_b) in zip(*alignment.aligned)
                 for i, j in zip(range(start_a, end_a), range(start_b, end_b))]
    else:
        reference_keys = [(res.seqid.num + offset, res.seqid.icode) for res in native]
        lookup = {(res.seqid.num, res.seqid.icode): j for j, res in enumerate(predicted)}
        if len(lookup) != len(predicted) or len(set(reference_keys)) != len(native):
            raise ValueError(f"Hay números de residuo duplicados en {chain_label}.")
        pairs = [(i, lookup[key]) for i, key in enumerate(reference_keys) if key in lookup]
    matches = sum(a[i] == b[j] for i, j in pairs)
    coverage = len(pairs) / len(a)
    identity = matches / len(pairs) if pairs else 0.0
    if coverage < 0.7 or identity < 0.8:
        raise ValueError(f"Revisa las cadenas de {chain_label}: cobertura {coverage:.0%}, identidad {identity:.0%}.")
    return pairs, coverage, identity


def comparable_files(native_chains, model_chains, native_ids, model_ids, directory, offsets=(None, None)):
    paths = (directory / "referencia.pdb", directory / "pose.pdb")
    normalized = (gemmi.Model("1"), gemmi.Model("1"))
    details = []
    for name, ref_id, model_id, offset in zip("AB", native_ids, model_ids, offsets):
        native, predicted = native_chains.get(ref_id), model_chains.get(model_id)
        if not native or not predicted:
            raise ValueError(f"No se encuentra la cadena proteica {model_id} → {ref_id}.")
        pairs, coverage, identity = correspondences(native, predicted, f"{model_id} → {ref_id}", offset)
        details.append({"model_chain": model_id, "reference_chain": ref_id,
                        "reference_coverage": coverage, "sequence_identity": identity,
                        "mapped_residues": len(pairs), "model_minus_reference_offset": offset,
                        "residue_pairs_reference_to_model": [
                            [str(native[i].seqid), str(predicted[j].seqid)] for i, j in pairs
                        ]})
        for model, indexed in zip(normalized, (enumerate(native),
                                                ((i, predicted[j]) for i, j in pairs))):
            chain = gemmi.Chain(name)
            for index, residue in indexed:
                copy = residue.clone()
                copy.seqid = gemmi.SeqId(int(index) + 1, " ")
                copy.het_flag = "A"
                if copy.name == "MSE":
                    copy.name = "MET"
                    atom = copy.find_atom("SE", "*")
                    if atom:
                        atom.name, atom.element = "SD", gemmi.Element("S")
                chain.add_residue(copy)
            model.add_chain(chain)
    for model, path in zip(normalized, paths):
        structure = gemmi.Structure()
        structure.add_model(model)
        structure.write_minimal_pdb(str(path))
    return paths, details


def compare_poses(poses, reference, native_ids, model_ids, output, offsets=(None, None)):
    """Guarda métricas por pose en el orden original y registra qué cadenas se compararon."""
    if not poses:
        raise ValueError("Descarga los modelos del par antes de compararlos.")
    for ids in (native_ids, model_ids):
        if len(ids) != 2 or len(set(ids)) != 2 or not all(ids):
            raise ValueError("Indica dos cadenas distintas por estructura, separadas por coma.")
    if len(offsets) != 2 or any(offset is not None and type(offset) is not int for offset in offsets):
        raise ValueError("Indica un desfase entero o automático para cada cadena.")
    script = PROJECT_ROOT / "tools" / "dockq" / "DockQ.py"
    if not script.is_file():
        raise ValueError("Falta DockQ 2.1.3. Ejecuta python setup_dockq.py desde la carpeta de la aplicación.")
    native_chains = protein_chains(reference)
    rows, evidence = [], []
    with TemporaryDirectory(prefix="dockq-") as temporary:
        work = Path(temporary)
        for rank, pose in poses:
            row = {"Pose": rank, "Archivo": pose.name, "DockQ": None, "f_nat": None,
                   "iRMSD_A": None, "LRMSD_A": None, "Error": ""}
            record = {"pose": str(pose.resolve()), "sha256": sha256(pose)}
            try:
                (native_file, pose_file), mapping = comparable_files(
                    native_chains, protein_chains(pose), native_ids, model_ids, work, offsets
                )
                record["mapping"] = mapping
                process = subprocess.run([
                    sys.executable, str(Path(__file__).with_name("dockq_worker.py")),
                    str(script), str(pose_file), str(native_file),
                ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if process.returncode:
                    last_line = (process.stderr or process.stdout).strip().splitlines()
                    raise ValueError(last_line[-1] if last_line else "DockQ no devolvió métricas.")
                scores = json.loads(process.stdout)
                record["dockq_result"] = scores
                row.update(DockQ=scores["DockQ"], f_nat=scores["fnat"],
                           iRMSD_A=scores["iRMSD"], LRMSD_A=scores["LRMSD"])
            except (ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                row["Error"] = str(exc)
            rows.append(row)
            evidence.append(record)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    export(pd.DataFrame(rows), output / "dockq")
    (output / "procedencia.json").write_text(json.dumps({
        "dockq_version": "2.1.3", "created_at": datetime.now(timezone.utc).isoformat(),
        "reference": str(Path(reference).resolve()), "reference_sha256": sha256(reference),
        "reference_chains": native_ids, "model_chains": model_ids,
        "alignment": "sequence or explicit offset correspondence, DockQ normalized residue numbers",
        "model_minus_reference_offsets": offsets,
        "model_number": 1, "poses": evidence,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return rows
