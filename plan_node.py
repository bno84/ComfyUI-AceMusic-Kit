"""Generate a standalone ACE Music plan or pass through supplied YAML."""

import yaml
from comfy_api.latest import io

from .comfy_fork import nodes_ace as planning


class AceMusicGeneratePlanLegacy(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        defaults = planning.SAMPLING_DEFAULTS["plan"]
        return io.Schema(
            node_id="bno84.AceMusicGeneratePlanLegacy",
            display_name="ACE Music Generate Plan (legacy)",
            is_deprecated=True,
            category="audio/ACE Music",
            description="Generate YAML without ABC, or pass through an existing plan unchanged.",
            inputs=[
                io.Clip.Input("clip", optional=True, lazy=True),
                io.String.Input("lyrics", optional=True, force_input=True, lazy=True),
                io.String.Input("caption", optional=True, force_input=True, lazy=True),
                io.Combo.Input("plan_mode", display_name="Plan mode", options=["generate", "use supplied plan"]),
                io.Float.Input("duration", lazy=True, default=30, min=0.08, max=600, step=0.04),
                io.Int.Input("seed", lazy=True, default=0, min=0, max=planning.MAX_SEED, control_after_generate=True),
                io.Float.Input("plan_temperature", lazy=True, default=defaults.temperature, min=0.05, max=2, step=0.05),
                io.Int.Input("plan_top_k", lazy=True, default=defaults.top_k, min=1, max=1000),
                io.Float.Input("plan_top_p", lazy=True, default=defaults.top_p, min=0.01, max=1, step=0.01),
                io.Float.Input("plan_repetition_penalty", lazy=True, default=defaults.repetition_penalty,
                               min=1, max=2, step=0.005),
                io.Int.Input("plan_penalty_window", lazy=True, default=defaults.penalty_window, min=0, max=100,
                             tooltip="Recent tokens checked for repetition. Zero disables the penalty."),
                io.Int.Input("loop_depth", lazy=True, default=2, min=1, max=20),
                io.String.Input("plan", default="", multiline=True, dynamic_prompts=False, lazy=True,
                                optional=True, placeholder="Paste or connect a YAML plan"),
            ],
            outputs=[io.String.Output("plan", display_name="Plan")],
        )

    @classmethod
    def check_lazy_status(cls, plan_mode, **inputs):
        # Only linked, unevaluated inputs arrive as None. Leave the other branch idle.
        supplied = plan_mode == "use supplied plan"
        return [name for name, value in inputs.items() if value is None and (name == "plan") == supplied]

    @classmethod
    def execute(cls, plan_mode, clip=None, caption="", lyrics="", plan="", **settings):
        if plan_mode == "generate":
            if clip is None:
                raise ValueError("Connect an ACE Music Flash CLIP to generate a plan.")
            return io.NodeOutput(planning.generate_plan(clip, caption, lyrics, **settings))
        if plan_mode != "use supplied plan":
            raise ValueError("Unknown ACE Music plan mode.")
        body = plan.strip().removeprefix("<think>").removesuffix("</think>").strip()
        try:
            mapping = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid ACE Music YAML plan. {exc}") from exc
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("Paste or connect a nonempty YAML mapping as the ACE Music plan.")
        return io.NodeOutput(plan)
