"""Constrained planning and cover selection without model weights."""

import importlib
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml

from test_score_core import package
from test_splice import NATIVE


def input_kind():
    return types.SimpleNamespace(Input=lambda name, **options: dict(name=name, **options),
                                 Output=lambda name, **options: dict(name=name, **options))


io = types.SimpleNamespace(
    ComfyNode=object, Schema=lambda **options: options, NodeOutput=lambda *values, **kwargs: values,
    Clip=input_kind(), Combo=input_kind(), String=input_kind(), Float=input_kind(), Int=input_kind(),
)
api = types.ModuleType("comfy_api.latest")
api.io = io
with patch.dict(sys.modules, {"comfy_api.latest": api}):
    combo = importlib.import_module(package.__name__ + ".plan_score")
fields = combo.plan_fields
node = combo.AceMusicAdvancedPlanner
DEFAULTS = dict(source="reuse", abc=NATIVE, caption="jazz", lyrics="hello", duration=30, seed=12,
                properties="reference", caption_mode="reuse prompt", bpm=0, keyscale="", timesignature=0,
                language="en", plan_caption="", start_bar=1, end_bar=0, duration_source="input",
                transcription_mode="full", max_abc_tokens=8192)


def run(**kwargs):
    return node.execute(**(DEFAULTS | kwargs))


class PlanScoreTests(unittest.TestCase):
    def test_schemas(self):
        names = {field["name"] for field in combo.AceMusicGeneratePlan.define_schema()["inputs"]}
        self.assertFalse({"plan", "plan_mode", "loop_depth"} & names)
        def controls(stage):
            return [f"{stage}_{key}" for key in ("temperature", "top_p", "top_k", "repetition_penalty",
                                                "penalty_window")] + [f"max_{stage}_tokens", f"{stage}_loop_depth"]
        standalone = [field["name"] for field in combo.AceMusicGeneratePlan.define_schema()["inputs"]]
        self.assertEqual(standalone[-7:], controls("plan"))
        with patch.object(io, "Audio", input_kind(), create=True), patch.object(io, "AudioEncoder", input_kind(), create=True):
            inputs = [field["name"] for field in node.define_schema()["inputs"]]
            self.assertNotIn("loop_depth", inputs)
            for stage in ("plan", "abc"):
                start = inputs.index(f"{stage}_temperature")
                self.assertEqual(inputs[start:start + 7], controls(stage))
            self.assertEqual([o["name"] for o in node.define_schema()["outputs"]], ["abc", "plan", "duration", "report"])

    def test_selected_reference_and_overrides(self):
        abc, plan, duration, report = run(start_bar=11, bpm=90, duration_source="selected bars",
                                          caption_mode="custom", plan_caption="jazz: blue\nduration: 100", language="no")
        data = yaml.safe_load(plan)
        self.assertEqual(tuple(data), fields.FIELDS)
        self.assertEqual(data, dict(bpm=90, keyscale="A minor", timesignature=4, duration=duration,
                                    language="no", caption="jazz: blue\nduration: 100"))
        self.assertAlmostEqual(duration, 240 / 145)
        self.assertIn("K:Am", abc)
        self.assertIn("1 bars", report)

    def test_header_conversion(self):
        self.assertEqual(combo.reference_fields("M:6/8\nQ:3/8=60\nK:F#m\nC|"),
                         dict(timesignature=6, bpm=90, keyscale="F# minor"))
        self.assertEqual(combo.reference_fields("K:Bb\n"), dict(keyscale="B♭ major"))
        self.assertEqual(combo.reference_fields("K:Ddor\n"), {})

    def test_sampling_in_order(self):
        sample = Mock(side_effect=["caption: Jazz\nduration: 600\nkeyscale: D major\n</think>",
                                   "language: en\ntimesignature: 3\n</think>"])
        plan = fields.sample(dict(bpm=90, duration=22, keyscale="A minor", timesignature=4), sample)
        self.assertEqual(sample.call_args_list[0].args[0], "<think>\nbpm: 90\n")
        self.assertTrue(sample.call_args.args[0].endswith("caption: Jazz\nduration: 22\nkeyscale: A minor\n"))
        self.assertEqual(tuple(yaml.safe_load(plan)), fields.FIELDS)
        self.assertEqual(yaml.safe_load(plan)["timesignature"], 4)

    def test_transcribe(self):
        encoder = Mock()
        encoder.generate_abc.return_value = [NATIVE]
        audio = dict(waveform=SimpleNamespace(shape=(1, 2, 96000)), sample_rate=48000)
        abc, plan, duration, _ = run(source="transcribe", audio=audio, audio_encoder=encoder,
                                     duration_source="audio", transcription_mode="melody")
        encoder.generate_abc.assert_called_once_with(audio["waveform"], 48000, melody_only=True)
        self.assertEqual((abc, duration, yaml.safe_load(plan)["bpm"]), (NATIVE, 2, 145))

    def test_locked_bypasses_planner_and_composes_with_exact_plan(self):
        options = dict(properties="locked", keyscale="B minor", bpm=88, timesignature=3)
        with patch.object(combo.planning, "generate_abc", return_value=(NATIVE, "")) as compose:
            _, plan, _, _ = run(source="generate", clip=object(), **options)
            self.assertEqual(compose.call_args.args[6], plan)
        self.assertEqual(node.check_lazy_status(**(DEFAULTS | options | dict(clip=None, audio=None))), [])
        with self.assertRaisesRegex(ValueError, "bpm"):
            run(properties="locked")
        with self.assertRaisesRegex(ValueError, "reference|Reference"):
            run(source="generate")

    def test_rejects_bad_generation_and_invalid_captions(self):
        for response in ("bpm: 90", "caption: x\nbpm: 90\n</think>", "bpm: 90\n</think>"):
            with self.assertRaises(ValueError):
                fields.sample(dict(duration=30), lambda _: response)
        with self.assertRaises(ValueError):
            run(caption_mode="custom", plan_caption="</think>")

    def test_only_request_connected_lazy_inputs(self):
        options = DEFAULTS | dict(source="transcribe", audio=object(), audio_encoder=object())
        self.assertEqual(node.check_lazy_status(**options), [])
        self.assertEqual(node.check_lazy_status(**options, clip=None), ["clip"])
        self.assertEqual(node.check_lazy_status(**(options | dict(audio=None))), ["audio"])
