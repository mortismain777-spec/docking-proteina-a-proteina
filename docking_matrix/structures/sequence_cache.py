"""Modelos por secuencia y protocolo; conserva múltiples versiones sin sobrescribir."""

from __future__ import annotations
import hashlib
import json
import shutil
import uuid
from pathlib import Path
from docking_matrix.structures.structure_cache import pdb_info


class SequenceModelCache:
    def __init__(self, directory):
        self.directory = Path(directory) / "sequence_models"
        self.directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key(sequence, provider, settings):
        payload = json.dumps(
            {"sequence": sequence, "provider": provider, "settings": settings}, sort_keys=True
        )
        return hashlib.sha256(payload.encode()).hexdigest()[:24]

    def find(self, sequence, provider, settings):
        prefix = self.key(sequence, provider, settings)
        for sidecar in sorted(self.directory.glob(prefix + "_*.json"), reverse=True):
            try:
                data = json.loads(sidecar.read_text(encoding="utf-8"))
                path = sidecar.with_suffix(".pdb")
                if hashlib.sha256(path.read_bytes()).hexdigest() != data["sha256"]:
                    continue
                pdb_info(path, expected_sequence=sequence)
                return path, data
            except (OSError, ValueError, KeyError):
                continue
        return None

    def store(self, sequence, provider, settings, result):
        path = Path(result["path"])
        pdb_info(path, expected_sequence=sequence)
        stem = self.key(sequence, provider, settings) + "_" + uuid.uuid4().hex[:12]
        shutil.copyfile(path, self.directory / (stem + ".pdb"))
        data = {**result, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        (self.directory / (stem + ".json")).write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
