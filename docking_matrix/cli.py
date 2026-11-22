"""Entrada de consola: GUI o preparación, sin sumisión implícita de docking."""

from __future__ import annotations
import argparse
from pathlib import Path
from docking_matrix.pipeline import Pipeline, read_inputs
from docking_matrix.ui.application import App


def main(argv=None):
    """Procesa argumentos; inicia la GUI o prepara un lote y sus reportes."""
    parser = argparse.ArgumentParser(description="Docking Matrix: estructuras, docking y modelos")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--allow-fallback", dest="allow_fallback", action="store_true")
    flags.add_argument("--no-fallback", dest="allow_fallback", action="store_false")
    parser.set_defaults(allow_fallback=True)
    parser.add_argument(
        "--prepare-csv", help="Preparar estructuras sin abrir la GUI ni enviar docking"
    )
    parser.add_argument("--output", help="Carpeta nueva para el lote CLI")
    parser.add_argument("--taxon", type=int, default=9606)
    parser.add_argument(
        "--esm-max-length",
        type=int,
        default=400,
        help="Límite conservador local; no garantiza aceptación del servidor",
    )
    args = parser.parse_args(argv)
    if args.prepare_csv:
        if not args.output:
            parser.error("--prepare-csv requiere --output")
        source = Path(args.prepare_csv).resolve()
        items = read_inputs(source.read_text(encoding="utf-8-sig"))
        for item in items:
            if item.get("pdb_local"):
                path = Path(item["pdb_local"]).expanduser()
                item["pdb_local"] = str(path if path.is_absolute() else source.parent / path)
        batch = Pipeline.create(
            Path(args.output),
            items,
            args.taxon,
            {},
            False,
            "",
            albumin=False,
            allow_fallback=args.allow_fallback,
            esm_max_length=args.esm_max_length,
        )
        try:
            batch.prepare(
                lambda event: (
                    print(event.get("text", ""), flush=True)
                    if event.get("kind") == "message"
                    else None
                )
            )
        except KeyboardInterrupt:
            batch.save()
            print("Interrumpido: abre el lote para reanudarlo.")
    else:
        App(allow_fallback=args.allow_fallback).mainloop()
