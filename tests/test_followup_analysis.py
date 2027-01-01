import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

import numpy as np

from docking_matrix.results.condition_comparison import condition_record
from docking_matrix.results.md_analysis import aligned_rmsds
from docking_matrix.results.md_import import import_colab_results
from docking_matrix.results.md_colab import export_colab
from docking_matrix.results.molecular_dynamics import SimulationSettings, contact_map


class FollowupAnalysisTests(unittest.TestCase):
    def test_colab_zip_extracts_the_run_without_using_foreign_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "colab.zip"
            pose = b"END\n"
            digest = hashlib.sha256(pose).hexdigest()
            prepared = {name: digest for name in ("sistema.pdb", "sistema.xml", "posiciones_nm.npy")}
            with ZipFile(archive, "w") as package:
                for name in (*prepared, "entrada.pdb", "contactos.csv"):
                    package.writestr(f"simulacion/{name}", pose)
                package.writestr("simulacion/replica_1_fotogramas/0.npz", b"sample")
                package.writestr("simulacion/configuracion.json", json.dumps({
                    "schema": 2, "progress": [{"production": 0}], "pose_sha256": digest,
                    "prepared": prepared, "settings": {"interval": 2},
                }))
                package.writestr("../ruta_ajena.txt", "archivo ajeno a la simulación")
            run = import_colab_results(archive, root / "importacion")
            self.assertEqual((run / "entrada.pdb").read_bytes(), pose)
            self.assertFalse((root / "ruta_ajena.txt").exists())
    def test_aligned_rmsd_keeps_ligand_displacement_after_receptor_fit(self):
        receptor = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float)
        ligand = np.array([[1, 1, 1], [2, 1, 1]], dtype=float)
        rotation = np.array([[0, 1, 0], [-1, 0, 0], [0, 0, 1]])
        offset = np.array([5, 2, 3])
        rec_rmsd, lig_rmsd = aligned_rmsds(receptor @ rotation + offset,
                                          ligand @ rotation + offset + [0, 0, 0.2],
                                          receptor, ligand)
        self.assertAlmostEqual(rec_rmsd, 0)
        self.assertAlmostEqual(lig_rmsd, 2)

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

    def test_colab_export_contains_executable_cells_and_exact_input(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pose = root / "complejo.pdb"
            pose.write_bytes(b"END\n")
            (root / "procedencia.json").write_text("{}", encoding="utf-8")
            notebook, archive = export_colab(pose, SimulationSettings(replicas=2))
            for cell in json.loads(notebook.read_text(encoding="utf-8"))["cells"]:
                if cell["cell_type"] == "code":
                    compile("".join(cell["source"]), notebook.name, "exec")
            with ZipFile(archive) as package:
                request = json.loads(package.read("solicitud.json"))
                self.assertEqual(request["settings"]["replicas"], 2)
                self.assertEqual(request["sha256"], hashlib.sha256(package.read("complejo.pdb")).hexdigest())
