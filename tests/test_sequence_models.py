"""Servicios simulados y validación atómica: ninguna consulta de red."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from docking_matrix.structures.data_fetcher import StructureFetcher, StructureUnavailable
from docking_matrix.structures.sequence_models import (
    exact_chain_pdb,
    alphafold_candidates,
    safe_model_url,
)
from docking_matrix.structures.sequence_cache import SequenceModelCache
from docking_matrix.structures.universal import UniversalStructureManager
from tests.fixtures import model, response


class SequenceModelsTests(unittest.TestCase):
    def test_exact_chain_and_numbering(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "exact.pdb"
            info = exact_chain_pdb(model(), "PDB", "AG", 12, target)
            self.assertEqual(info["coverage"], 1)
            self.assertIn("  12", target.read_text())
            with self.assertRaises(ValueError):
                exact_chain_pdb(model(), "PDB", "AA", 1, target)

    def test_nonstandard_and_external_urls(self):
        for url in (
            "http://alphafold.ebi.ac.uk/x",
            "https://evil.example/x",
            "https://alphafold.ebi.ac.uk.evil.example/x",
            "https://user@alphafold.ebi.ac.uk/x",
        ):
            with self.assertRaises(ValueError):
                safe_model_url(url)

    def test_af_collaborator_and_partial_not_eligible(self):
        fetcher = Mock()
        fetcher._request.return_value.json.return_value = {
            "entry": {"sequence": "AG"},
            "structures": [
                {
                    "summary": {
                        "model_identifier": "AF-NO-UNIPROT",
                        "model_url": "https://alphafold.ebi.ac.uk/files/model.cif",
                        "provider": "Collaborator",
                        "sequence_identity": 1.0,
                        "coverage": 0.5,
                    }
                }
            ],
        }
        hits = alphafold_candidates(fetcher, "AG")
        self.assertEqual(hits[0]["origin_provider"], "Collaborator")
        self.assertFalse(hits[0]["automatic_eligible"])

    def test_cache_protocol_and_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "m.pdb"
            path.write_text(model())
            cache = SequenceModelCache(folder)
            cache.store(
                "AG", "alphafold", {"seed": 1}, {"path": str(path), "structure_source": "AlphaFold"}
            )
            self.assertIsNone(cache.find("AG", "alphafold", {"seed": 2}))
            hit = cache.find("AG", "alphafold", {"seed": 1})
            self.assertIsNotNone(hit)
            hit[0].write_text("invalid")
            self.assertIsNone(cache.find("AG", "alphafold", {"seed": 1}))

    def test_fasta_to_local_structure_and_mutant_rejection(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "manual.pdb"
            path.write_text(model())
            f = StructureFetcher(Path(folder) / "structures", provider_order=["alphafold"])
            manager = UniversalStructureManager(f)
            result = manager.fetch({"identificador": "SEQ:test", "secuencia": "AG"}, str(path))
            self.assertEqual(result["sequence_record"]["sequence"], "AG")
            self.assertIsNone(result["mean_plddt"])
            with self.assertRaises(ValueError):
                manager.fetch({"identificador": "SEQ:test@A1V", "secuencia": "AG"}, str(path))

    def test_reuse_exact_retrieval_without_network_on_cache_hit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "af.pdb"
            path.write_text(model())
            f = StructureFetcher(Path(folder) / "structures", provider_order=["alphafold"])
            manager = UniversalStructureManager(f)
            candidate = {"id": "AF-COLLAB", "automatic_eligible": True}
            result = {
                "path": str(path),
                "structure_source": "AlphaFold",
                "provider_id": "alphafold",
                "source": "test",
            }
            with (
                patch.object(manager, "candidates", return_value=[candidate]) as candidates,
                patch(
                    "docking_matrix.structures.universal.retrieve_candidate", return_value=result
                ),
            ):
                first = manager.fetch({"identificador": "SEQ:test", "secuencia": "AG"})
                second = manager.fetch({"identificador": "SEQ:alias", "secuencia": "AG"})
                self.assertEqual(candidates.call_count, 1)
                self.assertTrue(second["cache_hit"])
                self.assertEqual(first["input_sequence_sha256"], second["input_sequence_sha256"])

    def test_esmfold_accepts_sequence_without_accession(self):
        with tempfile.TemporaryDirectory() as folder:
            f = StructureFetcher(Path(folder) / "s", provider_order=["esmfold"])
            with patch.object(f, "_request", return_value=response(text=model())) as request:
                result = UniversalStructureManager(f).fetch(
                    {"identificador": "SEQ:x", "secuencia": "AG"}
                )
            self.assertEqual(result["structure_source"], "ESMFold")
            self.assertEqual(request.call_args.kwargs["data"], b"AG")
            self.assertEqual(result["mean_plddt"], 60)

    def test_no_fallback_and_transient_failure_do_not_fold(self):
        import requests

        with tempfile.TemporaryDirectory() as folder:
            f = StructureFetcher(
                Path(folder) / "s", provider_order=["alphafold", "esmfold"], allow_fallback=False
            )
            manager = UniversalStructureManager(f)
            with (
                patch.object(manager, "candidates", side_effect=requests.Timeout("fixture")),
                patch.object(f, "_fold") as fold,
            ):
                with self.assertRaisesRegex(StructureUnavailable, "RETRY_PENDING"):
                    manager.fetch({"identificador": "SEQ:x", "secuencia": "AG"})
                fold.assert_not_called()

    def test_model_versions_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "m.pdb"
            source.write_text(model())
            manager = UniversalStructureManager(StructureFetcher(Path(folder) / "s"))
            item = {"identificador": "SEQ:x", "secuencia": "AG"}
            first = manager.fetch(item, str(source))
            saved = Path(first["path"]).read_bytes()
            source.write_text(model().replace("12.000", "15.000"))
            second = manager.fetch(item, str(source))
            self.assertNotEqual(first["path"], second["path"])
            self.assertEqual(Path(first["path"]).read_bytes(), saved)


if __name__ == "__main__":
    unittest.main()
