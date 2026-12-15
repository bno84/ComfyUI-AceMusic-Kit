"""ACE Music Flash plan serialization and constrained continuation."""

import math
import re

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
    """Sample each open run of fields from the prefix fixed so far."""
    values = {}
    sampled_until = 0
    for index, key in enumerate(FIELDS):
        if key in fields:
            values[key] = fields[key]
        elif index >= sampled_until:
            prefix = "<think>\n" + (dump(values) + "\n" if values else "")
            tail = generate(prefix)
            if not tail.endswith("</think>"):
                raise ValueError("ACE Music Flash did not finish the plan.")
            # Field order matters when building the next prefix. Read by name
            # so a repeated locked field cannot truncate or override this run.
            stop = next((i for i in range(index, len(FIELDS)) if FIELDS[i] in fields), len(FIELDS))
            needed = FIELDS[index:stop]
            body = tail.removesuffix("</think>")
            try:
                block = yaml.safe_load(body)
            except yaml.YAMLError:
                # A malformed speculative suffix after the next lock is disposable.
                if stop == len(FIELDS):
                    raise
                head = re.split(r"(?m)^(?:" + "|".join(FIELDS[stop:]) + r"):", body, maxsplit=1)[0]
                block = yaml.safe_load(head)
            # Flash can finish without language, even when it was the only open field.
            if needed == ("language",) and not body.strip():
                block = {}
            if not isinstance(block, dict):
                raise ValueError(f"Expected a YAML mapping for {', '.join(needed)}, got {type(block).__name__}.")
            missing = [name for name in needed if name != "language" and name not in block]
            if missing:
                received = ", ".join(map(str, block)) or "(none)"
                raise ValueError(f"Missing generated plan fields {', '.join(missing)}. Received keys {received}.")
            values.update(ordered({name: block[name] for name in needed if name in block}))
            sampled_until = stop
    return dump(values)
