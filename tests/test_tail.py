"""Keep ACE's native ABC tail intact and reject unsafe cuts."""

import unittest

from test_planning import RecordingClip
from test_score import execute
from test_splice import HEADER


class TailTests(unittest.TestCase):
    def test_keeps_a_finished_partial_final_bar(self):
        abc = HEADER + "V: Vocal\ne16|e8|\nV: Ins\nZ2|\n"
        out, _, report = execute("generate", clip=self.clip_for(abc))
        self.assertEqual(out, abc)
        self.assertIn("2 bars", report)

    def test_keeps_an_unaligned_native_tail_for_pass_through(self):
        abc = HEADER + "V: Vocal\ne16|e16|\nV: Ins\nZ|\n"
        out, _, report = execute("generate", clip=self.clip_for(abc))
        self.assertEqual(out, abc)
        self.assertIn("different bar counts", report)
        with self.assertRaisesRegex(ValueError, "different bar counts"):
            execute("reuse", abc=abc, end_bar=1)

    def test_does_not_invent_a_missing_barline(self):
        abc = HEADER + "V: Vocal\ne16|e8\nV: Ins\nZ2|\n"
        out, _, report = execute("generate", clip=self.clip_for(abc))
        self.assertEqual(out, abc)
        self.assertIn("no closing bar line", report)

    def test_preserves_an_empty_abc_payload_and_its_yaml_plan(self):
        abc, plan, report = execute("generate", clip=self.clip_for(""))
        self.assertEqual(abc, "")
        self.assertEqual(plan, "bpm: 145")
        self.assertIn("returned an empty score", report)

    @staticmethod
    def clip_for(abc):
        return RecordingClip(f"<think>\nbpm: 145\n</think>\n<abc>\n{abc}</abc>")
