"""Compara contactos de réplicas terminadas sobre tiempos de producción compartidos."""

import hashlib
import json
from pathlib import Path

import pandas as pd

from docking_matrix.results.results_parser import export


def compare_replicas(conditions, output):
    try:
        from matplotlib.figure import Figure
    except ImportError as exc:
        raise ValueError("Instala Matplotlib con python -m pip install -r requirements-md.txt.") from exc
    inputs, frames, protocol, paths = [], [], None, set()
    metrics = ["Contactos_CA", "Fraccion_contactos_iniciales"]
    for label, folder in conditions:
        folder = Path(folder).resolve()
        if folder in paths:
            raise ValueError("Selecciona carpetas de simulación distintas.")
        paths.add(folder)
        manifest = json.loads((folder / "configuracion.json").read_text(encoding="utf-8"))
        keys = ("forcefield", "temperature_K", "timestep_fs", "ionic_strength_M", "contact_cutoff_A",
                "reference_contacts")
        current = {key: manifest[key] for key in keys}
        current["ensemble"] = manifest.get("ensemble", "NVT")
        if protocol is not None and current != protocol:
            raise ValueError("El protocolo físico o la definición de contactos difiere entre condiciones.")
        protocol = current
        table = pd.read_csv(folder / "contactos.csv")
        columns = ["Replica", "Paso", "Tiempo_ps", *metrics]
        if not set(columns).issubset(table) or table.duplicated(["Replica", "Paso"]).any():
            raise ValueError(f"CSV inválido o con pasos repetidos en {label}.")
        end = manifest["settings"]["steps"]
        complete = table.groupby("Replica")["Paso"].transform("max") == end
        table = table.loc[complete, columns].copy()
        if table.empty:
            raise ValueError(f"{label} todavía no tiene réplicas terminadas.")
        table.insert(0, "Condicion", label)
        frames.append(table)
        inputs.append({"condition": label, "folder": str(folder), "settings": manifest["settings"],
                       "platform": manifest["platform"], "OpenMM": manifest["OpenMM"],
                       "pose_sha256": manifest["pose_sha256"], "completed_replicas": sorted(map(int, table["Replica"].unique())),
                       "contacts_sha256": hashlib.sha256((folder / "contactos.csv").read_bytes()).hexdigest()})
    if len(frames) < 2 or len({item["condition"].strip() for item in inputs}) != len(inputs) or any(not item["condition"].strip() for item in inputs):
        raise ValueError("Usa al menos dos condiciones con nombres distintos y no vacíos.")
    raw = pd.concat(frames, ignore_index=True)
    shared = set.intersection(*(set(group["Paso"]) for _, group in raw.groupby(["Condicion", "Replica"])))
    if not shared:
        raise ValueError("Las réplicas no tienen pasos muestreados en común.")
    table = raw[raw["Paso"].isin(shared)]
    stats = table.groupby(["Condicion", "Paso", "Tiempo_ps"], sort=False).agg(
        Replicas=("Replica", "nunique"), Contactos_media=(metrics[0], "mean"), Contactos_DE=(metrics[0], "std"),
        Fraccion_media=(metrics[1], "mean"), Fraccion_DE=(metrics[1], "std"),
        Replicas_con_fraccion=(metrics[1], "count"),
    ).reset_index().sort_values(["Condicion", "Paso"])
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    export(stats, output / "comparacion_replicas")
    raw.to_csv(output / "datos_por_replica.csv", index=False, encoding="utf-8-sig")
    (output / "procedencia.json").write_text(json.dumps({"protocol": protocol, "inputs": inputs,
        "common_steps": sorted(map(int, shared)), "aggregation": "media y desviación estándar muestral"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    figure = Figure(figsize=(8, 5.6), layout="constrained")
    axes = figure.subplots(2, 1, sharex=True)
    for condition, group in stats.groupby("Condicion", sort=False):
        x = group["Tiempo_ps"].to_numpy(dtype=float)
        for axis, prefix in zip(axes, ("Contactos", "Fraccion")):
            mean = group[f"{prefix}_media"].to_numpy(dtype=float)
            spread = group[f"{prefix}_DE"].fillna(0).to_numpy(dtype=float)
            line, = axis.plot(x, mean, marker="o", label=f"{condition} (n={int(group['Replicas'].min())})")
            axis.fill_between(x, mean-spread, mean+spread, color=line.get_color(), alpha=.15)
    axes[0].set(ylabel="Contactos Cα")
    axes[0].legend()
    axes[1].set(xlabel="Tiempo de producción (ps)", ylabel="Fracción de contactos iniciales")
    figure.savefig(output / "comparacion_replicas.png", dpi=170)
    return stats
