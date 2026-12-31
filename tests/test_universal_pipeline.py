"""Compatibilidad de lotes, procedencia y adaptador ColabFold con proceso real simulado."""

import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docking_matrix.pipeline import Pipeline, read_inputs, protein_key
from docking_matrix.structures.data_fetcher import StructureFetcher
from docking_matrix.structures.universal import UniversalStructureManager
from docking_matrix.structures.sequences import ProteinSequence
from docking_matrix.structures.colabfold_provider import ColabFoldProvider
from tests.fixtures import model


class UniversalPipelineTests(unittest.TestCase):
    def test_pipeline_exports_provenance_and_rejects_changed_sequence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pdb = root / "source.pdb"
            pdb.write_text(model())
            f = StructureFetcher(root / "source")
            metadata = UniversalStructureManager(f).fetch(
                {"identificador": "SEQ:x", "secuencia": "AG"}, str(pdb)
            )
            metadata.update(structure_source="ColabFold", prediction_method="test source")
            stream = io.StringIO()
            writer = csv.DictWriter(
                stream,
                fieldnames=[
                    "tipo",
                    "identificador",
                    "nombre_comun",
                    "categoria",
                    "secuencia",
                    "pdb_local",
                    "modelo_metadatos",
                ],
            )
            writer.writeheader()
            for role, category in (("ligando", ""), ("receptor", "A")):
                writer.writerow(
                    {
                        "tipo": role,
                        "identificador": "SEQ:x",
                        "nombre_comun": "x",
                        "categoria": category,
                        "secuencia": "AG",
                        "pdb_local": metadata["path"],
                        "modelo_metadatos": json.dumps(metadata),
                    }
                )
            items = read_inputs(stream.getvalue())
            batch = Pipeline.create(
                root / "batch",
                items,
                9606,
                {},
                False,
                "",
                albumin=False,
                cache_directory=root / "cache",
            )
            batch.prepare()
            self.assertEqual(batch.config["errors"], {})
            self.assertEqual(len(batch.config["jobs"]), 1)
            self.assertEqual(batch.config["jobs"][0]["Fuente_Ligando"], "ColabFold")
            self.assertEqual(batch.config["structures"][protein_key(items[0])]["mean_plddt"], 60)
            reloaded = Pipeline.load(root / "batch")
            reloaded.prepare()
            self.assertEqual(len(reloaded.config["jobs"]), 1)
            reloaded.config["proteins"][0]["secuencia"] = "VG"
            reloaded.prepare()
            self.assertIn("secuencia cambió", reloaded.config["errors"][protein_key(items[0])])

    def test_reject_official_accession_with_custom_sequence(self):
        with self.assertRaisesRegex(ValueError, "SEQ:"):
            read_inputs(
                "tipo,identificador,nombre_comun,categoria,secuencia\nligando,P00533,x,,AG\nreceptor,SEQ:y,y,A,AG\n"
            )

    def test_colabfold_process_and_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "fake_colab.py"
            script.write_text(
                "import sys,pathlib,json\nif '--help' in sys.argv: print('test colabfold');sys.exit(0)\nout=pathlib.Path(sys.argv[2]);out.mkdir()\n(out/'query_unrelaxed_rank_001.pdb').write_text("
                + repr(model())
                + ")\n(out/'pae.json').write_text('{}')\n",
                encoding="utf-8",
            )
            settings = {
                "command": [sys.executable, str(script)],
                "allow_cpu": True,
                "installation_revision": "fixture-1",
            }
            f = StructureFetcher(root / "work")
            provider = ColabFoldProvider(settings)
            available = {
                "command": provider.command(),
                "gpu": "No detectada por nvidia-smi",
                "help_sha256": "test",
            }
            result = provider.predict(f, ProteinSequence("AG"), "AG", 4, available)
            self.assertEqual(result["structure_source"], "ColabFold")
            manifest = json.loads(
                (Path(result["prediction_directory"]) / "prediction.json").read_text()
            )
            self.assertEqual(manifest["status"], "completed")
            self.assertTrue(any("pae.json" in name for name in manifest["artifacts"]))
            self.assertNotIn("--cpu", manifest["command"])
            self.assertEqual(result["numbering_map"]["original_start"], 4)

    def test_colabfold_failure_keeps_log(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "fail.py"
            script.write_text("import sys\nprint('fixture failure')\nsys.exit(2)\n")
            f = StructureFetcher(root / "work")
            p = ColabFoldProvider({"command": [sys.executable, str(script)], "allow_cpu": True})
            with self.assertRaisesRegex(ValueError, "código 2"):
                p.predict(f, ProteinSequence("AG"), "AG", 1, {"gpu": "No detectada"})
            manifests = list((root / "work").glob("colabfold_*/prediction.json"))
            self.assertEqual(json.loads(manifests[0].read_text())["status"], "failed")
            self.assertIn("fixture failure", manifests[0].with_name("process.log").read_text())


if __name__ == "__main__":
    unittest.main()
