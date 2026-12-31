"""Entrada de consola: GUI o preparación, sin sumisión implícita de docking."""

from __future__ import annotations
import argparse
import json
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
        "--providers",
        help="Fuentes separadas por comas: alphafold,pdb,swissmodel,colabfold,esmfold2",
    )
    parser.add_argument(
        "--colabfold-config", help="Archivo JSON de configuración de ColabFold (opcional)"
    )
    parser.add_argument("--list-cds", help="Accesión genómica NCBI: listar CDS sin generar modelos")
    parser.add_argument(
        "--esm-max-length",
        type=int,
        default=400,
        help="Límite conservador local; no garantiza aceptación del servidor",
    )
    args = parser.parse_args(argv)
    if args.list_cds:
        from docking_matrix.structures.data_fetcher import StructureFetcher
        from docking_matrix.structures.sequences import SequenceResolver

        if not args.output:
            parser.error("--list-cds requiere --output para guardar los metadatos, sin predicción")
        directory = Path(args.output)
        directory.mkdir(parents=True, exist_ok=True)
        resolver = SequenceResolver(StructureFetcher(directory))
        records = resolver.genome(args.list_cds)
        (directory / "cds.json").write_text(
            json.dumps([r.to_dict() for r in records], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (directory / "cds_omitidas.json").write_text(
            json.dumps(resolver.cds_issues, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(
            f"{len(records)} CDS recuperadas. Selecciona proteínas antes de predecir; metadatos en {directory / 'cds.json'}"
        )
        return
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
            provider_order=args.providers.split(",") if args.providers else None,
            colabfold=(
                json.loads(Path(args.colabfold_config).read_text(encoding="utf-8"))
                if args.colabfold_config
                else None
            ),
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
