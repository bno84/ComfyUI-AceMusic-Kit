"""Validate, select and describe grouped ABC without loading ComfyUI."""

import math
import re
from fractions import Fraction

from . import splice
from .history import tempo


def normalize_field(name, value):
    """Compare musical values while keeping their spelling in the score."""
    if name == "Q":
        if not value:
            return 120.0
        if re.fullmatch(r"(?:[1-9][0-9]*/[1-9][0-9]*\s*=\s*)?[0-9]+(?:\.[0-9]+)?", value):
            bpm = tempo(value)
            if bpm is not None and math.isfinite(bpm) and bpm > 0:
                return bpm
        raise ValueError(f"Unsupported tempo Q:{value}.")
    if name in ("M", "L"):
        if name == "M" and value in ("C", "C|"):
            return Fraction(1)
        if re.fullmatch(r"[1-9][0-9]*/[1-9][0-9]*", value):
            return Fraction(value)
        raise ValueError(f"Unsupported {name}:{value}.")
    match = re.fullmatch(r"([A-G])([#b]?)(m|min|minor|maj|major)?", value.strip())
    if not match:
        raise ValueError(f"Unsupported key K:{value}.")
    return match[1] + match[2] + ("m" if match[3] in ("m", "min", "minor") else "")


def suggested_note_unit(score):
    """Suggest a supported L: when all measured interior bars agree."""
    if score.notes:
        return None
    units = set()
    for bars in score.bars.values():
        for bar in bars[:-1]:
            if bar.text == "Z":
                continue
            duration = splice.bar_units(bar.text, Fraction(1))
            if duration is None or duration <= 0:
                return None
            units.add(normalize_field("M", bar.state["M"]) / duration)
    if len(units) == 1:
        unit = units.pop()
        if unit != splice.note_unit(score) and str(unit) in ("1/4", "1/8", "1/16", "1/32", "1/64"):
            return str(unit)
    return None


def validate_score(score):
    splice.matching_states(score)
    if not score.length:
        raise ValueError("The score has no bars.")
    if score.field("L") is not None:
        normalize_field("L", score.field("L"))
    for bar in score.bars[score.voices[0]]:
        for name in splice.STATE_FIELDS:
            normalize_field(name, bar.state[name])
    problems = splice.check(score)
    if problems:
        message = "\n".join(problems)
        if unit := suggested_note_unit(score):
            message += f"\nThe interior bars fit L:{unit} rather than L:{splice.note_unit(score)}."
        raise ValueError(message)
    return score


def select(abc, start=1, end=0):
    """Keep one-based inclusive bars. End zero selects through the final bar."""
    if type(start) is not int or type(end) is not int or start < 1 or end < 0:
        raise ValueError("Use a positive first bar and a nonnegative last bar.")
    if start == 1 and end == 0:
        return abc, []
    source = validate_score(splice.parse(abc))
    if start == 1 and end == source.length:
        return abc, []
    part, warnings = splice.cut(source, start - 1, end or source.length)
    return splice.write(part), warnings


GENERATED_BAR_LINE = re.compile(r"(?m)^(?![ \t]*(?:[A-Za-z]:|%))[^\n%]*\|")


def generated_bars(tail):
    """Keep the text through its last closed bar, including glued voice lines."""
    tail = splice.GLUED_FIELD.sub("|\n", tail.replace("\r\n", "\n"))
    # A token limit can cut inside a bar, section label or voice marker.
    # Match bar lines only in music, excluding fields and comments.
    bars = list(GENERATED_BAR_LINE.finditer(tail))
    return tail[:bars[-1].end()] + "\n" if bars else ""


def append_generated(prefix, tail, first_voice):
    """Keep a model tail through its last complete voice group."""
    generated = generated_bars(tail)
    parsed = splice.parse(prefix + generated)
    if len({len(voice) for voice in parsed.bars.values()}) != 1:
        # If the last group ends partway through its voices, drop the whole
        # group. The first voice marker identifies its beginning.
        markers = list(re.finditer(r"(?m)^[ \t]*V:[ \t]*" + re.escape(first_voice) + r"[ \t]*$", generated))
        if markers:
            generated = generated_bars(generated[:markers[-1].start()])
        parsed = splice.parse(prefix + generated)
    return prefix + generated, parsed


def analyze(abc):
    """Describe written meter, tempo and sections for the shared score dialect."""
    score = validate_score(splice.parse(abc))
    bars = score.bars[score.voices[0]]
    starts = sorted({0, *(index for index in score.labels if index < score.length)})
    sections = [
        dict(bar=start, bars=end - start, label=score.section_at(start))
        for start, end in zip(starts, [*starts[1:], score.length])
    ]
    bpm = normalize_field("Q", bars[0].state["Q"])
    diagnostics = []
    if not bars[0].state["Q"]:
        diagnostics.append("Q: is absent. The written duration estimate assumes 120 BPM.")
    # ACE Music Flash and YuE2 decode sampled audio tokens. ABC arithmetic
    # describes the notation and cannot establish the duration of that audio.
    written_seconds = sum(
        float(normalize_field("M", bar.state["M"])) * 240 / normalize_field("Q", bar.state["Q"])
        for bar in bars
    )
    return dict(bars=score.length, voices=list(score.voices), sections=sections, bpm=bpm,
                written_seconds=written_seconds, diagnostics=diagnostics)


def timeline(abc):
    """Section times follow the written tempo changes, including compound beats."""
    from .history import parse_score, summary
    parsed = parse_score(abc)
    data = summary(parsed)
    groups = data.pop("groups")
    index = 0
    for section in data["sections"]:
        stop = section["bar"] + section["bars"]
        section["seconds"] = 0
        while index < len(groups) and groups[index]["bar"] < stop:
            section["seconds"] += groups[index]["seconds"]
            index += 1
    data["voices"] = len(parsed["voices"]) or 1
    data["bpm"] = tempo(data["fields"].get("Q", "")) or 120
    return data


def preview(abc, start=1, end=0):
    """Keep the original range editable even when a proposed cut is invalid."""
    if not isinstance(abc, str) or not abc.strip():
        raise ValueError("Paste or open an ABC score.")
    # Bound expanded multibar rests before the splice parser materializes bars.
    if len(abc) > 500_000 or sum(int(n) for n in re.findall(r"Z(\d+)", abc)) > 50_000:
        raise ValueError("Score is too large for a live preview.")
    source = timeline(abc)
    if not source["bars"]:
        raise ValueError("No complete bars found in the reference.")
    try:
        selected, warnings = select(abc, start, end)
        return dict(source=source, selected=timeline(selected), warnings=warnings)
    except ValueError as exc:
        return dict(source=source, selected=None, warnings=[str(exc)])
