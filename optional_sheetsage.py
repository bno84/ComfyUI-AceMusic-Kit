"""Resolve the optional SheetSage2 model only when transcription requests it."""

import folder_paths
from comfy_api.latest import io

from .model_files import missing_message, resolve


DEFAULT = "sheetsage2_bf16.safetensors"


class LoadSheetSage2Optional(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        files = folder_paths.get_filename_list("audio_encoders")
        return io.Schema(
            node_id="bno84.LoadSheetSage2Optional",
            display_name="Load SheetSage2 (optional)",
            category="audio/ACE Music",
            is_experimental=True,
            description="Connect to Advanced Planner. Only opening audio requires the encoder.",
            inputs=[io.Combo.Input("audio_encoder_name", options=sorted({DEFAULT, *files}), default=DEFAULT,
                                   display_name="audio_encoder_name", tooltip="The default is listed even when missing.")],
            outputs=[io.AudioEncoder.Output("audio_encoder", display_name="audio_encoder")],
        )

    @classmethod
    def validate_inputs(cls, audio_encoder_name):
        # A saved choice may be missing on a machine used only for planning.
        return True

    @classmethod
    def fingerprint_inputs(cls, audio_encoder_name):
        return resolve(audio_encoder_name, folder_paths.get_filename_list("audio_encoders"))

    @classmethod
    def execute(cls, audio_encoder_name):
        from comfy_extras.nodes_audio_encoder import AudioEncoderLoader

        found = cls.fingerprint_inputs(audio_encoder_name)
        if found is None:
            raise ValueError(missing_message("audio_encoders", audio_encoder_name, []))
        return AudioEncoderLoader.execute(found)
