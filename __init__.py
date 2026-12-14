"""ComfyUI helpers for ACE Music V1 Flash."""

from comfy_api.latest import ComfyExtension, io

from .bundle import SaveAceMusicBundle
from .embed_song import EmbedAceMusicKitSong
from .optional_sheetsage import AceMusicOptionalSheetSage2
from .plan_score import AceMusicGeneratePlan, AceMusicAdvancedPlanner
from .song_history import AceMusicSongHistory

WEB_DIRECTORY = "./web"


class AceMusicPrompt(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="bno84.AceMusicPrompt",
            display_name="ACE Music Caption + Lyrics",
            is_experimental=True,
            category="audio/ACE Music",
            description="Share the same caption and lyrics across ABC planning and text encoding.",
            inputs=[
                io.String.Input("caption", multiline=True, default="", dynamic_prompts=False),
                io.String.Input("lyrics", multiline=True, default="", dynamic_prompts=False),
            ],
            outputs=[
                io.String.Output("caption", display_name="Caption"),
                io.String.Output("lyrics", display_name="Lyrics"),
            ],
        )

    @classmethod
    def execute(cls, caption, lyrics):
        return io.NodeOutput(caption, lyrics)


class AceMusicKitExtension(ComfyExtension):
    async def get_node_list(self):
        return [AceMusicPrompt, AceMusicGeneratePlan, AceMusicAdvancedPlanner, AceMusicOptionalSheetSage2,
                SaveAceMusicBundle, EmbedAceMusicKitSong, AceMusicSongHistory]


async def comfy_entrypoint():
    return AceMusicKitExtension()
