# SPDX-License-Identifier: GPL-3.0-only
# Fork of ComfyUI by Comfy Org and contributors
# https://github.com/Comfy-Org/ComfyUI/blob/6fe8a34635f29664a0e2b12cc135c4426fe24dda/comfy/text_encoders/ace_music_flash.py
# 2026-12-14 — Extracted generation stages, added plan-only execution and reused core weights.

import math
import re
from typing import NamedTuple

import yaml

from . import plan_fields


INSTRUCTION = "Generate audio semantic tokens based on the given conditions:"
FRAMES_PER_SECOND = 25
MAX_PLAN_TOKENS = 1024


class StageSampling(NamedTuple):
    top_k: int
    top_p: float
    temperature: float
    penalty_window: int
    repetition_penalty: float


SAMPLING_DEFAULTS = {
    "plan": StageSampling(30, 0.9, 1.0, 0, 1.0),
    "abc": StageSampling(30, 0.9, 0.7, 100, 1.005),
    "music": StageSampling(100, 0.95, 1.0, 50, 1.2),
}


class FlashStages:
    """Override generation on a local CLIP view while core manages the encoder."""

    def __init__(self, encoder, *, plan_only=False):
        self.encoder = encoder
        self.plan_only = plan_only

    def __getattr__(self, name):
        return getattr(self.encoder, name)

    def _run_stage(self, tokens, prefix, stage, limit, seed, sampling=None):
        import torch
        import comfy.model_management as mm

        device = torch.device(self.execution_device)
        dtype = torch.bfloat16 if mm.should_use_bf16(device) else torch.float32
        tokenizer = tokens["tokenizer"].lm
        ids = tokenizer.encode(prefix, add_special_tokens=False).ids
        sampling = sampling or tokens.get("sampling", {}).get(stage)
        return self.lm.generate_stage(ids, limit, stage, seed % (2 ** 64), device, dtype, tokenizer, sampling, tokens.get("loop_depth", 2))

    def _plan(self, tokens):
        plan = tokens["plan"].strip()
        chat = tokens["chat"]
        duration = tokens["duration"]
        tok = tokens["tokenizer"]

        def parse_plan(text):
            meta = yaml.safe_load(text.removeprefix("<think>").removesuffix("</think>").strip())
            if not isinstance(meta, dict):
                raise ValueError("Expected a YAML mapping in the ACE Music Flash plan")
            return meta

        limit = tokens.get("max_plan_tokens", MAX_PLAN_TOKENS)
        duration_line = f"duration: {duration:.15g}"
        if plan:
            body = plan.removeprefix("<think>").removesuffix("</think>").strip()
            body = re.sub(r"(?m)^duration:.*$", duration_line, body) if re.search(r"(?m)^duration:", body) else f"{body}\n{duration_line}"
            plan = f"<think>\n{body}\n</think>"
            meta = parse_plan(plan)
        else:
            for attempt in range(5):
                seed = tokens["seed"] + attempt * 1_000_003
                plan = tok.lm.decode(self._run_stage(tokens, chat, "plan", limit, seed), skip_special_tokens=False)
                field = re.search(r"(?m)^duration:.*$", plan)
                if plan.endswith("</think>") and (field is None or field[0] != duration_line):
                    boundary = field or re.search(r"(?m)^(keyscale|language|timesignature):|</think>", plan)
                    partial = plan[:boundary.start()] + duration_line + "\n"
                    plan = partial + tok.lm.decode(self._run_stage(tokens, chat + partial, "plan", limit, seed), skip_special_tokens=False)
                try:
                    if not plan.endswith("</think>"):
                        raise ValueError("ACE Music Flash did not finish the plan")
                    meta = parse_plan(plan)
                    break
                except (ValueError, yaml.YAMLError):
                    if attempt == 4:
                        raise
        return plan, meta

    def _abc(self, tokens, plan, limit, sampling=None):
        abc_prefix = tokens.get("abc_prefix", "")
        prefix = tokens["chat"] + plan + "\n<abc>\n" + abc_prefix
        ids = self._run_stage(tokens, prefix, "abc", limit, tokens["seed"], sampling)
        score = tokens["tokenizer"].decode(ids, skip_special_tokens=False)
        if "</abc>" in score:
            return score.split("</abc>", 1)[0]
        if abc_prefix:
            # The caller validates the generated tail against the supplied
            # header and drops any incomplete group at the token limit.
            return score
        # Keep complete bars when the score hit its token limit.
        header = re.search(r"(?m)^K:[^\n]*\n", score)
        bar = score.rfind("|")
        return score[:bar + 1] + "\n" if header and bar >= header.end() else ""

    def generate(self, tokens, do_sample=True, max_length=8192, temperature=0.7, top_k=30, top_p=0.9,
                 repetition_penalty=1.005, seed=None, **kwargs):
        if seed is not None:
            tokens = dict(tokens, seed=seed)
        if self.plan_only and "plan_fields" in tokens:
            limit = tokens.get("max_plan_tokens", MAX_PLAN_TOKENS)
            for attempt in range(5):
                stage_seed = tokens["seed"] + attempt * 1_000_003

                def continuation(prefix):
                    ids = self._run_stage(tokens, tokens["chat"] + prefix, "plan", limit, stage_seed)
                    return tokens["tokenizer"].lm.decode(ids, skip_special_tokens=False)

                try:
                    body = plan_fields.sample(tokens["plan_fields"], continuation)
                    return tokens["tokenizer"].lm.encode(body, add_special_tokens=False).ids
                except (ValueError, yaml.YAMLError):
                    if attempt == 4:
                        raise
        plan, _ = self._plan(tokens)
        if self.plan_only:
            return tokens["tokenizer"].lm.encode(plan, add_special_tokens=False).ids
        abc = tokens.get("sampling", {}).get("abc", SAMPLING_DEFAULTS["abc"])
        score = self._abc(tokens, plan, max_length, abc._replace(top_k=top_k, top_p=top_p, temperature=temperature if do_sample else 0,
                                                                 repetition_penalty=repetition_penalty))
        return tokens["tokenizer"].lm.encode(plan + "\n<abc>\n" + score + "</abc>", add_special_tokens=False).ids

    def encode_token_weights(self, tokens):
        plan, meta = self._plan(tokens)
        prefix = tokens["chat"] + plan
        if tokens["use_abc"]:
            score = tokens["abc"]
            if not score.strip():
                score = self._abc(tokens, plan, 8192)
            if score:
                prefix += "\n<abc>\n" + score + "</abc>"
            else:
                prefix = prefix.replace("use_abc: true<|im_end|>", "use_abc: false<|im_end|>")
        duration = tokens["duration"]
        codes = self._run_stage(tokens, prefix + "\n\n", "music", max(1, math.floor(duration * FRAMES_PER_SECOND)), tokens["seed"] + 1)
        if not codes:
            raise ValueError("ACE Music Flash ended the music sequence before producing audio codes")
        lyrics = tokens["lyrics"]
        words = re.sub(r"\[[^\]]*\]", " ", lyrics).strip()
        language = str(meta.get("language") or "").split(",")[0].strip() if words else "zxx"
        if words and language.lower() in ("", "unknown", "und", "zxx", "none", "null", "n/a"):
            language = "en"
        caption = meta.get("caption")
        if not isinstance(caption, str) or caption.strip().lower() in ("", "n/a", "none", "null"):
            caption = tokens["caption"]
        meter = str(meta.get("timesignature") or "N/A").replace("time signature", "").strip()
        prompt = (f"# Instruction\n{INSTRUCTION}\n\n# Caption\n{caption}\n\n# Metas\n"
                  f"- bpm: {meta.get('bpm') or 'N/A'}\n- timesignature: {meter}\n- keyscale: {meta.get('keyscale') or 'N/A'}\n"
                  f"- duration: {math.ceil(duration)} seconds\n<|endoftext|>\n")
        lyric = f"# Languages\n{language}\n\n# Lyric\n{lyrics}<|endoftext|>\n"

        import torch
        import comfy.model_management as mm

        device = torch.device(self.execution_device)
        dtype = torch.bfloat16 if mm.should_use_bf16(device) else torch.float32
        def encode(tower, text, limit):
            ids = tokens["tokenizer"].dit.encode(text, add_special_tokens=False).ids[:limit]
            return tower(torch.tensor([ids], device=device), dtype=dtype)[0]

        return encode(self.prompt_encoder, prompt, 512), None, {
            "lyrics": encode(self.lyrics_encoder, lyric, 2048), "audio_codes": torch.tensor([codes], dtype=torch.long)}
