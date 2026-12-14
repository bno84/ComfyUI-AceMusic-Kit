"""Keep ACE's native ABC tail intact and reject unsafe cuts."""

import unittest

from test_planning import RecordingClip
from test_plan_score import run
from test_splice import HEADER


class TailTests(unittest.TestCase):
    def test_keeps_a_finished_partial_final_bar(self):
        abc = HEADER + "V: Vocal\ne16|e8|\nV: Ins\nZ2|\n"
        out, _, _, report = self.generate(abc)
        self.assertEqual(out, abc)
        self.assertIn("2 bars", report)

    def test_keeps_an_unaligned_native_tail_for_pass_through(self):
        abc = HEADER + "V: Vocal\ne16|e16|\nV: Ins\nZ|\n"
        out, _, _, report = self.generate(abc)
        self.assertEqual(out, abc)
        self.assertIn("different bar counts", report)
        with self.assertRaisesRegex(ValueError, "different bar counts"):
            run(abc=abc, end_bar=1)

    def test_does_not_invent_a_missing_barline(self):
        abc = HEADER + "V: Vocal\ne16|e8\nV: Ins\nZ2|\n"
        out, _, _, report = self.generate(abc)
        self.assertEqual(out, abc)
        self.assertIn("no closing bar line", report)

    def test_rejects_an_empty_score(self):
        with self.assertRaisesRegex(ValueError, "returned an empty score"):
            self.generate("")

    @staticmethod
    def generate(abc):
        clip = RecordingClip(f"<think>\nbpm: 145\n</think>\n<abc>\n{abc}</abc>")
        return run(source="generate", properties="locked", bpm=145, keyscale="E minor", timesignature=4, clip=clip)
