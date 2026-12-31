"""Búsqueda documentada por secuencia y normalización conservadora de modelos."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import urlsplit

from docking_matrix.structures.structure_cache import pdb_info

AF_SEQUENCE_API = "https://alphafold.ebi.ac.uk/api/sequence/summary"
RCSB_SEARCH_API = "https://search.rcsb.org/rcsbsearch/v2/query"


def selected_sequence(record, residue_range):
    start, end = residue_range or (1, len(record.sequence))
    if not 1 <= start <= end <= len(record.sequence):
        raise ValueError("El rango queda fuera de la secuencia de referencia.")
    return record.sequence[start - 1 : end], start


def safe_model_url(url):
    """Sólo HTTPS público de proveedores conocidos; no URLs arbitrarias de metadatos."""
    parsed = urlsplit(url)
    allowed = ("alphafold.ebi.ac.uk", "ebi.ac.uk", "rcsb.org", "swissmodel.expasy.org")
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
        or not any(
            parsed.hostname == h or (parsed.hostname or "").endswith("." + h) for h in allowed
        )
    ):
        raise ValueError("URL de modelo fuera de los proveedores HTTPS permitidos.")
    return url


def alphafold_candidates(fetcher, sequence):
    """Endpoint oficial de coincidencia exacta; no se presenta como BLAST de homólogos."""
    response = fetcher._request(
        "get",
        AF_SEQUENCE_API,
        params={"id": sequence, "type": "sequence", "rows": 100},
        timeout=(10, 90),
    )
    data = response.json()
    if data.get("entry", {}).get("sequence") != sequence:
        raise ValueError("La API no confirmó la secuencia consultada.")
    result = []
    for wrapper in data.get("structures", []):
        item = wrapper["summary"]
        url = item.get("model_url")
        if not url:
            continue
        result.append(
            {
                "id": item["model_identifier"],
                "provider": "alphafold",
                "origin_provider": item.get("provider", "AlphaFold DB"),
                "url": safe_model_url(url),
                "format": item.get("model_format", "MMCIF"),
                "identity": item.get("sequence_identity"),
                "coverage": item.get("coverage"),
                "confidence_type": item.get("confidence_type"),
                "confidence": item.get("confidence_avg_local_score"),
                "category": item.get("model_category"),
                "created": item.get("created"),
                "entities": item.get("entities", []),
                "sequence_length": len(sequence),
                "automatic_eligible": item.get("sequence_identity") == 1
                and item.get("coverage") == 1,
            }
        )
    return sorted(
        result, key=lambda r: (not r["automatic_eligible"], -(r.get("confidence") or 0), r["id"])
    )


def pdb_candidates(fetcher, sequence):
    """Busca entidades experimentales; la secuencia atómica se verifica al descargarlas."""
    if len(sequence) < 25:
        return []  # Límite del servicio de búsqueda por secuencia de RCSB.
    query = {
        "query": {
            "type": "terminal",
            "service": "sequence",
            "parameters": {
                "evalue_cutoff": 0.1,
                "identity_cutoff": 1.0,
                "sequence_type": "protein",
                "value": sequence,
            },
        },
        "return_type": "polymer_entity",
        "request_options": {
            "paginate": {"start": 0, "rows": 10},
            "results_content_type": ["experimental"],
        },
    }
    response = fetcher._request("post", RCSB_SEARCH_API, json=query, timeout=(10, 90))
    if response.status_code == 204:
        return []
    result = []
    for hit in response.json().get("result_set", []):
        identifier = hit["identifier"]
        pdb_id = identifier.split("_")[0]
        if len(pdb_id) != 4 or not pdb_id.isalnum():
            continue
        result.append(
            {
                "id": identifier,
                "provider": "pdb",
                "origin_provider": "RCSB PDB",
                "url": f"https://files.rcsb.org/download/{pdb_id}.cif",
                "format": "MMCIF",
                "identity": None,
                "coverage": None,
                "confidence": None,
                "confidence_type": None,
                "automatic_eligible": True,
                "sequence_length": len(sequence),
                "note": "Coincidencia de búsqueda; pendiente de verificar cadena, cobertura y secuencia atómica.",
            }
        )
    return result


def exact_chain_pdb(text, model_format, sequence, start, target, chains=""):
    """Extrae una cadena exacta y renumera al intervalo original sin mover coordenadas."""
    import gemmi

    if model_format.upper() in ("MMCIF", "CIF"):
        structure = gemmi.make_structure_from_block(gemmi.cif.read_string(text).sole_block())
    else:
        structure = gemmi.read_pdb_string(text)
    if len(structure) != 1:
        raise ValueError("Se requiere un único modelo; selecciona un PDB explícito para conjuntos.")
    allowed = {c.strip() for c in chains.split(",") if c.strip()}
    matches = []
    from docking_matrix.structures.structure_cache import AA

    for chain in structure[0]:
        if allowed and chain.name not in allowed:
            continue
        residues = [r for r in chain if r.het_flag == "A" and r.find_atom("CA", "*")]
        observed = "".join(AA.get(r.name, "X") for r in residues)
        offset = observed.find(sequence)
        if offset >= 0 and observed.find(sequence, offset + 1) < 0:
            matches.append((chain.name, residues[offset : offset + len(sequence)], len(observed)))
    if not matches:
        raise ValueError(
            "Modelo parcial, mutado o con residuos ausentes: ninguna cadena cubre exactamente la secuencia solicitada."
        )
    # Copias idénticas son admisibles; la cadena elegida queda registrada explícitamente.
    name, residues, observed_length = matches[0]
    output = gemmi.Structure()
    model, chain = gemmi.Model("1"), gemmi.Chain(name if len(name) == 1 else "A")
    for index, residue in enumerate(residues, start):
        if index > 9999:
            raise ValueError("Intervalo no representable en PDB; usa un dominio menor.")
        copied = residue.clone()
        copied.seqid = gemmi.SeqId(index, " ")
        chain.add_residue(copied)
    model.add_chain(chain)
    output.add_model(model)
    output.assign_serial_numbers()
    Path(target).write_text(output.make_pdb_string(), encoding="utf-8")
    pdb_info(target, expected_sequence=sequence)
    return {
        "original_chain": name,
        "original_observed_length": observed_length,
        "identity": 1.0,
        "coverage": 1.0,
        "missing_residues": 0,
        "residue_count": len(sequence),
        "numbering_map": {
            "original_start": start,
            "length": len(sequence),
            "pdb_uses_original_numbering": True,
        },
        "note": "Cadena aislada con secuencia exacta; revisar glicanos, cofactores y ensamblaje biológico.",
    }


def retrieve_candidate(fetcher, candidate, sequence, start):
    response = fetcher._request("get", safe_model_url(candidate["url"]), timeout=(10, 90))
    filename = (
        hashlib.sha256(
            (
                candidate["url"]
                + sequence
                + str(start)
                + fetcher.chains
                + hashlib.sha256(response.content).hexdigest()
            ).encode()
        ).hexdigest()[:24]
        + ".pdb"
    )
    target = fetcher.directory / filename
    mapping = exact_chain_pdb(
        response.text, candidate["format"], sequence, start, target, fetcher.chains
    )
    method = "PDB (RCSB)" if candidate["provider"] == "pdb" else "AlphaFold"
    # Confianza de colaboradores sólo si la API declara pLDDT.
    if method == "AlphaFold" and candidate.get("confidence_type") != "pLDDT":
        method = "AlphaFold DB (confianza no pLDDT)"
    return {
        "path": str(target.resolve()),
        "source": candidate["url"],
        "structure_source": method,
        "provider_id": candidate["provider"],
        "prediction_method": candidate.get("origin_provider", method)
        + "; modelo existente por secuencia",
        "structure_status": "FALLBACK_OK",
        "model_identifier": candidate["id"],
        "model_metadata": candidate,
        "remote_pdb_sha256": hashlib.sha256(response.content).hexdigest(),
        **mapping,
    }
