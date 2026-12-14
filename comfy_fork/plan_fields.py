"""ACE Music Flash plan serialization and constrained continuation."""

import math
import re

import yaml


FIELDS = ("bpm", "caption", "duration", "keyscale", "language", "timesignature")
# Flash sometimes samples a placeholder instead of a language code. Omit it.
UNKNOWN_LANGUAGES = ("", "unknown", "und", "none", "null", "n/a")


def is_unknown_language(value):
    return value is None or (isinstance(value, str) and value.strip().lower() in UNKNOWN_LANGUAGES)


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
    return {key: normalize(key, values[key]) for key in FIELDS
            if key in values and not (key == "language" and is_unknown_language(values[key]))}


def dump(values):
    # Keep keys at column zero, including duration (rewritten by core ComfyUI).
    return yaml.safe_dump(ordered(values), sort_keys=False, allow_unicode=True, width=4096).strip()


def sample(fields, generate):
    """Sample each open run of fields from the prefix fixed so far."""
    values, done = {}, set()
    for index, key in enumerate(FIELDS):
        if key in fields:
            values[key] = fields[key]
        elif key not in done:
            prefix = "<think>\n" + (dump(values) + "\n" if values else "")
            tail = generate(prefix)
            if not tail.endswith("</think>"):
                raise ValueError("ACE Music Flash did not finish the plan.")
            # Ignore the speculative suffix from the first fixed field onward.
            stop = next((i for i in range(index, len(FIELDS)) if FIELDS[i] in fields), len(FIELDS))
            if stop < len(FIELDS):
                tail = re.split(r"(?m)^(?:" + "|".join(FIELDS[stop:]) + r"):", tail, maxsplit=1)[0]
            block = yaml.safe_load(tail.removesuffix("</think>"))
            if not isinstance(block, dict) or list(block) != list(FIELDS[index:stop]):
                raise ValueError(f"Expected plan fields {', '.join(FIELDS[index:stop])} in trained order.")
            done.update(block)
            values.update(ordered(block))
    return dump(values)
