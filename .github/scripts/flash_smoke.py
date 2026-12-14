"""Exercise the fork through real ComfyUI CLIP calls with scripted CPU outputs."""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from comfy.cli_args import args
args.cpu = True

import torch
from comfy.sd import CLIP
from comfy.text_encoders.ace_music_flash import AceMusicFlashTokenizer
from comfy_fork.nodes_ace import generate_abc, generate_music
from comfy_api.latest import _io
from types import ModuleType

pack = ModuleType("flash_test_pack")
pack.__path__ = [str(Path(__file__).resolve().parents[2])]
sys.modules[pack.__name__] = pack
from flash_test_pack.plan_node import AceMusicGeneratePlanLegacy


def run_plan(mode, **inputs):
    live = {"plan_mode": mode, **inputs}
    schema, _, data = _io.get_finalized_class_inputs(AceMusicGeneratePlanLegacy.INPUT_TYPES(), live)
    assert schema["required"]["plan_mode"][0] == "COMBO"
    for name in ("caption", "lyrics"):
        assert schema["optional"][name][1]["forceInput"]
    for name in ("clip", "caption", "lyrics", "plan", "duration", "seed"):
        assert (schema["optional"] | schema["required"])[name][1]["lazy"]
    return AceMusicGeneratePlanLegacy.execute(**_io.build_nested_inputs(live, data)).result[0]


pending = dict(clip=None, caption=None, lyrics=None, plan=None, duration=None, seed=None)
assert AceMusicGeneratePlanLegacy.check_lazy_status("generate", **pending) == ["clip", "caption", "lyrics", "duration", "seed"]
assert AceMusicGeneratePlanLegacy.check_lazy_status("use supplied plan", **pending) == ["plan"]


class Codec:
    def encode(self, text, **kwargs):
        return SimpleNamespace(ids=list(text.encode()))

    def decode(self, ids, **kwargs):
        return bytes(ids).decode()


calls = []
responses = iter(["unfinished", "<think>\nduration: 12\nbpm: 120\n</think>", "X:1\nK:C\nC|D", [1, 2, 3]])


def stage(ids, limit, name, seed, device, dtype, tokenizer, sampling, depth):
    if name == "plan":
        assert depth == 3 and tuple(sampling) == (20, 0.8, 0.6, 12, 1.1)
    calls.append((name, seed, tokenizer.decode(ids)))
    result = next(responses)
    return tokenizer.encode(result).ids if isinstance(result, str) else result


encoder = torch.nn.Module()
encoder.execution_device = torch.device("cpu")
encoder.reset_clip_options = Mock()
encoder.set_clip_options = Mock()
encoder.lm = SimpleNamespace(generate_stage=stage)
encoder.prompt_encoder = encoder.lyrics_encoder = lambda ids, dtype: (ids,)
clip = CLIP(no_init=True)
clip.cond_stage_model = encoder
clip.tokenizer = AceMusicFlashTokenizer.__new__(AceMusicFlashTokenizer)
clip.tokenizer.lm = clip.tokenizer.dit = Codec()
clip.patcher = Mock(load_device=encoder.execution_device, forced_hooks=None)
clip.load_model = Mock()
clip.layer_idx = clip.apply_hooks_to_conds = None
clip.tokenizer_options = {}

raw = "# keep this comment\nbpm: 120\n"
assert run_plan("use supplied plan", plan=raw) == raw
for invalid in ("", "bpm: [", "plain text", "{}"):
    try:
        run_plan("use supplied plan", plan=invalid)
    except ValueError:
        continue
    raise AssertionError(invalid)
assert not calls
plan = run_plan("generate", clip=clip, caption="jazz", lyrics="hello", duration=12, seed=4,
                plan_temperature=0.6, plan_top_k=20, plan_top_p=0.8, plan_penalty_window=12,
                plan_repetition_penalty=1.1, loop_depth=3)
assert plan == "duration: 12\nbpm: 120"
assert [c[:2] for c in calls] == [("plan", 4), ("plan", 1000007)]
abc, plan = generate_abc(clip, "jazz", "hello", 15, 5, plan=plan)
assert abc == "X:1\nK:C\nC|\n"
assert plan == "duration: 15\nbpm: 120" and plan in calls[-1][2]
conditioning, seconds = generate_music(clip, "jazz", "hello", 15, 6, plan=plan, abc=abc)
assert calls[-1][:2] == ("music", 7) and abc in calls[-1][2]
assert seconds == 3 / 25 and conditioning[0][1]["audio_codes"].tolist() == [[1, 2, 3]]
assert len(calls) == 4 and clip.cond_stage_model is encoder

from flash_test_pack.plan_score import AceMusicGeneratePlan, AceMusicAdvancedPlanner

assert "plan_mode" not in AceMusicGeneratePlan.INPUT_TYPES()["required"]
assert "audio_encoder" in AceMusicAdvancedPlanner.INPUT_TYPES()["optional"]
responses = iter(["bpm: 93\ncaption: Blue\nduration: 55\n</think>",
                  "keyscale: D minor\nlanguage: en\ntimesignature: 4\n</think>"])
result = AceMusicGeneratePlan.execute(clip, 12, 4, caption="jazz", lyrics="hello", plan_temperature=0.6, plan_top_k=20,
                                  plan_top_p=0.8, plan_penalty_window=12, plan_repetition_penalty=1.1, loop_depth=3)
assert calls[-1][2].endswith("<think>\nbpm: 93\ncaption: Blue\nduration: 12\n")
assert result.result[0] == "bpm: 93\ncaption: Blue\nduration: 12\nkeyscale: D minor\nlanguage: en\ntimesignature: 4"
