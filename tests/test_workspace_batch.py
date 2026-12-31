"""Regresiones de importación masiva y procedencia visible en resultados."""
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from openpyxl import Workbook

from docking_matrix.pipeline import structure_label
from docking_matrix.structures.sequences import SequenceResolver
from docking_matrix.structures.workspace_inputs import excel_entries, resolve_excel_entry
from docking_matrix.ui.colab_connection import connection_target
from docking_matrix.ui.application import App


class WorkspaceBatchTests(unittest.TestCase):
    def test_tkinter_busy_method_does_not_block_closing(self):
        widget = SimpleNamespace(busy=lambda: None)
        app = SimpleNamespace(busy=False, winfo_children=lambda: [widget], destroy=Mock())
        with patch("docking_matrix.ui.application.messagebox.showinfo") as notice:
            App.close_app(app)
            app.destroy.assert_called_once()
            notice.assert_not_called()
            widget.busy = True
            App.close_app(app)
            notice.assert_called_once()
            app.destroy.assert_called_once()

    def test_excel_keeps_separate_roles_and_intervals(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "entradas.xlsx"
            book = Workbook()
            book.active.append(("secuencia", "tipo", "categoria", "residuo_inicio", "residuo_fin"))
            book.active.append(("AGD", "ligando", None, None, None))
            book.active.append(("ARD", "receptor", "b", 2, 3))
            book.save(path)
            book.close()
            items = list(excel_entries(path))
        resolved = [resolve_excel_entry(SequenceResolver(None), row) for _, row in items]
        self.assertEqual(resolved[0][1:], (("ligando", ""), None))
        self.assertEqual(resolved[1][1:], (("receptor", "B"), (2, 3)))
        self.assertEqual(resolved[1][0].sequence, "ARD")

    def test_variant_label_retains_reference_numbering(self):
        label = structure_label(
            {"nombre_comun": "Barstar", "residuo_inicio": 2, "residuo_fin": 90},
            {"sequence_record": {"mutations": ["D40A"]}},
        )
        self.assertEqual(label, ("Barstar [D40A]", "2–90"))

    def test_connection_target_keeps_link_on_colab(self):
        bridge = "https://colab.research.google.com/notebooks/empty.ipynb#mcpProxyToken=fake"
        notebook = "https://colab.research.google.com/drive/Nota_01?authuser=1"
        self.assertEqual(connection_target(bridge, notebook), notebook + "#mcpProxyToken=fake")
        with self.assertRaises(ValueError):
            connection_target(bridge, "https://example.com/drive/Nota_01")
