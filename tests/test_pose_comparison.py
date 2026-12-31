"""Verifica el mapeo por secuencia antes de pasar las poses al motor externo."""

import unittest

import gemmi

from docking_matrix.results.pose_comparison import correspondences


def residues(names):
    chain = []
    for name in names:
        residue = gemmi.Residue()
        residue.name = name
        chain.append(residue)
    return chain


class PoseComparisonTests(unittest.TestCase):
    def test_larger_pose_aligns_to_reference_and_keeps_mutated_position(self):
        native = residues(["GLN", "ALA", "LEU", "GLY", "TRP", "ASP"])
        pose = residues(["HIS", "GLN", "ALA", "ARG", "GLY", "TRP", "ASP", "CYS"])
        pairs, coverage, identity = correspondences(native, pose, "B → D")
        self.assertEqual(pairs, [(i, i + 1) for i in range(6)])
        self.assertEqual(coverage, 1.0)
        self.assertAlmostEqual(identity, 5 / 6)

    def test_unrelated_chain_is_rejected(self):
        native = residues(["GLN", "ALA", "LEU", "GLY", "TRP", "ASP"])
        with self.assertRaisesRegex(ValueError, "cadenas"):
            correspondences(native, residues(["ARG", "THR", "SER", "CYS", "PRO", "HIS"]), "B → A")
