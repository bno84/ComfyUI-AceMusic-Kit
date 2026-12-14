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
from comfy_fork.nodes_ace import generate_abc, generate_music, generate_plan
from types import ModuleType

pack = ModuleType("flash_test_pack")
pack.__path__ = [str(Path(__file__).resolve().parents[2])]
sys.modules[pack.__name__] = pack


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
    calls.append((name, seed, tokenizer.decode(ids), limit, depth))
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

plan = generate_plan(clip=clip, caption="jazz", lyrics="hello", duration=12, seed=4,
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
                                  plan_top_p=0.8, plan_penalty_window=12, plan_repetition_penalty=1.1, plan_loop_depth=3)
assert calls[-1][2].endswith("<think>\nbpm: 93\ncaption: Blue\nduration: 12\n")
assert result.result[0] == "bpm: 93\ncaption: Blue\nduration: 12\nkeyscale: D minor\nlanguage: en\ntimesignature: 4"

responses = iter(["caption: Swing\nduration: 12\n</think>", "X:1\nK:C\nC|\n</abc>"])
AceMusicAdvancedPlanner.execute(
    source="generate", duration=12, seed=4, clip=clip, properties="locked", caption_mode="generate",
    bpm=120, keyscale="C major", timesignature=4, language="en", plan_caption="", start_bar=1,
    end_bar=0, duration_source="input", transcription_mode="full", plan_temperature=0.6,
    plan_top_k=20, plan_top_p=0.8, plan_penalty_window=12, plan_repetition_penalty=1.1,
    max_plan_tokens=256, plan_loop_depth=3, max_abc_tokens=2048, abc_loop_depth=5)
assert [(name, limit, depth) for name, _, _, limit, depth in calls[-2:]] == [
    ("plan", 256, 3), ("abc", 2048, 5)]
