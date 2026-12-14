"""Generate a standalone ACE Music plan or pass through supplied YAML."""

import yaml
from comfy_api.latest import io

from .comfy_fork import nodes_ace as planning


class AceMusicAdvancedPlan(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        defaults = planning.SAMPLING_DEFAULTS["plan"]
        return io.Schema(
            node_id="bno84.AceMusicAdvancedPlan",
            display_name="ACE Music Advanced Plan",
            category="audio/ACE Music",
            description="Generate YAML without ABC, or pass through an existing plan unchanged.",
            inputs=[
                io.DynamicCombo.Input("plan_mode", display_name="Plan mode", options=[
                    io.DynamicCombo.Option("generate", [
                        io.Clip.Input("clip"),
                        io.String.Input("caption", default="", multiline=True, dynamic_prompts=False),
                        io.String.Input("lyrics", default="", multiline=True, dynamic_prompts=False),
                        io.Float.Input("duration", default=30, min=0.08, max=600, step=0.04),
                        io.Int.Input("seed", default=0, min=0, max=planning.MAX_SEED, control_after_generate=True),
                        io.Float.Input("plan_temperature", default=defaults.temperature, min=0.05, max=2, step=0.05),
                        io.Int.Input("plan_top_k", default=defaults.top_k, min=1, max=1000),
                        io.Float.Input("plan_top_p", default=defaults.top_p, min=0.01, max=1, step=0.01),
                        io.Float.Input("plan_repetition_penalty", default=defaults.repetition_penalty,
                                       min=1, max=2, step=0.005),
                        io.Int.Input("plan_penalty_window", default=defaults.penalty_window, min=0, max=100,
                                     tooltip="Recent tokens checked for repetition. Zero disables the penalty."),
                        io.Int.Input("loop_depth", default=2, min=1, max=20),
                    ]),
                    io.DynamicCombo.Option("use supplied plan", [
                        io.String.Input("plan", default="", multiline=True, dynamic_prompts=False,
                                        placeholder="Paste or connect a YAML plan"),
                    ]),
                ]),
            ],
            outputs=[io.String.Output("plan", display_name="Plan")],
        )

    @classmethod
    def execute(cls, plan_mode):
        inputs = dict(plan_mode)
        mode = inputs.pop("plan_mode")
        if mode == "generate":
            return io.NodeOutput(planning.generate_plan(**inputs))
        if mode != "use supplied plan":
            raise ValueError("Unknown ACE Music plan mode.")
        plan = inputs.get("plan", "")
        body = plan.strip().removeprefix("<think>").removesuffix("</think>").strip()
        try:
            mapping = yaml.safe_load(body)
        except yaml.YAMLError as exc:
            raise ValueError(f"Invalid ACE Music YAML plan. {exc}") from exc
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("Paste or connect a nonempty YAML mapping as the ACE Music plan.")
        return io.NodeOutput(plan)
