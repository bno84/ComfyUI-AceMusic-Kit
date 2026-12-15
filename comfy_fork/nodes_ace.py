# SPDX-License-Identifier: GPL-3.0-only
# Fork of ComfyUI by Comfy Org and contributors
# https://github.com/Comfy-Org/ComfyUI/blob/6fe8a34635f29664a0e2b12cc135c4426fe24dda/comfy_extras/nodes_ace.py
# 2026-12-14 — Separated plan, ABC and conditioning calls from node schemas and widgets.
# 2026-12-15 — Apply only the duration policy selected by the planner.

from copy import copy

from .ace_music_flash import FRAMES_PER_SECOND, MAX_PLAN_TOKENS, SAMPLING_DEFAULTS, FlashStages


MAX_ABC_TOKENS = 8192
MAX_SEED = (1 << 64) - 1
PLAN_ABC_BOUNDARY = "</think>\n<abc>\n"
ABC_END = "</abc>"


def _validate(clip, duration, seed, max_abc_tokens=MAX_ABC_TOKENS):
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"Seed must be an integer between 0 and {MAX_SEED}.")
    if type(max_abc_tokens) is not int or not 1 <= max_abc_tokens <= MAX_ABC_TOKENS:
        raise ValueError(f"ABC token budget must be an integer between 1 and {MAX_ABC_TOKENS}.")
    if type(duration) not in (int, float) or not 0.08 <= duration <= 600:
        raise ValueError("Duration must be between 0.08 and 600 seconds.")
    if clip is None:
        raise ValueError("Connect an ACE Music Flash CLIP to generate a score.")


def flash_sampling(widgets, *stages):
    sampling = {}
    for stage in stages:
        defaults = SAMPLING_DEFAULTS[stage]
        overrides = {field: widgets[f"{stage}_{field}"] for field in defaults._fields if f"{stage}_{field}" in widgets}
        sampling[stage] = defaults._replace(**overrides)
    return sampling


def _view(clip, *, plan_only=False):
    # Keep the original patcher and tokenizer. Other nodes share the original
    # encoder, so never install methods on it or change its class.
    view = copy(clip)
    view.cond_stage_model = FlashStages(clip.cond_stage_model, plan_only=plan_only)
    return view


def _tokens(clip, caption, lyrics, duration, seed, plan, **options):
    tokens = clip.tokenize(caption, lyrics=lyrics, duration=duration, seed=seed, plan=plan, **options)
    if not {"chat", "plan", "use_abc", "abc"}.issubset(tokens):
        raise ValueError("Score generation requires an ACE Music Flash CLIP.")
    return tokens


def generate_plan(clip, caption, lyrics, duration, seed, *, loop_depth=2, plan_fields=None,
                  max_plan_tokens=MAX_PLAN_TOKENS, **widgets):
    """Sample YAML without spending tokens on a score."""
    _validate(clip, duration, seed)
    if type(max_plan_tokens) is not int or not 1 <= max_plan_tokens <= MAX_PLAN_TOKENS:
        raise ValueError(f"Plan token budget must be an integer between 1 and {MAX_PLAN_TOKENS}.")
    tokens = _tokens(clip, caption, lyrics, duration, seed, "",
                     sampling=flash_sampling(widgets, "plan"), loop_depth=loop_depth)
    tokens["max_plan_tokens"] = max_plan_tokens
    if plan_fields is not None:
        tokens["plan_fields"] = dict(plan_fields)
    ids = _view(clip, plan_only=True).generate(tokens, seed=seed)
    plan = clip.decode(ids, skip_special_tokens=False)
    return plan.removeprefix("<think>").removesuffix("</think>").strip()


def generate_abc(clip, caption, lyrics, duration, seed, max_abc_tokens=MAX_ABC_TOKENS, plan="",
                 *, loop_depth=2, prefix="", **widgets):
    """Sample ABC after an optional prefix and return only the new text."""
    _validate(clip, duration, seed, max_abc_tokens)
    if prefix and (not plan.strip() or ABC_END in prefix):
        raise ValueError("ABC prefix sampling requires a plan and an open ABC score.")
    sampling = flash_sampling(widgets, "abc", "plan")
    tokens = _tokens(clip, caption, lyrics, duration, seed, plan, sampling=sampling, loop_depth=loop_depth)
    if prefix:
        tokens = dict(tokens, abc_prefix=prefix)
    abc = sampling["abc"]
    ids = _view(clip).generate(tokens, max_length=max_abc_tokens, temperature=abc.temperature,
                               top_k=abc.top_k, top_p=abc.top_p, repetition_penalty=abc.repetition_penalty, seed=seed)
    decoded = clip.decode(ids, skip_special_tokens=False)
    yaml_plan, boundary, abc = decoded.partition(PLAN_ABC_BOUNDARY)
    if not boundary or not yaml_plan.startswith("<think>") or not abc.endswith(ABC_END):
        raise ValueError("ACE Music Flash returned an invalid plan and ABC envelope.")
    # ACE's generate() wraps the score even when its native stage hit the budget.
    # The envelope therefore gives no reliable stop reason for the score itself.
    return abc.removesuffix(ABC_END), yaml_plan.removeprefix("<think>").strip()


def generate_music(clip, caption, lyrics, duration, seed, *, plan="", abc="", use_abc=False,
                   loop_depth=2, **widgets):
    """Return scheduled conditioning and actual audio duration in seconds."""
    _validate(clip, duration, seed)
    tokens = _tokens(clip, caption, lyrics, duration, seed, plan, use_abc=use_abc, abc=abc,
                     sampling=flash_sampling(widgets, "music", "plan", "abc"), loop_depth=loop_depth)
    conditioning = _view(clip).encode_from_tokens_scheduled(tokens)
    return conditioning, conditioning[0][1]["audio_codes"].shape[-1] / FRAMES_PER_SECOND
