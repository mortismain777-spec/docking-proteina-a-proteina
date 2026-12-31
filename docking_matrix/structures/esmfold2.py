"""Predicción de monómeros mediante la API oficial de Biohub."""
from __future__ import annotations

import hashlib
import os
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from docking_matrix.structures import biohub_credentials
from docking_matrix.structures.sequence_models import exact_chain_pdb
from docking_matrix.structures.structure_cache import pdb_info

URL = "https://biohub.ai/api/v1/fold"
MODEL = "esmfold2.1-fast"
_session_key = None
_quota_pause_until = 0.0
_credits_blocked = False


class BiohubRejected(ValueError):
    """El proveedor rechazó la solicitud. El lote conserva el motivo."""


def api_key():
    """Resuelve la clave de sesión, del entorno o del almacén de Windows."""
    if _session_key is not None:
        return _session_key
    return os.environ.get("BIOHUB_API_KEY", "").strip() or biohub_credentials.read_key()


def set_session_key(value, remember=False):
    global _session_key, _quota_pause_until, _credits_blocked
    value = value.strip()
    if value and (not value.isascii() or not value.isprintable() or any(char.isspace() for char in value)):
        raise ValueError("Pega la clave de Biohub sin espacios.")
    if remember:
        if not value:
            raise ValueError("Introduce una clave para recordarla.")
        biohub_credentials.save_key(value)
    _session_key = value
    _quota_pause_until = 0.0
    _credits_blocked = False


def retry_delay(header):
    """Respeta tanto segundos como una fecha HTTP; usa un minuto como mínimo."""
    try:
        if header.isdecimal():
            return max(60, int(header))
        until = parsedate_to_datetime(header)
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        return max(60, (until - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 60


def predict(fetcher, sequence, start):
    """Solicita un PDB, verifica identidad y conserva numeración y confianza."""
    global _quota_pause_until, _credits_blocked
    if fetcher.stop is not None and fetcher.stop.is_set():
        raise InterruptedError("Predicción detenida.")
    if not re.fullmatch("[ACDEFGHIKLMNPQRSTVWY]+", sequence):
        raise ValueError("ESMFold2 requiere una secuencia de aminoácidos estándar.")
    if len(sequence) > fetcher.esm_max_length:
        raise ValueError(f"El intervalo supera el límite de {fetcher.esm_max_length} residuos.")
    key = api_key()
    if not key:
        raise ValueError("NEEDS_CONNECTION: introduce tu clave de Biohub en Configuración.")
    if _credits_blocked:
        raise BiohubRejected("Biohub pausado por créditos. Revisa tu cuenta antes de volver a introducir la clave.")
    if time.monotonic() < _quota_pause_until:
        raise TimeoutError("Biohub sigue en pausa por el límite de solicitudes.")

    fetcher.callback({
        "kind": "message",
        "text": f"ESMFold2: prediciendo {len(sequence)} residuos con {MODEL} en Biohub…",
    })
    try:
        response = fetcher.remote_client.post(
            URL,
            headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
            json={"sequence": sequence, "model": MODEL, "include_pdb": True},
            allow_redirects=False,
            timeout=(10, 300),
        )
    except requests.Timeout:
        raise TimeoutError("Biohub no respondió a tiempo. Revisa el consumo antes de reintentar.") from None
    except requests.ConnectionError:
        raise requests.ConnectionError("No se pudo conectar con Biohub.") from None
    except requests.RequestException:
        raise ValueError("La solicitud oficial a Biohub no pudo completarse.") from None
    status = response.status_code
    if status == 401:
        raise ValueError("NEEDS_CONNECTION: Biohub rechazó la clave. Revisa su vigencia.")
    if status == 402:
        _credits_blocked = True
        raise BiohubRejected("Biohub solicita créditos o pago. Revisa la cuota en tu cuenta.")
    if status in (400, 403, 422):
        raise BiohubRejected(f"Biohub no aceptó esta solicitud (HTTP {status}).")
    if status == 429:
        _quota_pause_until = time.monotonic() + retry_delay(response.headers.get("Retry-After", ""))
        raise requests.HTTPError("Biohub alcanzó el límite de solicitudes.", response=response)
    if 500 <= status < 600:
        raise requests.HTTPError(f"Biohub devolvió HTTP {status}.", response=response)
    if status != 200:
        raise ValueError(f"Biohub devolvió una respuesta inesperada (HTTP {status}).")
    try:
        data = response.json()
    except ValueError:
        raise ValueError("Respuesta JSON de Biohub inválida.") from None
    if not isinstance(data, dict):
        raise ValueError("Respuesta JSON de Biohub inválida.")
    if data.get("potential_sequence_of_concern"):
        raise BiohubRejected("Biohub no autorizó el uso de esta predicción.")
    pdb = data.get("pdb")
    if data.get("model") != MODEL or not isinstance(pdb, str) or not pdb.strip():
        raise ValueError("Biohub no confirmó el modelo solicitado con un PDB.")
    if fetcher.stop is not None and fetcher.stop.is_set():
        raise InterruptedError("Predicción detenida.")

    digest = hashlib.sha256(pdb.encode("utf-8")).hexdigest()
    target = fetcher.directory / f"bf_{digest[:20]}_{start}.pdb"
    temporary = target.with_suffix(".part")
    try:
        mapping = exact_chain_pdb(pdb, "PDB", sequence, start, temporary, fetcher.chains)
        if mapping["original_observed_length"] != len(sequence):
            raise ValueError("El PDB de Biohub contiene residuos ajenos al intervalo enviado.")
        pdb_info(temporary, "ESMFold2", sequence)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    created = data.get("created")
    if isinstance(created, str):
        try:
            created = datetime.fromisoformat(created.replace("Z", "+00:00")).isoformat()
        except ValueError:
            created = ""
    else:
        created = ""
    return {
        "path": str(target.resolve()),
        "source": URL,
        "structure_source": "ESMFold2",
        "provider_id": "esmfold2",
        "structure_status": "FALLBACK_OK",
        "prediction_method": f"Biohub API · {MODEL} · secuencia individual",
        "model_identifier": MODEL,
        "remote_pdb_sha256": digest,
        "model_created_at": created or "",
        **mapping,
    }
