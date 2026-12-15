"""Constrained planning and cover selection without model weights."""

import importlib
import sys
import types
import unittest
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
    Boolean=input_kind(),
)
api = types.ModuleType("comfy_api.latest")
api.io = io
with patch.dict(sys.modules, {"comfy_api.latest": api}):
    combo = importlib.import_module(package.__name__ + ".plan_score")
fields = combo.plan_fields
node = combo.AceMusicAdvancedPlanner
DEFAULTS = dict(source=True, abc=NATIVE, caption="jazz", lyrics="hello", duration=30, seed=12,
                properties="reference", caption_mode="reuse prompt", bpm=0, keyscale="", timesignature=0,
                language="en", plan_caption="", start_bar=1, end_bar=0, duration_source="input",
                max_abc_tokens=8192)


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
        with patch.object(io, "AudioEncoder", input_kind(), create=True):
            inputs = [field["name"] for field in node.define_schema()["inputs"]]
            self.assertNotIn("loop_depth", inputs)
            self.assertNotIn("audio", inputs)
            self.assertNotIn("transcription_mode", inputs)
            schema = {field["name"]: field for field in node.define_schema()["inputs"]}
            for field in ("duration", "seed"):
                self.assertTrue(schema[field]["force_input"])
                self.assertNotIn("default", schema[field])
            choices = schema["language"]["options"]
            self.assertEqual(choices[:2], ["Auto", "Instrumental"])
            self.assertEqual(len(set(choices)), 52)
            self.assertIn("Norwegian Bokmål (nb)", choices)
            self.assertEqual(schema["language"]["default"], "Auto")
            self.assertTrue(schema["audio_encoder"]["lazy"])
            self.assertEqual(schema["source"]["display_name"], "Use reference")
            self.assertIs(schema["source"]["default"], False)
            self.assertEqual(schema["duration_source"]["options"], ["input", "selected bars"])
            for stage in ("plan", "abc"):
                start = inputs.index(f"{stage}_temperature")
                self.assertEqual(inputs[start:start + 7], controls(stage))
            self.assertEqual(inputs[-3:], ["opening_generate", "opening_bars", "continue_generate"])
            self.assertEqual([schema[name]["default"] for name in inputs[-3:]], [False, 8, True])
            self.assertEqual([o["name"] for o in node.define_schema()["outputs"]], ["abc", "plan", "duration", "report"])

    def test_selected_reference_and_overrides(self):
        abc, plan, duration, report = run(properties="locked", start_bar=11, bpm=90, duration_source="selected bars",
                                          caption_mode="custom", plan_caption="jazz: blue\nduration: 100", language="Norwegian Bokmål (nb)")
        data = yaml.safe_load(plan)
        self.assertEqual(tuple(data), fields.FIELDS)
        self.assertEqual(data, dict(bpm=90, keyscale="A minor", timesignature=4, duration=duration,
                                    language="nb", caption="jazz: blue\nduration: 100"))
        self.assertAlmostEqual(duration, 240 / 145)
        self.assertIn("K:Am", abc)
        self.assertIn("1 bars", report)

    def test_ignored_values_never_reach_the_plan(self):
        def resolve(mode, abc=NATIVE):
            return combo.resolve_fields(mode, abc, "generate", "", "", 88, "D major", 3, "")
        self.assertEqual(resolve("generated"), {})
        self.assertEqual(resolve("reference"), dict(bpm=145, keyscale="E minor", timesignature=4))
        self.assertNotIn("language", resolve("locked"))
        with self.assertRaisesRegex(ValueError, "language"):
            run(language="xx")
        self.assertEqual(combo.resolve_fields("generated", "", "generate", "", "", 0, "", 0, "Instrumental"),
                         dict(language="zxx"))
        _, plan, _, _ = run(properties="locked", bpm=88, keyscale="D major", timesignature=3)
        self.assertEqual(yaml.safe_load(plan)["keyscale"], "E minor")
        self.assertEqual(yaml.safe_load(plan)["timesignature"], 4)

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

    def test_reordered_plan_fields_keep_locks_and_canonical_output(self):
        sample = Mock(side_effect=["caption: Jazz\nduration: 600\nbpm: 90\n</think>",
                                   "language: en\nduration: 40\ntimesignature: 3\nkeyscale: D major\n</think>"])
        plan = yaml.safe_load(fields.sample(dict(duration=22), sample))
        self.assertEqual(tuple(plan), fields.FIELDS)
        self.assertEqual(list(plan.values()), [90, "Jazz", 22, "D major", "en", 3])
        self.assertEqual(sample.call_count, 2)

    def test_auto_language_can_be_omitted_without_resampling(self):
        fixed = dict(duration=22, bpm=90, caption="Jazz")
        sample = Mock(return_value="keyscale: D major\ntimesignature: 3\n</think>")
        plan = yaml.safe_load(fields.sample(fixed, sample))
        sample.assert_called_once()
        self.assertEqual(plan, dict(fixed, keyscale="D major", timesignature=3))
        self.assertEqual(yaml.safe_load(fields.sample(plan, lambda _: "</think>")), plan)
        locked = dict(plan, language="ja")
        self.assertEqual(yaml.safe_load(fields.sample(locked, self.fail)), locked)

    def test_missing_field_reports_keys(self):
        fixed = dict(duration=22, bpm=90, caption="Jazz")
        with self.assertRaisesRegex(ValueError, "Missing generated plan fields timesignature.*keyscale"):
            fields.sample(fixed, lambda _: "keyscale: D major\n</think>")

    def test_bad_speculative_suffix_does_not_invalidate_open_fields(self):
        fixed = dict(duration=22, keyscale="D major", language="en", timesignature=3)
        plan = fields.sample(fixed, lambda _: "caption: Jazz\nbpm: 90\nduration: [\n</think>")
        self.assertEqual(yaml.safe_load(plan)["duration"], 22)

    def test_planning_never_transcribes(self):
        encoder = Mock()
        abc, _, duration, _ = run(audio_encoder=encoder)
        self.assertEqual((abc, duration), (NATIVE, 30))
        encoder.generate_abc.assert_not_called()
        with self.assertRaisesRegex(ValueError, "score source"):
            run(source="transcribe", audio_encoder=encoder)

    def test_locked_bypasses_planner_and_composes_with_exact_plan(self):
        options = dict(properties="locked", keyscale="B minor", bpm=88, timesignature=3)
        with patch.object(combo.planning, "generate_abc", return_value=(NATIVE, "")) as compose:
            _, plan, _, _ = run(source=False, clip=object(), **options)
            self.assertEqual(compose.call_args.args[6], plan)
        self.assertEqual(node.check_lazy_status(**(DEFAULTS | options | dict(clip=None, audio_encoder=None))), [])
        with self.assertRaisesRegex(ValueError, "bpm"):
            run(properties="locked")
        with self.assertRaisesRegex(ValueError, "reference|Reference"):
            run(source=False)

    def test_rejects_bad_generation_and_invalid_captions(self):
        for response in ("bpm: 90", "bpm: 90\n</think>"):
            with self.assertRaises(ValueError):
                fields.sample(dict(duration=30), lambda _: response)
        with self.assertRaises(ValueError):
            run(caption_mode="custom", plan_caption="</think>")

    def test_only_request_connected_lazy_inputs(self):
        options = DEFAULTS | dict(language="auto", audio_encoder=None)
        self.assertEqual(node.check_lazy_status(**options), [])
        self.assertEqual(node.check_lazy_status(**options, clip=None), ["clip"])
        self.assertEqual(node.check_lazy_status(**(options | dict(abc=None))), ["abc"])

    def test_reference_stages_use_the_selected_header_and_preserve_bar_content(self):
        opening = '% intro\nV: Vocal\na16-|a16|\nV: Ins\nZ2|\n'
        tail = '% outro\nV: Vocal\nc16|\nV: Ins\nZ|\nV: Vocal\nd16|\nV: Ins\nz'
        with patch.object(combo.planning, "generate_abc", side_effect=[(opening, ""), (tail, "")]) as compose:
            abc, plan, duration, report = run(start_bar=11, opening_generate=True, opening_bars=1,
                                              continue_generate=True, clip=object(), abc_loop_depth=7)
        self.assertIn("Vocal: removed a tie at the opening cut.", report)
        lead, follow = compose.call_args_list
        self.assertTrue(lead.kwargs["prefix"].endswith("K:Am\n"))
        self.assertEqual(lead.args[6], plan)
        self.assertEqual(lead.kwargs["loop_depth"], 7)
        self.assertEqual((lead.args[4], follow.args[4]), (12, 13))
        self.assertTrue(abc.startswith(follow.kwargs["prefix"]))
        parts = combo.splice.parse(abc)
        self.assertEqual([bar.text for bar in parts.bars["Vocal"]], ["a16", '"Am"a16', "c16"])
        self.assertEqual([bar.text for bar in parts.bars["Ins"]], ["Z", "A16", "Z"])
        self.assertEqual(duration, 30)
        for line in ("Opening: 1 bars.", "Continuation: 1 bars."):
            self.assertIn(line, report)

    def test_continuation_keeps_reference_text_and_reports_empty_generation(self):
        anchor = NATIVE.rstrip()
        with patch.object(combo.planning, "generate_abc", return_value=("V: Vocal\ne16|\n", "")) as compose:
            abc, _, _, report = run(abc=anchor, continue_generate=True, clip=object())
        self.assertEqual(compose.call_args.kwargs["prefix"], anchor + "\n")
        self.assertEqual(abc, anchor)
        self.assertIn("no complete bars", report)

    def test_reference_stage_validation_and_lazy_clip(self):
        for name in ("opening_generate", "continue_generate"):
            with self.subTest(stage=name):
                self.assertEqual(node.check_lazy_status(**(DEFAULTS | {name: True, "clip": None})), ["clip"])
                with self.assertRaisesRegex(ValueError, "Connect ACE Music Flash CLIP"):
                    run(**{name: True})
        with patch.object(combo.planning, "generate_abc", return_value=("V: Vocal\ne16|\nV: Ins\nZ|\n", "")):
            with self.assertRaisesRegex(ValueError, "Cannot generate opening.*1 complete bars for 2"):
                run(opening_generate=True, opening_bars=2, clip=object())
        with patch.object(combo.planning, "generate_abc", return_value=(NATIVE, "")) as compose:
            run(source=False, properties="locked", bpm=100, keyscale="B minor",
                timesignature=4, clip=object(), opening_generate=True, continue_generate=True)
        compose.assert_called_once()
        self.assertNotIn("prefix", compose.call_args.kwargs)
