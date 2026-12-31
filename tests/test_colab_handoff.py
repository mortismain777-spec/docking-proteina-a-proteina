"""Intercambio Colab sin conexión: identidad, intervalos, ZIP y procedencia."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from docking_matrix.structures.colab_handoff import (
    prepare_request,
    read_request,
    import_result,
    notebook_url,
)
from docking_matrix.structures.sequences import ProteinSequence
from tests.fixtures import model


class ColabHandoffTests(unittest.TestCase):
    def test_resume_validates_saved_model_integrity(self):
        from docking_matrix.structures.colab_handoff import load_imported_result

        with tempfile.TemporaryDirectory() as directory:
            request = prepare_request(directory, ProteinSequence("AG"))
            self.assertIsNone(load_imported_result(request))
            pdb = Path(directory) / "result.pdb"
            pdb.write_text(model())
            record, result = import_result(request, pdb)
            self.assertEqual(load_imported_result(request)[1]["sha256"], result["sha256"])
            Path(result["path"]).write_text(model().replace("12.000", "15.000"))
            with self.assertRaisesRegex(ValueError, "cambió"):
                load_imported_result(request)

    def test_request_keeps_full_reference_and_domain(self):
        with tempfile.TemporaryDirectory() as directory:
            path = prepare_request(directory, ProteinSequence("CAGD"), (2, 3))
            data, record, sequence, start = read_request(path)
            self.assertEqual(sequence, "AG")
            self.assertEqual(start, 2)
            self.assertEqual(record.sequence, "CAGD")
            self.assertEqual(data["status"], "awaiting_notebook")

    def test_import_zip_restores_domain_and_confidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = prepare_request(directory, ProteinSequence("CAGD"), (2, 3))
            archive = Path(directory) / "result.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("query_unrelaxed_rank_001_alphafold2_ptm.pdb", model())
                z.writestr("pae.json", '{"pae":[]}')
            record, result = import_result(path, archive)
            self.assertEqual(result["structure_source"], "ColabFold")
            self.assertEqual(result["mean_plddt"], 60)
            self.assertEqual(result["numbering_map"]["original_start"], 2)
            self.assertEqual(result["residue_range"], [2, 3])
            self.assertTrue(result["artifacts"])
            self.assertEqual(read_request(path)[0]["status"], "imported")

    def test_zip_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = prepare_request(directory, ProteinSequence("AG"))
            archive = Path(directory) / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../outside.txt", "no")
                z.writestr("rank_001.pdb", model())
            with self.assertRaisesRegex(ValueError, "rutas no seguras"):
                import_result(path, archive)
            self.assertFalse((Path(directory) / "outside.txt").exists())

    def test_wrong_protein_not_imported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = prepare_request(directory, ProteinSequence("AA"))
            pdb = Path(directory) / "wrong.pdb"
            pdb.write_text(model())
            with self.assertRaises(ValueError):
                import_result(path, pdb)
            self.assertEqual(read_request(path)[0]["status"], "awaiting_notebook")

    def test_notebook_url_has_fixed_service(self):
        for url in (
            "http://colab.research.google.com/drive/a",
            "https://evil.example/a",
            "https://colab.research.google.com.evil.example/a",
        ):
            with self.assertRaises(ValueError):
                notebook_url(url)


if __name__ == "__main__":
    unittest.main()
