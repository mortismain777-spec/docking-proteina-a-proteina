"""Reúne condiciones de distintos lotes sin recalcular sus resultados."""

import csv
import json
import math
from pathlib import Path

import pandas as pd

from docking_matrix.results.results_parser import export


FIELDS = (
    "Condición", "Motor", "Score", "DockQ pose 1", "Mejor DockQ", "Mejor pose", "Poses evaluadas",
    "Ligando", "Receptor", "Intervalo ligando", "Intervalo receptor", "Fuente ligando",
    "Fuente receptor", "Método ligando", "Método receptor", "Referencia DockQ", "Cadenas referencia",
    "SHA256 referencia", "Lote", "Par", "Informe DockQ",
)


def condition_record(label, row, batch, report=None):
    """Copia la procedencia del par y, si se elige, resume su informe DockQ."""
    label = label.strip()
    if not label:
        raise ValueError("Escribe un nombre para la condición.")
    record = dict.fromkeys(FIELDS, "")
    for field, source in {
        "Motor": "Motor", "Score": "Docking_Score", "Ligando": "Ligando", "Receptor": "Receptor",
        "Intervalo ligando": "Intervalo_Ligando", "Intervalo receptor": "Intervalo_Receptor",
        "Fuente ligando": "Fuente_Ligando", "Fuente receptor": "Fuente_Receptor",
        "Método ligando": "Metodo_Ligando", "Método receptor": "Metodo_Receptor", "Par": "Jobname",
    }.items():
        value = row.get(source)
        record[field] = value if value is not None and not pd.isna(value) else ""
    record.update({"Condición": label, "Lote": str(Path(batch).resolve())})
    if report:
        report = Path(report)
        metadata = json.loads(report.with_name("procedencia.json").read_text(encoding="utf-8"))
        directory = Path(row["Carpeta_Modelos"]).resolve()
        if not metadata["poses"] or any(Path(p["pose"]).resolve().parent != directory for p in metadata["poses"]):
            raise ValueError("El informe DockQ corresponde a otra carpeta de poses.")
        with report.open(encoding="utf-8-sig", newline="") as stream:
            scores = [(int(entry["Pose"]), float(entry["DockQ"])) for entry in csv.DictReader(stream)
                      if entry["DockQ"] and math.isfinite(float(entry["DockQ"]))]
        if not scores:
            raise ValueError("El informe no contiene poses con DockQ válido.")
        rank, best = max(scores, key=lambda score: score[1])
        record.update({
            "DockQ pose 1": dict(scores).get(1, ""), "Mejor DockQ": best, "Mejor pose": rank,
            "Poses evaluadas": len(scores), "Referencia DockQ": Path(metadata["reference"]).name,
            "Cadenas referencia": ",".join(metadata["reference_chains"]),
            "SHA256 referencia": metadata["reference_sha256"], "Informe DockQ": str(report.resolve()),
        })
    return record


def export_conditions(records, base):
    if not records:
        raise ValueError("Añade al menos una condición para exportar.")
    return export(pd.DataFrame(records, columns=FIELDS), Path(base))
