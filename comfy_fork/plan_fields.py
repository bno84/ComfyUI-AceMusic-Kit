"""ACE Music Flash plan serialization and post-generation overrides."""

import math

import yaml


FIELDS = ("bpm", "caption", "duration", "keyscale", "language", "timesignature")


def normalize(name, value):
    if name in ("bpm", "duration", "timesignature"):
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"Expected a number for {name}.")
        number = float(value)
        if not math.isfinite(number) or number <= 0:
            raise ValueError(f"Expected a positive finite {name}.")
        if name == "timesignature" and not number.is_integer():
            raise ValueError("Time signature must be a whole number of beats.")
        if name == "duration" and not 0.08 <= number <= 600:
            raise ValueError("Duration must be between 0.08 and 600 seconds.")
        return int(number) if number.is_integer() else number
    if not isinstance(value, str) or not value.strip() or any(tag in value for tag in ("<think>", "</think>", "<abc>", "<|")):
        raise ValueError(f"Expected nonempty plain text for {name}.")
    if name == "caption" and value.strip().lower() in ("none", "null", "n/a"):
        raise ValueError("The plan caption must contain a usable description.")
    return value.strip()


def ordered(values):
    return {key: normalize(key, values[key]) for key in FIELDS if key in values}


def dump(values):
    # Keep keys at column zero, including duration (rewritten by core ComfyUI).
    return yaml.safe_dump(ordered(values), sort_keys=False, allow_unicode=True, width=4096).strip()


def sample(fields, generate):
    """Sample one complete plan and apply explicit overrides by name."""
    if all(key in fields for key in FIELDS):
        return dump(fields)
    tail = generate("<think>\n")
    if not tail.endswith("</think>"):
        raise ValueError("ACE Music Flash did not finish the plan.")
    body = tail.removesuffix("</think>").strip()
    block = yaml.safe_load(body) if body else {}
    if not isinstance(block, dict):
        raise ValueError("Expected a YAML mapping for the generated plan.")
    values = block | fields
    missing = [key for key in FIELDS if key != "language" and key not in values]
    if missing:
        received = ", ".join(map(str, block)) or "(none)"
        raise ValueError(f"Missing generated plan fields {', '.join(missing)}. Received keys {received}.")
    return dump(values)
