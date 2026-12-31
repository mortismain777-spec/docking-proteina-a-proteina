"""Pruebas offline de identidad, FASTA, variantes y traducciones anotadas."""

import unittest
from Bio.Seq import Seq
from Bio.SeqRecord import SeqRecord
from Bio.SeqFeature import SeqFeature, FeatureLocation
from docking_matrix.structures.sequences import (
    ProteinSequence,
    parse_fasta,
    mutate,
    SequenceResolver,
)


class SequenceTests(unittest.TestCase):
    def test_fasta_and_hash(self):
        records = parse_fasta(">uno\na c\nDE\n>dos\nACDE\n")
        self.assertEqual(records[0].sequence, "ACDE")
        self.assertEqual(records[0].sha256, records[1].sha256)

    def test_invalid_input(self):
        for text in ("ACDE", ">x\nACX", ">x\n", ">\nACDE", ">x\nAC*"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_fasta(text)

    def test_mutation_identity(self):
        original = ProteinSequence("ACDE")
        variant = mutate(original, "A1V,E4G")
        self.assertEqual(variant.sequence, "VCDG")
        self.assertEqual(original.sequence, "ACDE")
        self.assertEqual(variant.parent_sha256, original.sha256)
        self.assertNotEqual(variant.sha256, original.sha256)
        for bad in ("G1V", "A0V", "A1V,A1G", "E5A"):
            with self.assertRaises(ValueError):
                mutate(original, bad)

    def test_cds_selectors_are_distinct_and_translation_table(self):
        entry = SeqRecord(Seq("ATGTGATAA"), id="NC_TEST.1")
        entry.features = [
            SeqFeature(
                FeatureLocation(0, 9),
                type="CDS",
                qualifiers={
                    "gene": ["g1"],
                    "locus_tag": ["loc1"],
                    "protein_id": ["XP_TEST.1"],
                    "transl_table": ["4"],
                },
            )
        ]
        records = SequenceResolver.cds_from_record(entry)
        self.assertEqual(records[0].sequence, "MW")
        self.assertEqual(records[0].gene, "g1")
        self.assertEqual(records[0].locus_tag, "loc1")
        self.assertEqual(records[0].protein_id, "XP_TEST.1")

    def test_pseudogene_not_translated(self):
        entry = SeqRecord(Seq("ATGTAA"), id="NC_TEST.1")
        entry.features = [
            SeqFeature(FeatureLocation(0, 6), type="CDS", qualifiers={"pseudo": [""]})
        ]
        self.assertEqual(SequenceResolver.cds_from_record(entry), [])

    def test_csv_preserves_cds_selector_case(self):
        from docking_matrix.pipeline import read_inputs
        from unittest.mock import Mock, patch

        items = read_inputs(
            "tipo,identificador,nombre_comun,categoria\nligando,NCBI_GENOME:NC_TEST.1#CDS:gene=AbcD,x,\nreceptor,P00533,y,A\n"
        )
        resolver = SequenceResolver(Mock())
        with patch.object(
            resolver, "genome", return_value=[ProteinSequence("AG", gene="AbcD", source="NCBI CDS")]
        ):
            self.assertEqual(resolver.resolve(items[0]).gene, "AbcD")

    def test_all_cds_requires_explicit_selection(self):
        from unittest.mock import Mock

        resolver = SequenceResolver(Mock())
        with self.assertRaisesRegex(ValueError, "REQUIRES_SELECTION"):
            resolver.resolve({"identificador": "NCBI_GENOME:NC_TEST.1#ALL_CDS"})


if __name__ == "__main__":
    unittest.main()
