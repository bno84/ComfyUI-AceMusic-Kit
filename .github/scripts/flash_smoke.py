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


class Codec:
    def encode(self, text, **kwargs):
        return SimpleNamespace(ids=list(text.encode()))

    def decode(self, ids, **kwargs):
        return bytes(ids).decode()


calls = []
responses = iter(["unfinished", "<think>\nduration: 12\nbpm: 120\n</think>", "X:1\nK:C\nC|D", [1, 2, 3]])


def stage(ids, limit, name, seed, device, dtype, tokenizer, sampling, depth):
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

plan = generate_plan(clip, "jazz", "hello", 12, 4)
assert plan == "duration: 12\nbpm: 120"
assert [c[:2] for c in calls] == [("plan", 4), ("plan", 1000007)]
abc, plan = generate_abc(clip, "jazz", "hello", 15, 5, plan=plan)
assert abc == "X:1\nK:C\nC|\n"
assert plan == "duration: 15\nbpm: 120" and plan in calls[-1][2]
conditioning, seconds = generate_music(clip, "jazz", "hello", 15, 6, plan=plan, abc=abc)
assert calls[-1][:2] == ("music", 7) and abc in calls[-1][2]
assert seconds == 3 / 25 and conditioning[0][1]["audio_codes"].tolist() == [[1, 2, 3]]
assert len(calls) == 4 and clip.cond_stage_model is encoder
