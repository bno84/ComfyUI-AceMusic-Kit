"""Plan before composing, or plan from an existing score."""

import re

from comfy_api.latest import io

from . import score, splice
from .comfy_fork import nodes_ace as planning, plan_fields


def sampling_inputs(stage):
    defaults = planning.SAMPLING_DEFAULTS[stage]
    label = "Plan" if stage == "plan" else "ABC"
    budget = planning.MAX_PLAN_TOKENS if stage == "plan" else planning.MAX_ABC_TOKENS
    return [
        io.Float.Input(f"{stage}_temperature", display_name=f"{label} temperature",
                       default=defaults.temperature, min=0.05, max=2, step=0.05, advanced=True),
        io.Float.Input(f"{stage}_top_p", display_name=f"{label} top p",
                       default=defaults.top_p, min=0.01, max=1, step=0.01, advanced=True),
        io.Int.Input(f"{stage}_top_k", display_name=f"{label} top k",
                     default=defaults.top_k, min=1, max=1000, advanced=True),
        io.Float.Input(f"{stage}_repetition_penalty", display_name=f"{label} repetition penalty",
                       default=defaults.repetition_penalty, min=1, max=2, step=0.005, advanced=True),
        io.Int.Input(f"{stage}_penalty_window", display_name=f"{label} repetition window",
                     default=defaults.penalty_window, min=0, max=100, advanced=True),
        io.Int.Input(f"max_{stage}_tokens", display_name=f"{label} token budget",
                     default=budget, min=1, max=budget, advanced=True,
                     tooltip="Maximum tokens per sampling call. Fixed fields can require additional calls." if stage == "plan"
                     else "Maximum tokens for the ABC score."),
        io.Int.Input(f"{stage}_loop_depth", display_name=f"{label} loop depth",
                     default=2, min=1, max=20, advanced=True),
    ]


def prompt_inputs():
    return [
        io.String.Input("caption", optional=True, force_input=True),
        io.String.Input("lyrics", optional=True, force_input=True),
        io.Float.Input("duration", default=30, min=0.08, max=600, step=0.04),
        io.Int.Input("seed", default=0, min=0, max=planning.MAX_SEED, control_after_generate=True),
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
            outputs=[io.String.Output("plan", display_name="Plan")],
        )

    @classmethod
    def execute(cls, clip, duration, seed, caption="", lyrics="", plan_loop_depth=2, **settings):
        return io.NodeOutput(planning.generate_plan(clip, caption, lyrics, duration, seed, plan_fields={}, loop_depth=plan_loop_depth, **settings))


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
    for name, value in dict(bpm=bpm, keyscale=keyscale.strip(), timesignature=timesignature,
                            language=language.strip()).items():
        if value:
            fields[name] = value
        elif properties == "locked":
            raise ValueError(f"Set {name} for locked properties.")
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
        inherit = "Zero or blank inherits the selected source. Set a value to override it in the plan."
        return io.Schema(
            node_id="bno84.AceMusicAdvancedPlanner", display_name="ACE Music Advanced Planner",
            is_experimental=True, category="audio/ACE Music",
            description="Compose ABC from a plan, or plan a cover from selected ABC or SheetSage2 audio.",
            inputs=[
                io.Clip.Input("clip", optional=True, lazy=True),
                io.Audio.Input("audio", optional=True, lazy=True),
                io.AudioEncoder.Input("audio_encoder", optional=True, lazy=True, display_name="SheetSage2"),
                *prompt_inputs(),
                io.Combo.Input("source", options=["generate", "reuse", "transcribe"], display_name="Score source"),
                io.String.Input("abc", default="", optional=True, lazy=True, multiline=True, dynamic_prompts=False,
                                display_name="Reference ABC"),
                io.Combo.Input("transcription_mode", options=["full", "melody"], display_name="Transcription"),
                io.Int.Input("start_bar", default=1, min=1, max=1000000, display_name="First reference bar"),
                io.Int.Input("end_bar", default=0, min=0, max=1000000, display_name="Last reference bar (0 = end)"),
                io.Combo.Input("duration_source", options=["input", "audio", "selected bars"], display_name="Duration source"),
                io.Combo.Input("properties", options=["generated", "reference", "locked"], display_name="Score properties",
                               tooltip="Locked requires tempo, key, language and beats per bar. Caption is independent."),
                io.Float.Input("bpm", default=0, min=0, max=1000, step=0.1, display_name="Tempo (BPM)", tooltip=inherit),
                io.String.Input("keyscale", default="", placeholder="F# minor", display_name="Key", tooltip=inherit),
                io.Int.Input("timesignature", default=0, min=0, max=64, display_name="Beats per bar", tooltip=inherit),
                io.String.Input("language", default="", placeholder="en or zxx", tooltip=inherit),
                io.Combo.Input("caption_mode", options=["generate", "reuse prompt", "custom"], display_name="Plan caption"),
                io.String.Input("plan_caption", default="", multiline=True, dynamic_prompts=False, display_name="Custom caption"),
                *sampling_inputs("abc"),
            ],
            outputs=[io.String.Output("abc", display_name="ABC"), io.String.Output("plan", display_name="Plan"),
                     io.Float.Output("duration", display_name="Duration"), io.String.Output("report", display_name="Report")],
        )

    @classmethod
    def check_lazy_status(cls, source, duration_source, caption_mode, properties, **inputs):
        needed = []
        if source == "reuse":
            needed.append("abc")
        if source == "transcribe" or duration_source == "audio":
            needed.append("audio")
        if source == "transcribe":
            needed.append("audio_encoder")
        pending = [name for name in needed if name in inputs and inputs[name] is None]
        if pending:
            return pending
        # A transcription is only available during execute. A reference can
        # lack any of the three header fields, requiring a model fallback.
        may_sample = caption_mode == "generate" or not inputs["language"].strip()
        if properties != "locked" and not may_sample:
            available = reference_fields(inputs["abc"]) if source == "reuse" and properties == "reference" and inputs.get("abc") else {}
            may_sample = any(not inputs[key] and key not in available for key in ("bpm", "keyscale", "timesignature"))
        if (source == "generate" or may_sample) and "clip" in inputs and inputs["clip"] is None:
            return ["clip"]
        return []

    @classmethod
    def execute(cls, source, duration, seed, properties, caption_mode, bpm, keyscale,
                timesignature, language, plan_caption, start_bar, end_bar, duration_source, transcription_mode,
                max_abc_tokens, caption="", lyrics="", clip=None, abc="", audio=None, audio_encoder=None,
                plan_loop_depth=2, abc_loop_depth=2, max_plan_tokens=planning.MAX_PLAN_TOKENS, **settings):
        notes = []
        if source == "transcribe":
            if audio is None or audio_encoder is None:
                raise ValueError("Connect audio and a SheetSage2 audio encoder to transcribe.")
            scores = audio_encoder.generate_abc(audio["waveform"], audio["sample_rate"],
                                                melody_only=transcription_mode == "melody")
            if len(scores) != 1:
                raise ValueError("Transcribe one reference recording at a time.")
            abc = scores[0]
        if source == "generate":
            abc = ""
        elif source in ("reuse", "transcribe"):
            if not abc or not abc.strip():
                raise ValueError("A reference score is required.")
            abc, notes = score.select(abc, start_bar, end_bar)
        else:
            raise ValueError("Unknown score source.")

        if duration_source == "audio":
            if audio is None:
                raise ValueError("Connect audio to use its duration.")
            duration = audio["waveform"].shape[-1] / audio["sample_rate"]
        elif duration_source == "selected bars":
            if not abc:
                raise ValueError("Select a reference to use its written duration.")
            duration = score.analyze(abc)["written_seconds"]
        elif duration_source != "input":
            raise ValueError("Unknown duration source.")
        duration = plan_fields.normalize("duration", duration)
        fields = resolve_fields(properties, abc, caption_mode, caption, plan_caption, bpm, keyscale, timesignature, language)
        fields["duration"] = duration
        if len(fields) == len(plan_fields.FIELDS):
            plan = plan_fields.dump(fields)
        else:
            if clip is None:
                raise ValueError("Connect ACE Music Flash CLIP to generate missing plan fields.")
            plan = planning.generate_plan(clip, caption, lyrics, duration, seed, plan_fields=fields,
                                          max_plan_tokens=max_plan_tokens, loop_depth=plan_loop_depth, **settings)
        if source == "generate":
            abc, _ = planning.generate_abc(clip, caption, lyrics, duration, seed, max_abc_tokens, plan,
                                           loop_depth=abc_loop_depth, **settings)
            if not abc.strip():
                raise ValueError("ACE Music Flash returned an empty score.")
        notes.append(f"Score: {source}. Properties: {properties}. Plan caption: {caption_mode}.")
        notes.append(f"Duration: {duration:g} s ({duration_source}).")
        if source != "generate":
            reference = reference_fields(abc)
            for name, value in reference.items():
                if name in fields and fields[name] != value:
                    notes.append(f"Plan {name} overrides {value} with {fields[name]}. ABC is unchanged.")
        try:
            facts = score.analyze(abc)
        except ValueError as exc:
            notes.append(f"Score analysis unavailable. {exc}")
        else:
            notes.append(f"{facts['bars']} bars, {facts['written_seconds']:.1f} s at written bar lengths.")
            notes.extend(facts["diagnostics"])
        return io.NodeOutput(abc, plan, float(duration), "\n".join(notes), ui={"planner_abc": [abc]})
