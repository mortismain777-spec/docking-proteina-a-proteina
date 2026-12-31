import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from docking_matrix.ui import structure_workspace


class WorkspacePreferencesTests(unittest.TestCase):
    def test_remember_source_preserves_provider_order_and_colab_configuration(self):
        preferences = {
            "provider_order": ["alphafold", "colabfold"],
            "colabfold_mode": "google_colab_auto",
        }
        workspace = SimpleNamespace(
            app=SimpleNamespace(preferences=preferences),
            provider=Mock(**{"get.return_value": "esmfold2"}),
        )
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with (
                patch.object(structure_workspace, "PROJECT_ROOT", root),
                patch.object(structure_workspace.messagebox, "showinfo"),
            ):
                structure_workspace.StructureWorkspace.remember_source(workspace)
            saved = json.loads((root / "user_settings.json").read_text(encoding="utf-8"))

        self.assertEqual(saved, {**preferences, "workspace_source": "esmfold2"})
        self.assertEqual(workspace.app.preferences, saved)
