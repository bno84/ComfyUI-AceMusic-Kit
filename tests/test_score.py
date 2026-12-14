"""Exercise the ACE score node's generation and offline reuse paths."""

import importlib
import sys
import types
import unittest
from unittest.mock import patch

from test_planning import RecordingClip
from test_score_core import package
from test_splice import NATIVE


def input_kind():
    return types.SimpleNamespace(Input=lambda name, **options: dict(name=name, **options),
                                 Output=lambda name, **options: dict(name=name, **options))


io = types.SimpleNamespace(
    ComfyNode=object, Schema=lambda **options: options, NodeOutput=lambda *values: values,
    Clip=input_kind(), Combo=input_kind(), String=input_kind(), Float=input_kind(), Int=input_kind(),
)
api = types.ModuleType("comfy_api.latest")
api.io = io
with patch.dict(sys.modules, {"comfy_api.latest": api}):
    nodes = importlib.import_module(package.__name__ + ".score_nodes")
node = nodes.AceMusicAdvancedScore


def execute(source, **options):
    return node.execute(source, "caption", "lyrics", 30, 7, **options)


class ScoreNodeTests(unittest.TestCase):
    def test_declares_an_ace_node_with_abc_and_plan_outputs(self):
        schema = node.define_schema()
        self.assertEqual(schema["node_id"], "bno84.AceMusicAdvancedScore")
        self.assertEqual([output["name"] for output in schema["outputs"]], ["abc", "plan", "report"])

    def test_clip_is_lazy_only_for_generation(self):
        self.assertEqual(node.check_lazy_status("reuse"), [])
        self.assertEqual(node.check_lazy_status("generate"), ["clip"])
        self.assertEqual(node.check_lazy_status("generate", clip=object()), [])

    def test_reuses_full_score_and_plan_without_clip(self):
        abc, plan, report = execute("reuse", abc=NATIVE, plan="bpm: 145\n")
        self.assertEqual((abc, plan), (NATIVE, "bpm: 145\n"))
        self.assertIn("11 bars", report)

    def test_requires_existing_abc_in_reuse_mode(self):
        with self.assertRaisesRegex(ValueError, "ABC to reuse"):
            execute("reuse", clip=object())

    def test_generates_once_with_the_requested_seed_and_returns_native_plan(self):
        clip = RecordingClip(f"<think>\nbpm: 145\n</think>\n<abc>\n{NATIVE}</abc>")
        abc, plan, report = execute("generate", clip=clip, plan="bpm: 145", start_bar=9)
        self.assertIn("% verse", abc)
        self.assertEqual(plan, "bpm: 145")
        self.assertIn("3 bars", report)
        self.assertEqual(clip.calls[1][2]["seed"], 7)
        self.assertEqual(len(clip.calls), 3)
