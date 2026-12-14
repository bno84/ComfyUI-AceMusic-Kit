"""Test the grouped ABC behavior shared by ACE Music Flash and YuE2."""

import importlib
import sys
import types
import unittest
from pathlib import Path

from test_splice import HEADER, NATIVE

package = types.ModuleType("acemusic_score_test_pack")
package.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules[package.__name__] = package
score = importlib.import_module(package.__name__ + ".score")


class ScoreCoreTests(unittest.TestCase):
    def test_semantic_fields_and_defaults(self):
        self.assertEqual(score.normalize_field("Q", "1/8=240"), score.normalize_field("Q", "120"))
        self.assertEqual(score.normalize_field("M", "C"), score.normalize_field("M", "4/4"))
        self.assertEqual(score.normalize_field("K", "Cmajor"), "C")
        for field, value in (("M", "4/0"), ("K", "H"), ("L", "0/8"), ("Q", "1/0=90"), ("Q", "fast 120")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                score.normalize_field(field, value)
        facts = score.analyze(NATIVE.replace("Q:1/4=145\n", ""))
        self.assertEqual(facts["bpm"], 120)
        self.assertIn("assumes 120 BPM", facts["diagnostics"][0])

    def test_analysis_uses_written_tempos_and_sections(self):
        abc = HEADER + "V: Vocal\ne16|\nV: Ins\nZ|\n% verse\nV: Vocal\nQ:60\ne16|\nV: Ins\nQ:60\nZ|\n"
        facts = score.analyze(abc)
        self.assertEqual(facts["voices"], ["Vocal", "Ins"])
        self.assertEqual(facts["bars"], 2)
        self.assertAlmostEqual(facts["written_seconds"], 240 / 145 + 4)
        self.assertEqual(facts["sections"][1], dict(bar=1, bars=1, label="verse"))

    def test_meter_error_suggests_only_a_unit_that_fits_measured_bars(self):
        header = HEADER.replace("L:1/16", "L:1/32")
        abc = header + "V: Vocal\nC16|C16|\nV: Ins\nZ2|\n"
        with self.assertRaisesRegex(ValueError, "interior bars fit L:1/16"):
            score.analyze(abc)
        with self.assertRaises(ValueError) as error:
            score.analyze(abc.replace("Z2|", "C8|C8|"))
        self.assertNotIn("interior bars fit", str(error.exception))

    def test_selection_rejects_voice_state_disagreement(self):
        abc = HEADER + "V: Vocal\ne16|\nV: Ins\nK:C\nZ|\n"
        with self.assertRaisesRegex(ValueError, "different M/K/Q state"):
            score.select(abc, 1, 1)

    def test_selects_an_inclusive_range_and_preserves_a_whole_score(self):
        abc = NATIVE + "\n"
        self.assertEqual(score.select(abc), (abc, []))
        self.assertEqual(score.select(abc, 1, 11), (abc, []))
        part, warnings = score.select(abc, 9, 0)
        self.assertEqual(warnings, [])
        self.assertEqual(score.analyze(part)["bars"], 3)
        self.assertIn("% verse\n", part)
        with self.assertRaisesRegex(ValueError, "Choose bars"):
            score.select(abc, 11, 12)

class PreviewTests(unittest.TestCase):
    def test_selected_key_and_written_section_lengths(self):
        data = score.preview(NATIVE, 11)
        self.assertEqual(data["source"]["bars"], 11)
        self.assertEqual(data["selected"]["fields"]["K"], "Am")
        self.assertAlmostEqual(data["selected"]["sections"][0]["seconds"], 240 / 145, places=3)
        self.assertEqual(data["source"]["voices"], 2)

    def test_bad_cut_keeps_source_and_rest_expansion_is_bounded(self):
        data = score.preview(NATIVE, 99)
        self.assertEqual(data["source"]["bars"], 11)
        self.assertIsNone(data["selected"])
        self.assertTrue(data["warnings"])
        with self.assertRaises(ValueError):
            score.preview(HEADER + "Z999999999|", 2)
