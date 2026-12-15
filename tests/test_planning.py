"""Check the ACE native ABC contract without loading a model."""

import unittest
from unittest.mock import Mock

from comfy_fork import nodes_ace as planning


class RecordingClip:
    def __init__(self, decoded="<think>\nbpm: 120\n</think>\n<abc>\nX:1\n</abc>", tokens=None):
        self.decoded = decoded
        self.cond_stage_model = object()
        self.tokens = dict(chat="chat", plan="", use_abc=True, abc="") if tokens is None else tokens
        self.calls = []

    def tokenize(self, caption, **kwargs):
        self.calls.append(("tokenize", caption, kwargs))
        return self.tokens

    def generate(self, tokens, **kwargs):
        self.calls.append(("generate", tokens, kwargs))
        return [123]

    def decode(self, ids, **kwargs):
        self.calls.append(("decode", ids, kwargs))
        return self.decoded


class PlanningTests(unittest.TestCase):
    def test_includes_duration_plan_seed_and_native_abc_sampling(self):
        clip = RecordingClip()
        abc, plan = planning.generate_abc(clip, "jazz", "words", 42, planning.MAX_SEED, 64, "bpm: 120")
        self.assertEqual((abc, plan), ("X:1\n", "bpm: 120"))
        self.assertEqual(clip.calls, [
            ("tokenize", "jazz", dict(lyrics="words", duration=42, seed=planning.MAX_SEED, plan="bpm: 120", sampling=planning.flash_sampling({}, "abc", "plan"), loop_depth=2)),
            ("generate", clip.tokens, dict(max_length=64, seed=planning.MAX_SEED, temperature=0.7,
                                           top_k=30, top_p=0.9, repetition_penalty=1.005)),
            ("decode", [123], dict(skip_special_tokens=False)),
        ])

    def test_bad_request_fails_before_tokenization(self):
        clip = RecordingClip()
        for duration, seed, budget in ((30, -1, 10), (30, 0, 0), (30, 0, 8193), (float("nan"), 0, 99)):
            with self.subTest(duration=duration, seed=seed, budget=budget), self.assertRaises(ValueError):
                planning.generate_abc(clip, "", "", duration, seed, budget)
        self.assertEqual(clip.calls, [])

    def test_yue2_clip_fails_before_sampling(self):
        clip = RecordingClip(tokens=dict(prefix=[1], negative=[], abc_ids=[]))
        with self.assertRaisesRegex(ValueError, "ACE Music Flash CLIP"):
            planning.generate_abc(clip, "", "", 30, 12)
        self.assertEqual(len(clip.calls), 1)

    def test_rejects_malformed_envelopes(self):
        for result in ("X:1\nK:C", "<think>x</think>\n<abc>\nK:C", "x</think>\n<abc>\n</abc>"):
            with self.subTest(result=result), self.assertRaisesRegex(ValueError, "envelope"):
                planning.generate_abc(RecordingClip(result), "", "", 30, 0)

    def test_abc_prefix_is_forwarded_without_mutating_tokens(self):
        prefix = "X:1\nK:C\n"
        clip = RecordingClip("<think>\nbpm: 120\n</think>\n<abc>\nC8|\n</abc>")
        abc, _ = planning.generate_abc(clip, "", "", 30, 0, 64, "bpm: 120", prefix=prefix)
        self.assertEqual(abc, "C8|\n")
        self.assertEqual(clip.calls[1][1]["abc_prefix"], prefix)
        self.assertNotIn("abc_prefix", clip.tokens)

        model = planning.FlashStages(object())
        model._run_stage = Mock(return_value=[1])
        tokenizer = Mock()
        tokenizer.decode.return_value = "C8|D"
        tokens = dict(chat="CHAT", seed=5, abc_prefix=prefix, tokenizer=tokenizer)
        self.assertEqual(model._abc(tokens, "<think>PLAN</think>", 64), "C8|D")
        model._run_stage.assert_called_once_with(tokens, "CHAT<think>PLAN</think>\n<abc>\n" + prefix, "abc", 64, 5, None)
