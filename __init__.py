"""ComfyUI helpers for ACE Music V1 Flash."""

from comfy_api.latest import ComfyExtension

from .bundle import SaveAceMusicFlacAbcPlan
from .embed_song import EmbedAceMusicKitSong
from .optional_sheetsage import LoadSheetSage2Optional
from .plan_score import AceMusicGeneratePlan, AceMusicAdvancedPlanner
from .song_history import AceMusicSongHistory

WEB_DIRECTORY = "./web"


class AceMusicKitExtension(ComfyExtension):
    async def get_node_list(self):
        return [AceMusicGeneratePlan, AceMusicAdvancedPlanner, LoadSheetSage2Optional,
                SaveAceMusicFlacAbcPlan, EmbedAceMusicKitSong, AceMusicSongHistory]


async def comfy_entrypoint():
    return AceMusicKitExtension()
