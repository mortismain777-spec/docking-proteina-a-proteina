import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from docking_matrix.results.condition_comparison import condition_record
from docking_matrix.results.molecular_dynamics import SimulationSettings, contact_map


class FollowupAnalysisTests(unittest.TestCase):
    def test_contacts_respect_periodic_box_and_distance_threshold(self):
        coordinates = np.array([[0.1, 0, 0], [2.0, 0, 0], [3.8, 0, 0], [0.95, 0, 0]])
        observed = contact_map(coordinates, np.eye(3) * 4, [0, 1], [2, 3])
        np.testing.assert_array_equal(observed, [[True, False], [False, False]])

    def test_condition_keeps_top_pose_and_best_pose_distinct(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            models = root / "models"
            report = root / "dockq.csv"
            report.write_text("Pose,DockQ\n1,0.10\n2,0.40\n3,\n", encoding="utf-8")
            report.with_name("procedencia.json").write_text(json.dumps({
                "poses": [{"pose": str(models / "modelo_1_visor.pdb")}],
                "reference": "3K6G.pdb", "reference_chains": ["A", "D"], "reference_sha256": "test",
            }), encoding="utf-8")
            entry = condition_record("Fragmento", {"Carpeta_Modelos": str(models)}, root, report)
            self.assertEqual((entry["DockQ pose 1"], entry["Mejor DockQ"], entry["Mejor pose"]), (0.1, 0.4, 2))
            with self.assertRaisesRegex(ValueError, "otra carpeta"):
                condition_record("Fragmento", {"Carpeta_Modelos": str(root / "other")}, root, report)

    def test_sampling_interval_cannot_exceed_production(self):
        with self.assertRaises(ValueError):
            SimulationSettings(steps=12, interval=20)
