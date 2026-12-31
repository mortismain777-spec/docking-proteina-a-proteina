"""Comprueba el contrato JSON de Biohub y la validación antes de usar un PDB."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from docking_matrix.structures import esmfold2
from docking_matrix.structures.structure_cache import pdb_info
from tests.fixtures import model


class BiohubTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.fetcher = SimpleNamespace(
            directory=Path(temp.name),
            stop=None,
            esm_max_length=400,
            chains="",
            callback=Mock(),
            remote_client=Mock(),
        )
        self.response = self.fetcher.remote_client.post.return_value
        self.response.status_code = 200
        self.response.json.return_value = {"model": esmfold2.MODEL, "pdb": model()}
        key = patch.object(esmfold2, "_session_key", "test-local-key")
        key.start()
        self.addCleanup(key.stop)
        state = patch.multiple(esmfold2, _credits_blocked=False, _quota_pause_until=0.0)
        state.start()
        self.addCleanup(state.stop)

    def test_pdb_contract_checks_identity_and_keeps_original_numbering(self):
        result = esmfold2.predict(self.fetcher, "AG", 11)
        args, options = self.fetcher.remote_client.post.call_args
        self.assertEqual(args, (esmfold2.URL,))
        self.assertFalse(options["allow_redirects"])
        self.assertEqual(options["json"], {
            "sequence": "AG", "model": esmfold2.MODEL, "include_pdb": True,
        })
        self.assertEqual(options["headers"]["Authorization"], "Bearer test-local-key")
        self.assertNotIn("test-local-key", str(result))
        self.assertEqual(result["numbering_map"]["original_start"], 11)
        self.assertEqual(pdb_info(result["path"], "ESMFold2", "AG")["mean_plddt"], 60)
        with self.assertRaises(ValueError):
            esmfold2.predict(self.fetcher, "GA", 1)
        self.assertEqual(len(list(self.fetcher.directory.glob("*.pdb"))), 1)

    def test_missing_key_does_not_send_sequence(self):
        with patch.object(esmfold2, "_session_key", None), patch.dict(os.environ, {"BIOHUB_API_KEY": ""}):
            with self.assertRaisesRegex(ValueError, "NEEDS_CONNECTION"):
                esmfold2.predict(self.fetcher, "AG", 1)
        self.fetcher.remote_client.post.assert_not_called()

    def test_quota_failure_is_one_attempt_and_no_model(self):
        self.response.status_code = 402
        with self.assertRaisesRegex(esmfold2.BiohubRejected, "cuota"):
            esmfold2.predict(self.fetcher, "AG", 1)
        with self.assertRaisesRegex(esmfold2.BiohubRejected, "pausado"):
            esmfold2.predict(self.fetcher, "GA", 1)
        self.fetcher.remote_client.post.assert_called_once()
        self.assertFalse(list(self.fetcher.directory.glob("*.pdb")))

    def test_429_honors_retry_after_without_sending_pending_sequences(self):
        self.response.status_code = 429
        self.response.headers = {"Retry-After": "180"}
        with patch.object(esmfold2.time, "monotonic", side_effect=[100, 100, 279, 280]):
            with self.assertRaisesRegex(esmfold2.requests.HTTPError, "límite"):
                esmfold2.predict(self.fetcher, "AG", 1)
            with self.assertRaisesRegex(TimeoutError, "en pausa"):
                esmfold2.predict(self.fetcher, "GA", 1)
            self.fetcher.remote_client.post.assert_called_once()
            self.response.status_code = 401
            with self.assertRaisesRegex(ValueError, "clave"):
                esmfold2.predict(self.fetcher, "AG", 1)
        self.assertEqual(self.fetcher.remote_client.post.call_count, 2)

    def test_access_rejection_does_not_write_model(self):
        self.response.status_code = 403
        with self.assertRaises(esmfold2.BiohubRejected):
            esmfold2.predict(self.fetcher, "AG", 1)
        self.assertFalse(list(self.fetcher.directory.glob("*.pdb")))
