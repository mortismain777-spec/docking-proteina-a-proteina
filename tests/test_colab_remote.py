"""Puente sin red: integridad de transferencia y errores antes de preparar docking."""

import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from docking_matrix.structures.colab_remote import (
    RemoteColabFoldProvider,
    output_value,
    prediction_code,
    download_code,
    configuration,
)
from docking_matrix.structures.sequences import ProteinSequence
from tests.fixtures import model


class RemoteColabTests(unittest.TestCase):
    def test_outputs_and_runtime_errors(self):
        self.assertEqual(
            output_value(
                {
                    "data": {
                        "outputs": [
                            {"output_type": "stream", "text": ['log\nDM_RESULT:{"ok":true}\n']}
                        ]
                    }
                }
            ),
            {"ok": True},
        )
        with self.assertRaisesRegex(RuntimeError, "GPU no disponible"):
            output_value(
                {
                    "data": {
                        "outputs": [
                            {
                                "output_type": "error",
                                "ename": "RuntimeError",
                                "evalue": "GPU no disponible",
                            }
                        ]
                    }
                }
            )
        with self.assertRaisesRegex(RuntimeError, "confirmación"):
            output_value({"data": {"outputs": []}})

    def test_connection_required_and_identity_available_offline(self):
        provider = RemoteColabFoldProvider()
        self.assertIn("1.6.3", provider.cache_identity()["installation_revision"])
        with patch(
            "docking_matrix.structures.colab_remote.active_bridge",
            side_effect=ValueError("NEEDS_CONNECTION"),
        ):
            with self.assertRaisesRegex(ValueError, "NEEDS_CONNECTION"):
                provider.check()

    def test_generated_code_is_valid_python_and_parameters_are_data(self):
        compile(prediction_code("AG", "dm_test", 3, 0), "prediction.py", "exec")
        compile(download_code("dm_test", 0, 500), "download.py", "exec")
        self.assertEqual(
            configuration({"colabfold_mode": "google_colab_auto"})["execution_mode"],
            "google_colab_auto",
        )

    def test_automatic_import_validates_sequence_and_hash(self):
        for wrong_hash in (False, True):
            with self.subTest(wrong_hash=wrong_hash), tempfile.TemporaryDirectory() as temp:
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, "w") as z:
                    z.writestr("query_unrelaxed_rank_001.pdb", model())
                    z.writestr("scores.json", '{"plddt":[90,90]}')
                content = buffer.getvalue()
                fetcher = SimpleNamespace(directory=Path(temp), stop=None, callback=Mock())
                calls = []

                def fake_execute(bridge, code, *args):
                    calls.append(code)
                    if "importlib.metadata" in code:
                        return {"version": "1.6.3", "gpu": "Tesla T4"}
                    if "root.mkdir" in code:
                        request = next(Path(temp).glob("*/colab_request.json"))
                        job = json.loads(request.read_text())["jobname"]
                        return {
                            "size": len(content),
                            "sha256": (
                                "wrong" if wrong_hash else hashlib.sha256(content).hexdigest()
                            ),
                            "job": job,
                        }
                    return {"data": base64.b64encode(content).decode()}

                with (
                    patch(
                        "docking_matrix.structures.colab_remote.active_bridge", return_value=Mock()
                    ),
                    patch.object(RemoteColabFoldProvider, "check", return_value={}),
                    patch(
                        "docking_matrix.structures.colab_remote.execute", side_effect=fake_execute
                    ),
                ):
                    if wrong_hash:
                        with self.assertRaisesRegex(RuntimeError, "huella"):
                            RemoteColabFoldProvider().predict(
                                fetcher, ProteinSequence("CAGD"), "AG", 2
                            )
                        self.assertFalse(list(Path(temp).glob("*/result_*/colabfold.pdb")))
                    else:
                        result = RemoteColabFoldProvider().predict(
                            fetcher, ProteinSequence("CAGD"), "AG", 2,
                            RemoteColabFoldProvider().cache_identity(),
                        )
                        self.assertEqual(result["execution_mode"], "google_colab_auto")
                        self.assertEqual(result["structure_source"], "ColabFold")
                        self.assertEqual(result["coverage"], 1)
                        self.assertIn("   2", Path(result["path"]).read_text())
                        self.assertFalse(result["user_declared_provider"])
                self.assertEqual(len(calls), 3)

    def test_timeout_is_not_automatically_resubmitted(self):
        with (
            tempfile.TemporaryDirectory() as temp,
            patch("docking_matrix.structures.colab_remote.active_bridge", return_value=Mock()),
            patch.object(RemoteColabFoldProvider, "check", return_value={}),
            patch(
                "docking_matrix.structures.colab_remote.execute",
                side_effect=TimeoutError("revisa el cuaderno"),
            ) as execute,
        ):
            with self.assertRaises(TimeoutError):
                RemoteColabFoldProvider().predict(
                    SimpleNamespace(directory=Path(temp), stop=None, callback=Mock()),
                    ProteinSequence("AG"),
                    "AG",
                    1,
                )
            self.assertEqual(execute.call_count, 1)

    def test_valid_cached_remote_model_can_be_used_without_connection(self):
        from docking_matrix.structures.data_fetcher import StructureFetcher
        from docking_matrix.structures.universal import UniversalStructureManager

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "remote_model.pdb"
            source.write_text(model())
            fetcher = StructureFetcher(
                root / "first", cache_directory=root / "cache", provider_order=["colabfold"]
            )
            settings = {"execution_mode": "google_colab_auto"}
            with patch.object(
                RemoteColabFoldProvider,
                "predict",
                return_value={"path": str(source), "structure_source": "ColabFold"},
            ) as predict:
                manager = UniversalStructureManager(fetcher, settings)
                manager.fetch({"identificador": "SEQ:example", "secuencia": "AG"})
                self.assertEqual(predict.call_count, 1)
            offline = StructureFetcher(
                root / "second", cache_directory=root / "cache", provider_order=["colabfold"]
            )
            with (
                patch(
                    "docking_matrix.structures.colab_remote.active_bridge",
                    side_effect=ValueError("NEEDS_CONNECTION"),
                ),
                patch.object(
                    RemoteColabFoldProvider,
                    "predict",
                    side_effect=AssertionError("No debe predecir de nuevo"),
                ),
            ):
                result = UniversalStructureManager(offline, settings).fetch(
                    {"identificador": "SEQ:example", "secuencia": "AG"}
                )
            self.assertTrue(result["cache_hit"])
            self.assertEqual(result["structure_source"], "ColabFold")
