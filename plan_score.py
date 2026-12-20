"""Plan before composing, or plan from an existing score."""

import re

import yaml

from comfy_api.latest import io

from . import score, splice
from .comfy_fork import nodes_ace as planning, plan_fields


# Flash DiT training languages from ACE-Music/ACE-Music-V1-Flash,
# acemusic/lm/conditions.py. The instrumental marker is separate.
VOCAL_LANGUAGES = """af ar az bg bn ca cs da de el en es fa fi fr he hi hr hu id is it ja kk ko
la lt lv ms nb nl pa pl pt ro ru sk sr sv sw ta te th tl tr uk ur vi zh zu""".split()
LANGUAGE_NAMES = {
    "af": "Afrikaans",
    "ar": "Arabic",
    "az": "Azerbaijani",
    "bg": "Bulgarian",
    "bn": "Bengali",
    "ca": "Catalan",
    "cs": "Czech",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "es": "Spanish",
    "fa": "Persian",
    "fi": "Finnish",
    "fr": "French",
    "he": "Hebrew",
    "hi": "Hindi",
    "hr": "Croatian",
    "hu": "Hungarian",
    "id": "Indonesian",
    "is": "Icelandic",
    "it": "Italian",
    "ja": "Japanese",
    "kk": "Kazakh",
    "ko": "Korean",
    "la": "Latin",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "ms": "Malay",
    "nb": "Norwegian Bokmål",
    "nl": "Dutch",
    "pa": "Punjabi",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sk": "Slovak",
    "sr": "Serbian",
    "sv": "Swedish",
    "sw": "Swahili",
    "ta": "Tamil",
    "te": "Telugu",
    "th": "Thai",
    "tl": "Tagalog",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "vi": "Vietnamese",
    "zh": "Chinese",
    "zu": "Zulu",
}
# Combo labels, in display order. Values map back to plan codes.
LANGUAGE_CHOICES = {"Auto": "auto", "Instrumental": "zxx",
                    **{f"{name} ({code})": code for code, name in sorted(LANGUAGE_NAMES.items(), key=lambda item: item[1])}}


def sampling_inputs(stage):
    defaults = planning.SAMPLING_DEFAULTS[stage]
    budget = planning.MAX_PLAN_TOKENS if stage == "plan" else planning.MAX_ABC_TOKENS
    return [
        io.Float.Input(f"{stage}_temperature", display_name=f"{stage}_temperature",
                       default=defaults.temperature, min=0.05, max=2, step=0.05, advanced=True),
        io.Float.Input(f"{stage}_top_p", display_name=f"{stage}_top_p",
                       default=defaults.top_p, min=0.01, max=1, step=0.01, advanced=True),
        io.Int.Input(f"{stage}_top_k", display_name=f"{stage}_top_k",
                     default=defaults.top_k, min=1, max=1000, advanced=True),
        io.Float.Input(f"{stage}_repetition_penalty", display_name=f"{stage}_repetition_penalty",
                       default=defaults.repetition_penalty, min=1, max=2, step=0.005, advanced=True),
        io.Int.Input(f"{stage}_penalty_window", display_name=f"{stage}_penalty_window",
                     default=defaults.penalty_window, min=0, max=100, advanced=True),
        io.Int.Input(f"max_{stage}_tokens", display_name=f"max_{stage}_tokens",
                     default=4096 if stage == "abc" else budget, min=1, max=budget, advanced=True,
                     tooltip="Maximum tokens per plan sampling attempt." if stage == "plan"
                     else "Maximum tokens for the ABC score."),
        io.Int.Input(f"{stage}_loop_depth", display_name=f"{stage}_loop_depth",
                     default=2, min=1, max=20, advanced=True),
    ]


def prompt_inputs():
    return [
        io.String.Input("caption", optional=True, force_input=True),
        io.String.Input("lyrics", optional=True, force_input=True),
        io.Float.Input("duration", force_input=True, min=0.08, max=600, step=0.04),
        io.Int.Input("seed", force_input=True, min=0, max=planning.MAX_SEED),
        *sampling_inputs("plan"),
    ]


class AceMusicGeneratePlan(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="bno84.AceMusicGeneratePlan", display_name="ACE Music Generate Plan",
            is_experimental=True, category="audio/ACE Music",
            description="Generate the six plan fields without composing a score.",
            inputs=[io.Clip.Input("clip"), *prompt_inputs()],
            outputs=[io.String.Output("plan", display_name="plan")],
        )

    @classmethod
    def execute(cls, clip, duration, seed, caption="", lyrics="", plan_loop_depth=2, **settings):
        return io.NodeOutput(planning.generate_plan(clip, caption, lyrics, duration, seed, plan_fields={}, loop_depth=plan_loop_depth, **settings))


def with_locked_tempo(abc, bpm):
    """Set quarter notes per minute in the header, leaving the music intact."""
    lines = abc.splitlines(keepends=True)
    tempo = f"Q:1/4={bpm:g}"
    for index, line in enumerate(lines):
        if line.startswith("Q:"):
            lines[index] = tempo + line[len(line.rstrip("\r\n")):]
            break
        if line.startswith("K:"):
            lines.insert(index, tempo + ("\r\n" if line.endswith("\r\n") else "\n"))
            break
    return "".join(lines)


def reference_fields(abc):
    """Use the state at the first selected bar, including changes inside a voice."""
    try:
        parsed = splice.parse(abc)
        state = parsed.bars[parsed.voices[0]][0].state if parsed.length else {}
    except splice.ScoreError:
        # Simple single-staff ABC has no V: declarations.
        state = {}
        for line in abc.splitlines():
            if line.startswith(("M:", "Q:", "K:")):
                state[line[0]] = line[2:].strip()
                if line.startswith("K:"):
                    break
    fields = {}
    if state.get("Q"):
        try:
            fields["bpm"] = score.normalize_field("Q", state["Q"])
        except ValueError:
            pass
    meter = state.get("M", "")
    if meter in ("C", "C|"):
        fields["timesignature"] = 4 if meter == "C" else 2
    elif re.fullmatch(r"[1-9]\d*/[1-9]\d*", meter):
        fields["timesignature"] = int(meter.split("/")[0])
    key = re.fullmatch(r"([A-G])([#b♭]?)(?:\s*(m|min|minor|maj|major))?", state.get("K", ""))
    if key:
        root = key[1] + key[2].replace("b", "♭")
        fields["keyscale"] = root + (" minor" if key[3] in ("m", "min", "minor") else " major")
    return fields


def resolve_fields(properties, abc, caption_mode, caption, plan_caption, bpm, keyscale, timesignature, language):
    fields = {}
    if properties == "reference":
        if not abc:
            raise ValueError("Reference properties require ABC or transcribed audio.")
        fields.update(reference_fields(abc))
    elif properties not in ("generated", "locked"):
        raise ValueError("Unknown score properties mode.")
    if properties == "locked":
        fields.update(bpm=bpm, keyscale=keyscale.strip(), timesignature=timesignature)
        if abc:
            reference = reference_fields(abc)
            for name in ("keyscale", "timesignature"):
                if not reference.get(name):
                    raise ValueError(f"Locked properties require a reference with a usable {name}.")
                fields[name] = reference[name]
        for name in ("bpm", "keyscale", "timesignature"):
            if not fields[name]:
                raise ValueError(f"Set {name} for locked properties.")
    language = LANGUAGE_CHOICES.get(language, language)
    if language not in ("auto", ""):
        if language != "zxx" and language not in VOCAL_LANGUAGES:
            raise ValueError("Choose a supported vocal language, zxx or auto.")
        fields["language"] = language
    if caption_mode == "reuse prompt":
        fields["caption"] = caption
    elif caption_mode == "custom":
        fields["caption"] = plan_caption
    elif caption_mode != "generate":
        raise ValueError("Unknown plan caption mode.")
    return plan_fields.ordered(fields)


class AceMusicAdvancedPlanner(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        inherit = "Used when locked. Reused ABC supplies its own key and beats per bar."
        return io.Schema(
            node_id="bno84.AceMusicAdvancedPlanner", display_name="ACE Music Advanced Planner",
            is_experimental=True, category="audio/ACE Music",
            description="Compose ABC or reuse a score. Open an audio file to transcribe it into editable ABC.",
            inputs=[
                io.Clip.Input("clip", optional=True, lazy=True),
                io.AudioEncoder.Input("audio_encoder", optional=True, lazy=True, display_name="audio_encoder",
                                      tooltip="Used only when opening an audio file in the reference editor."),
                io.Combo.Input("duration_mode", display_name="duration_mode", options=["soft maximum", "target"],
                               default="soft maximum", tooltip="Soft maximum keeps shorter predictions. Target sets the plan to the requested seconds. ABC timing may vary."),
                *prompt_inputs(),
                io.Boolean.Input("source", default=False, display_name="use_reference"),
                io.String.Input("abc", default="", optional=True, lazy=True, multiline=True, dynamic_prompts=False,
                                display_name="reference_abc"),
                io.Int.Input("start_bar", default=1, min=1, max=1000000, display_name="start_bar"),
                io.Int.Input("end_bar", default=0, min=0, max=1000000, display_name="end_bar", tooltip="Zero selects through the final bar."),
                io.Combo.Input("properties", options=["generated", "reference", "locked"], display_name="score_properties",
                               tooltip="Locked uses manual tempo. With reused ABC, key and meter follow the selection."),
                io.Float.Input("bpm", default=120, min=0.1, max=1000, step=0.1, display_name="bpm", tooltip=inherit),
                io.String.Input("keyscale", default="", placeholder="F# minor", display_name="keyscale", tooltip=inherit),
                io.Int.Input("timesignature", default=4, min=1, max=64, display_name="beats_per_bar", tooltip=inherit),
                io.Combo.Input("language", options=list(LANGUAGE_CHOICES), default="Auto",
                               display_name="language", tooltip="Auto lets Flash plan the language. Instrumental writes zxx."),
                io.Combo.Input("caption_mode", options=["generate", "reuse prompt", "custom"], display_name="caption_mode"),
                io.String.Input("plan_caption", default="", multiline=True, dynamic_prompts=False, display_name="plan_caption"),
                *sampling_inputs("abc"),
                io.Boolean.Input("opening_generate", default=False, display_name="generate_opening", optional=True,
                                 tooltip="Generate ABC before the selected reference bars."),
                io.Int.Input("opening_bars", default=8, min=1, max=128, display_name="opening_bars", optional=True),
                io.Boolean.Input("continue_generate", default=True, display_name="generate_continuation", optional=True,
                                 tooltip="Always on for a new score. With a reference, turn off to end at the last selected bar."),
            ],
            outputs=[io.String.Output("abc", display_name="abc"), io.String.Output("plan", display_name="plan"),
                     io.String.Output("report", display_name="report"), io.Float.Output("plan_duration", display_name="plan_duration")],
        )

    @classmethod
    def check_lazy_status(cls, source, caption_mode, properties, opening_generate=False, continue_generate=False, **inputs):
        # The file picker queues SheetSage2 separately. Never load its encoder here.
        if source is True and "abc" in inputs and inputs["abc"] is None:
            return ["abc"]
        may_sample = inputs.get("duration_mode", "soft maximum") == "soft maximum" or properties == "generated" or caption_mode == "generate" or LANGUAGE_CHOICES.get(inputs["language"], inputs["language"]) in ("auto", "")
        may_sample = may_sample or (source is True and (opening_generate or continue_generate))
        if properties == "reference" and not may_sample:
            try:
                selected, _ = score.select(inputs.get("abc") or "", inputs.get("start_bar", 1), inputs.get("end_bar", 0))
            except ValueError:
                return []  # Execution reports the invalid selection without loading CLIP.
            available = reference_fields(selected)
            may_sample = any(key not in available for key in ("bpm", "keyscale", "timesignature"))
        if (source is False or may_sample) and "clip" in inputs and inputs["clip"] is None:
            return ["clip"]
        return []

    @classmethod
    def execute(cls, source, duration, seed, properties, caption_mode, bpm, keyscale,
                timesignature, language, plan_caption, start_bar, end_bar,
                max_abc_tokens, caption="", lyrics="", clip=None, abc="", audio_encoder=None,
                plan_loop_depth=2, abc_loop_depth=2, max_plan_tokens=planning.MAX_PLAN_TOKENS,
                opening_generate=False, opening_bars=8, continue_generate=False, duration_mode="soft maximum", **settings):
        notes = []
        reference = {}
        anchor = None
        if source is False:
            abc = ""
        elif source is True:
            if not abc or not abc.strip():
                raise ValueError("A reference score is required.")
            abc, notes = score.select(abc, start_bar, end_bar)
            reference = reference_fields(abc)
            if properties == "locked":
                abc = with_locked_tempo(abc, bpm)
            if opening_generate or continue_generate:
                if clip is None:
                    raise ValueError("Connect ACE Music Flash CLIP to generate an opening or continuation.")
                if opening_generate and (type(opening_bars) is not int or not 1 <= opening_bars <= 128):
                    raise ValueError("Choose between 1 and 128 opening bars.")
                anchor = score.validate_score(splice.parse(abc))
        else:
            raise ValueError("Unknown score source.")

        duration = plan_fields.normalize("duration", duration)
        fields = resolve_fields(properties, abc, caption_mode, caption, plan_caption, bpm, keyscale, timesignature, language)
        if duration_mode == "target":
            fields["duration"] = duration
        elif duration_mode != "soft maximum":
            raise ValueError("Choose soft maximum or target for duration.")
        if len(fields) == len(plan_fields.FIELDS):
            plan = plan_fields.dump(fields)
        else:
            if clip is None:
                raise ValueError("Connect ACE Music Flash CLIP to generate missing plan fields.")
            plan = planning.generate_plan(clip, caption, lyrics, duration, seed, plan_fields=fields,
                                          max_plan_tokens=max_plan_tokens, loop_depth=plan_loop_depth, **settings)
        if duration_mode == "soft maximum":
            values = yaml.safe_load(plan)
            duration = min(duration, values["duration"])
            plan = plan_fields.dump(dict(values, duration=duration))
        if source is False:
            abc, _ = planning.generate_abc(clip, caption, lyrics, duration, seed, max_abc_tokens, plan,
                                           loop_depth=abc_loop_depth, **settings)
            if not abc.strip():
                raise ValueError("ACE Music Flash returned an empty score.")
            if properties == "locked":
                abc = with_locked_tempo(abc, bpm)
        elif anchor is not None:
            def sample(prefix, stage_seed):
                return planning.generate_abc(clip, caption, lyrics, duration, stage_seed, max_abc_tokens, plan,
                                             prefix=prefix, loop_depth=abc_loop_depth, **settings)[0]

            offset = 0
            first = anchor.voices[0]
            if opening_generate:
                state = anchor.bars[first][0].state
                header = "\n".join(splice.header_lines(anchor, state)) + "\n"
                try:
                    generated = splice.parse(header + score.generated_bars(sample(header, seed)))
                    available = min(map(len, generated.bars.values()))
                    if available < opening_bars:
                        raise ValueError(f"Only {available} complete bars for {opening_bars} requested.")
                    diagnostics = [note for note in generated.notes if "different bar counts" not in note]
                    for bars in generated.bars.values():
                        del bars[opening_bars:]
                    opening, _ = splice.cut(generated, 0, opening_bars)
                    opening.notes = diagnostics
                    # The next generated bar was discarded. Its tie target
                    # cannot be assumed to exist in the independent reference.
                    for voice, bars in opening.bars.items():
                        if bars[-1].ties_out:
                            bars[-1].text = bars[-1].text.rstrip()[:-1]
                            notes.append(f"{voice}: removed a tie at the opening cut.")
                    score.validate_score(opening)
                    joined, join_warnings = splice.join(opening, anchor)
                    abc = splice.write(score.validate_score(joined))
                except ValueError as exc:
                    raise ValueError(f"Cannot generate opening. {exc}") from exc
                notes.extend(join_warnings)
                notes.append(f"Opening: {opening_bars} bars.")
                offset = opening_bars
            boundary = offset + anchor.length
            if continue_generate:
                prefix = abc if abc.endswith("\n") else abc + "\n"
                try:
                    extended, continued = score.append_generated(prefix, sample(prefix, (seed + 1) & planning.MAX_SEED), first)
                    score.validate_score(continued)
                except ValueError as exc:
                    raise ValueError(f"Cannot generate continuation. {exc}") from exc
                count = continued.length - boundary
                notes.append(f"Continuation: {count} bars." if count else "Continuation: no complete bars were generated.")
                if count:
                    abc = extended
        notes.append(f"Score: {'reuse' if source else 'generate'}. Properties: {properties}. Plan caption: {caption_mode}.")
        notes.append(f"Plan duration: {duration:g} s ({duration_mode}).")
        if source:
            for name, value in reference.items():
                if name in fields and fields[name] != value:
                    notes.append(f"Plan {name} overrides the reference value {value} with {fields[name]}.")
        try:
            facts = score.analyze(abc)
        except ValueError as exc:
            notes.append(f"Score analysis unavailable. {exc}")
        else:
            notes.append(f"{facts['bars']} bars, {facts['written_seconds']:.1f} s at written bar lengths.")
            notes.extend(facts["diagnostics"])
        return io.NodeOutput(abc, plan, "\n".join(notes), float(duration))
