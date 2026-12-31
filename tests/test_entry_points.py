"""Comprueba que mover módulos no rompe los comandos ni el proceso de seguimiento."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from docking_matrix.pipeline import Pipeline, read_inputs
from docking_matrix.project_paths import PROJECT_ROOT
from docking_matrix.engines.local_engine import LocalEngine, native_scores
from tests.fixtures import INPUT


class EntryPointTests(unittest.TestCase):
    def test_native_nine_column_output_ignores_header_and_keeps_energy_column(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hdock.out"
            path.write_text(
                "Grid spacing: 1.200\nAngle step: 15.000\n"
                "Initial rotation: 0.0 0.0 0.0\nr.pdb 0 0 0\nl.pdb 0 0 0\n"
                "2.1 2.4 5.9 -10.9 0.1 4.7 -120.5 54.6 1.0\n"
                "1.5 2.5 3.9 -10.0 -5.8 25.5 -90.0 62.9 1.0\n",
                encoding="utf-8",
            )
            self.assertEqual(native_scores(path), [-120.5, -90.0])

    def test_local_check_reports_missing_fftw_library(self):
        engine = LocalEngine("/tools/hdocklite")
        engine.use_wsl = True

        def inspect(command, **kwargs):
            output = "\tlibfftw3.so.3 => not found\n" if "ldd" in command else ""
            return subprocess.CompletedProcess(command, 0, stdout=output, stderr="")

        with (
            patch("docking_matrix.engines.local_engine.shutil.which", return_value="wsl.exe"),
            patch("docking_matrix.engines.local_engine.subprocess.run", side_effect=inspect),
        ):
            with self.assertRaisesRegex(RuntimeError, "libfftw3.so.3"):
                engine.check()

    def command(self, script, *arguments, cwd=None):
        return subprocess.run(
            [sys.executable, str(PROJECT_ROOT / script), *arguments],
            cwd=cwd or PROJECT_ROOT,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )

    def test_public_launchers_work_outside_project_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            for script in ("app.py", "setup_local.py", "result_monitor.py"):
                with self.subTest(script=script):
                    result = self.command(script, "--help", cwd=folder)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("usage:", result.stdout.lower())

    def test_package_entry_point_exposes_preparation_cli(self):
        result = subprocess.run(
            [sys.executable, "-m", "docking_matrix", "--help"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--prepare-csv", result.stdout)
        self.assertIn("--no-fallback", result.stdout)

    def test_monitor_launcher_handles_unsubmitted_batch_without_network(self):
        with tempfile.TemporaryDirectory() as folder:
            batch_path = Path(folder) / "batch"
            Pipeline.create(batch_path, read_inputs(INPUT), 9606, {}, False, "", albumin=False)
            result = self.command(
                "result_monitor.py",
                "--batch",
                str(batch_path),
                "--interval",
                "60",
                "--models",
                "1",
                "--no-notify",
                cwd=folder,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            state = json.loads((batch_path / "monitor_state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "sin_envios")
            self.assertFalse((batch_path / "run-log.csv").exists())
