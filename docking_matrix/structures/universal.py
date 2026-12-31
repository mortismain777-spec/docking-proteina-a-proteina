"""Gestor por secuencia: modelos exactos, predicción opcional y procedencia persistente."""

from __future__ import annotations
import hashlib
import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
from docking_matrix.structures.data_fetcher import StructureUnavailable, sha256
from docking_matrix.structures.sequence_cache import SequenceModelCache
from docking_matrix.structures.sequence_models import (
    alphafold_candidates,
    pdb_candidates,
    retrieve_candidate,
    selected_sequence,
    exact_chain_pdb,
)
from docking_matrix.structures.sequences import SequenceResolver
from docking_matrix.structures.structure_cache import pdb_info
from docking_matrix.structures.colabfold_provider import ColabFoldProvider
from docking_matrix.structures import esmfold2


def needs_sequence_pipeline(item):
    """Las entradas históricas mantienen su vía original; las nuevas son explícitas."""
    from docking_matrix.structures.sequences import SequenceResolver

    identifier = item["identificador"]
    return bool(
        item.get("secuencia")
        or "@" in identifier
        or identifier.startswith(("NCBI:", "NCBI_GENOME:", "SEQ:"))
        or SequenceResolver._is_ncbi(identifier)
    )


class UniversalStructureManager:
    def __init__(self, fetcher, colabfold=None):
        self.fetcher = fetcher
        self.resolver = SequenceResolver(fetcher)
        self.colabfold = dict(colabfold or {})
        self.cache = SequenceModelCache(fetcher.cache.directory)

    def candidates(self, record, provider, residue_range=None):
        sequence, _ = selected_sequence(record, residue_range)
        if provider == "alphafold":
            if residue_range:
                candidates = alphafold_candidates(self.fetcher, record.sequence)
                if candidates:
                    return candidates
            return alphafold_candidates(self.fetcher, sequence)
        if provider == "pdb":
            return pdb_candidates(self.fetcher, sequence)
        if provider == "swissmodel" and record.source == "UniProt" and not record.mutations:
            from docking_matrix.structures.structure_providers import (
                swiss_model_id, swiss_repository_models,
            )

            start = residue_range[0] if residue_range else 1
            models = swiss_repository_models(
                self.fetcher, record.accession, start, start + len(sequence) - 1
            )
            return [
                {
                    "id": swiss_model_id(model),
                    "provider": "swissmodel",
                    "origin_provider": "SWISS-MODEL Repository",
                    "identity": "Por verificar",
                    "coverage": "Intervalo anotado",
                    "confidence_type": "GMQE",
                    "confidence": model.get("gmqe"),
                }
                for model in models[:20]
            ]
        return []

    def fetch(self, item, local=None, residue_range=None):
        if residue_range is None and item.get("residuo_inicio") is not None:
            residue_range = (int(item["residuo_inicio"]), int(item["residuo_fin"]))
        try:
            record = self.resolver.resolve(item)
        except requests.RequestException as exc:
            temporary = isinstance(exc, (requests.Timeout, requests.ConnectionError)) or getattr(
                getattr(exc, "response", None), "status_code", None
            ) in (429, 500, 502, 503, 504)
            if temporary:
                raise StructureUnavailable(
                    "RETRY_PENDING: no se pudo recuperar la secuencia; no se interpretó como proteína ausente. "
                    + str(exc)
                ) from exc
            raise
        sequence, start = selected_sequence(record, residue_range)
        f = self.fetcher
        for warning in record.warnings:
            f.callback(
                {"kind": "message", "text": f"{item['identificador']}: ADVERTENCIA: {warning}"}
            )
        prefix = record.sha256[:20]
        (f.directory / (prefix + ".fasta")).write_text(record.fasta(), encoding="ascii")
        (f.directory / (prefix + f"_{start}_{start+len(sequence)-1}.modeled.fasta")).write_text(
            f">modeled_{prefix}\n{sequence}\n", encoding="ascii"
        )
        (f.directory / (prefix + ".sequence.json")).write_text(
            json.dumps(record.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if local:
            source = Path(local).resolve()
            target = f.directory / (prefix + "_local_" + uuid.uuid4().hex[:10] + ".pdb")
            mapping = exact_chain_pdb(source.read_text(), "PDB", sequence, start, target, f.chains)
            result = {
                "path": str(target.resolve()),
                "source": str(source),
                "structure_source": "Local",
                "structure_status": "OK",
                "provider_id": "local",
                "prediction_method": "PDB explícito; secuencia verificada",
                **mapping,
            }
            if item.get("modelo_metadatos"):
                metadata = json.loads(item["modelo_metadatos"])
                if (
                    metadata.get("sha256") != sha256(source)
                    or metadata.get("input_sequence_sha256") != record.sha256
                ):
                    raise ValueError(
                        "El PDB o su secuencia cambiaron desde la recuperación; revisa la procedencia antes de incorporarlo."
                    )
                result = {
                    **metadata,
                    **mapping,
                    "path": str(target.resolve()),
                    "imported_from": str(source),
                }
            return self._finish(result, record, item, residue_range)
        order = (
            (f.provider_order or ["alphafold", "esmfold"]) if f.allow_fallback else ["alphafold"]
        )
        attempts = []
        for provider in order:
            if f.stop is not None and f.stop.is_set():
                raise InterruptedError("Recuperación detenida.")
            settings = {
                "range_start": start,
                "chains": f.chains,
                "selection": item.get("modelo_id", ""),
                "protocol": "exact-sequence-v1",
            }
            if provider == "colabfold":
                settings["colabfold"] = self.colabfold
            if provider == "esmfold2":
                settings["model"] = esmfold2.MODEL
            try:
                available = None
                cache_allowed = f.use_structure_cache
                if provider == "colabfold":
                    from docking_matrix.structures.colab_remote import RemoteColabFoldProvider

                    predictor = (
                        RemoteColabFoldProvider(self.colabfold)
                        if self.colabfold.get("execution_mode") == "google_colab_auto"
                        else ColabFoldProvider(self.colabfold)
                    )
                    if self.colabfold.get("execution_mode") == "google_colab":
                        raise ValueError(
                            "ColabFold manual: usa el diálogo Colab e importa el resultado."
                        )
                    available = (
                        predictor.cache_identity()
                        if self.colabfold.get("execution_mode") == "google_colab_auto"
                        else predictor.check()
                    )
                    settings["installation"] = available
                    # No reutilizar predicciones entre instalaciones no versionadas.
                    cache_allowed = (
                        cache_allowed and available["installation_revision"] != "unverified"
                    )
                cached = self.cache.find(sequence, provider, settings) if cache_allowed else None
                if cached:
                    source, metadata = cached
                    target = f.directory / (
                        prefix + "_" + provider + "_" + sha256(source)[:12] + ".pdb"
                    )
                    shutil.copyfile(source, target)
                    return self._finish(
                        {**metadata, "path": str(target.resolve()), "cache_hit": True},
                        record,
                        item,
                        residue_range,
                    )
                f.callback(
                    {
                        "kind": "message",
                        "text": f"{item['identificador']}: {provider}, secuencia exacta de {len(sequence)} residuos",
                    }
                )
                if provider in ("alphafold", "pdb"):
                    if (
                        provider == "alphafold"
                        and record.source == "UniProt"
                        and not record.mutations
                    ):
                        try:
                            primary = f._fetch_primary(
                                record.accession, residue_range=residue_range
                            )
                            pdb_info(primary["path"], expected_sequence=sequence)
                            archived = f.directory / (
                                "af_" + sha256(Path(primary["path"]))[:24] + ".pdb"
                            )
                            shutil.copyfile(primary["path"], archived)
                            primary["path"] = str(archived.resolve())
                            primary.update(
                                structure_source="AlphaFold",
                                structure_status="OK",
                                provider_id="alphafold",
                                prediction_method="AlphaFold DB; accession UniProt exacta",
                            )
                            result = self._finish(primary, record, item, residue_range)
                            self.cache.store(sequence, provider, settings, result)
                            return result
                        except (ValueError, requests.HTTPError) as exc:
                            if (
                                isinstance(exc, requests.HTTPError)
                                and getattr(exc.response, "status_code", None) != 404
                            ):
                                raise
                    candidates = self.candidates(record, provider, residue_range)
                    candidate_file = f.directory / (prefix + "_" + provider + "_candidates.json")
                    candidate_file.write_text(
                        json.dumps(candidates, indent=2, ensure_ascii=False), encoding="utf-8"
                    )
                    eligible = [c for c in candidates if c["automatic_eligible"]]
                    if item.get("modelo_id"):
                        eligible = [c for c in eligible if c["id"] == item["modelo_id"]]
                    if not eligible:
                        raise ValueError(
                            "Sin modelos exactos elegibles; no se sustituyó por un homólogo ni fragmento."
                        )
                    failures = []
                    for candidate in eligible[:8]:
                        try:
                            result = retrieve_candidate(f, candidate, sequence, start)
                            result["selection_note"] = (
                                "Modelo elegido por orden de resultados exactos; candidatos guardados para comparación."
                            )
                            break
                        except ValueError as exc:
                            failures.append(str(exc))
                    else:
                        raise ValueError(
                            "Ningún candidato cubre la secuencia atómica: " + " | ".join(failures)
                        )
                elif provider == "esmfold2":
                    result = esmfold2.predict(f, sequence, start)
                elif provider == "esmfold":
                    f.sequences["SEQ:" + record.sha256] = record.sequence
                    original_directory = f.directory
                    f.directory = original_directory / ("esm_" + uuid.uuid4().hex[:12])
                    f.directory.mkdir()
                    try:
                        result = f._fold("SEQ:" + record.sha256, residue_range)
                    finally:
                        f.directory = original_directory
                elif provider == "colabfold":
                    result = predictor.predict(f, record, sequence, start, available)
                elif provider == "swissmodel":
                    if record.source != "UniProt" or record.mutations:
                        raise ValueError(
                            "SWISS-MODEL Repository requiere UniProt exacto; no se usa el modelo de la variante original."
                        )
                    from docking_matrix.structures.structure_providers import fetch_swiss_repository

                    if item.get("modelo_id"):
                        result = fetch_swiss_repository(
                            f, record.accession, residue_range, item["modelo_id"]
                        )
                    else:
                        result = fetch_swiss_repository(f, record.accession, residue_range)
                else:
                    raise ValueError("Proveedor desconocido.")
                result.update(
                    provider_attempts=attempts + [{"provider": provider, "status": "OK"}],
                    cache_hit=False,
                )
                result.setdefault("provider_id", provider)
                result = self._finish(result, record, item, residue_range)
                self.cache.store(sequence, provider, settings, result)
                return result
            except (InterruptedError, esmfold2.BiohubRejected):
                raise
            except (
                ValueError,
                KeyError,
                TypeError,
                requests.RequestException,
                OSError,
                RuntimeError,
                subprocess.TimeoutExpired,
            ) as exc:
                temporary = (
                    isinstance(exc, (requests.Timeout, requests.ConnectionError))
                    or isinstance(exc, TimeoutError)
                    or "NEEDS_CONNECTION" in str(exc)
                    or getattr(getattr(exc, "response", None), "status_code", None)
                    in (
                        429,
                        500,
                        502,
                        503,
                        504,
                    )
                )
                attempts.append(
                    {
                        "provider": provider,
                        "status": "RETRY_PENDING" if temporary else "NO_USABLE_MODEL",
                        "detail": str(exc),
                    }
                )
                f.callback({"kind": "message", "text": f"{provider}: {exc}"})
                if temporary and not f.continue_provider_errors:
                    break
        prefix = (
            "RETRY_PENDING: "
            if any(a["status"] == "RETRY_PENDING" for a in attempts)
            else "NEEDS_MANUAL: "
        )
        error = StructureUnavailable(
            prefix
            + "ningún proveedor pudo obtener un modelo exacto. Puedes reintentar, exportar FASTA para ColabFold o importar el PDB. "
            + " | ".join(a["provider"] + ": " + a["detail"] for a in attempts)
        )
        error.provider_attempts = attempts
        raise error

    def _finish(self, result, record, item, residue_range):
        path = Path(result["path"])
        sequence, start = selected_sequence(record, residue_range)
        info = pdb_info(path, result["structure_source"], sequence)
        result.update({k: v for k, v in info.items() if k != "sequence"})
        result.update(
            sha256=sha256(path),
            input_sequence_sha256=record.sha256,
            modeled_sequence_sha256=hashlib.sha256(sequence.encode()).hexdigest(),
            sequence_record=record.to_dict(),
            residue_range=list(residue_range) if residue_range else None,
            retrieved_at=datetime.now(timezone.utc).isoformat(),
            original_identifier=item["identificador"],
            coverage=1.0,
            identity=1.0,
            missing_residues=0,
            resolved_accession=record.accession,
            uniprot=record.accession if record.source == "UniProt" and not record.mutations else "",
        )
        return result
