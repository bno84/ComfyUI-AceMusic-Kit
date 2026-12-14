"""ACE Music Flash score generation and offline ABC selection."""

from comfy_api.latest import io

from . import score
from .comfy_fork import nodes_ace as planning


class AceMusicAdvancedScore(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="bno84.AceMusicAdvancedScore",
            display_name="ACE Music Advanced Score",
            is_experimental=True,
            category="audio/ACE Music",
            description="Generate fresh ABC and a YAML plan, or reuse supplied ABC. Select a bar range in supported scores.",
            inputs=[
                io.Combo.Input("source", options=["generate", "reuse"], default="generate"),
                io.String.Input("caption", default="", multiline=True, dynamic_prompts=False),
                io.String.Input("lyrics", default="", multiline=True, dynamic_prompts=False),
                io.Float.Input("duration", default=30, min=0.08, max=600, step=0.04),
                io.Int.Input("seed", default=0, min=0, max=planning.MAX_SEED, control_after_generate=True),
                io.Clip.Input("clip", optional=True, lazy=True),
                io.String.Input("abc", default="", multiline=True, optional=True, dynamic_prompts=False),
                io.String.Input("plan", default="", multiline=True, optional=True, dynamic_prompts=False,
                                tooltip="Optional ACE YAML plan. In reuse mode it passes through unchanged."),
                io.Int.Input("start_bar", default=1, min=1, max=1000000, display_name="First bar"),
                io.Int.Input("end_bar", default=0, min=0, max=1000000, display_name="Last bar (0 = end)"),
                io.Int.Input("max_abc_tokens", default=planning.MAX_ABC_TOKENS, min=1,
                             max=planning.MAX_ABC_TOKENS, advanced=True),
            ],
            outputs=[
                io.String.Output("abc", display_name="ABC"),
                io.String.Output("plan", display_name="Plan"),
                io.String.Output("report", display_name="Score report"),
            ],
        )

    @classmethod
    def check_lazy_status(cls, source, clip=None, **inputs):
        return ["clip"] if source == "generate" and clip is None else []

    @classmethod
    def execute(cls, source, caption, lyrics, duration, seed, clip=None, abc="", plan="",
                start_bar=1, end_bar=0, max_abc_tokens=planning.MAX_ABC_TOKENS):
        if source == "generate":
            abc, plan = planning.generate_abc(clip, caption, lyrics, duration, seed, max_abc_tokens, plan)
        elif source == "reuse":
            if not abc.strip():
                raise ValueError("Paste or connect ABC to reuse a score.")
        else:
            raise ValueError("Score source must be generate or reuse.")

        abc, warnings = score.select(abc, start_bar, end_bar)
        if not abc.strip():
            warnings.append("ACE Music Flash returned an empty score.")
        else:
            try:
                facts = score.analyze(abc)
            except ValueError as error:
                warnings.append(f"Score analysis unavailable. {error}")
            else:
                warnings.append(f"{facts['bars']} bars, {facts['written_seconds']:.1f} s at written bar lengths")
                warnings.extend(facts["diagnostics"])
        return io.NodeOutput(abc, plan, "\n".join(warnings))


SCORE_NODES = [AceMusicAdvancedScore]
