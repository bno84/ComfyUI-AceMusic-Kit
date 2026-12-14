"""Generate fresh ABC and its YAML plan with the native ACE Music Flash CLIP."""

MAX_ABC_TOKENS = 8192
MAX_SEED = (1 << 64) - 1
PLAN_ABC_BOUNDARY = "</think>\n<abc>\n"
ABC_END = "</abc>"


def generate_abc(clip, caption, lyrics, duration, seed, max_abc_tokens=MAX_ABC_TOKENS, plan=""):
    """Return the ABC and YAML payloads exposed by AceMusicFlashGenerateABC."""
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"Seed must be an integer between 0 and {MAX_SEED}.")
    if type(max_abc_tokens) is not int or not 1 <= max_abc_tokens <= MAX_ABC_TOKENS:
        raise ValueError(f"ABC token budget must be an integer between 1 and {MAX_ABC_TOKENS}.")
    if type(duration) not in (int, float) or not 0.08 <= duration <= 600:
        raise ValueError("Duration must be between 0.08 and 600 seconds.")
    if clip is None:
        raise ValueError("Connect an ACE Music Flash CLIP to generate a score.")
    tokens = clip.tokenize(caption, lyrics=lyrics, duration=duration, seed=seed, plan=plan)
    # YuE2 exposes an ABC token prefix; ACE Music Flash takes a YAML plan and
    # returns a framed plan and score. Supplying ABC to ACE only affects music encoding.
    if not {"chat", "plan", "use_abc", "abc"}.issubset(tokens):
        raise ValueError("Score generation requires an ACE Music Flash CLIP.")
    ids = clip.generate(tokens, max_length=max_abc_tokens, seed=seed, temperature=0.7,
                        top_k=30, top_p=0.9, repetition_penalty=1.005)
    decoded = clip.decode(ids, skip_special_tokens=False)
    yaml_plan, boundary, abc = decoded.partition(PLAN_ABC_BOUNDARY)
    if not boundary or not yaml_plan.startswith("<think>") or not abc.endswith(ABC_END):
        raise ValueError("ACE Music Flash returned an invalid plan and ABC envelope.")
    # ACE's generate() wraps the score even when its native stage hit the budget.
    # The envelope therefore gives no reliable stop reason for the score itself.
    return abc.removesuffix(ABC_END), yaml_plan.removeprefix("<think>").strip()
