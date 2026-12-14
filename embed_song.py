"""Store ACE Music Flash or YuE2 song settings in a downstream workflow."""

import asyncio
import struct

import folder_paths
from aiohttp import web
from comfy_api.latest import io
from comfy_extras.nodes_audio import LoadAudio
from server import PromptServer

from .history import (embedded_abc, embedded_plan, embedded_prompt, first_seed, flac_info,
                      flac_within, lyrics_caption, parse_score, player_info, score_label, summary, tempo)


def song_data(audio):
    name, base = folder_paths.annotated_filepath(audio)
    path = flac_within(base or folder_paths.get_input_directory(), name)
    _, tags = flac_info(path)
    abc, plan = embedded_abc(tags) or "", embedded_plan(tags)
    if not abc and not plan:
        raise ValueError(f"{path.name} has no embedded ABC score or YAML plan.")
    try:
        label = score_label(abc) if abc else "YAML plan only"
    except (ValueError, KeyError, TypeError, ArithmeticError):
        label = ""
    return dict(prompt=tags.get("prompt", ""), workflow=tags.get("workflow", ""),
                abc=abc, plan=plan, label=label)


if getattr(PromptServer, "instance", None) is not None:
    @PromptServer.instance.routes.get("/acemusic-kit/song-data")
    async def get_song_data(request):
        try:
            return web.json_response(await asyncio.to_thread(song_data, request.query.get("audio", "")))
        except (OSError, ValueError, struct.error) as error:
            return web.json_response({"error": str(error)}, status=400)


class EmbedAceMusicKitSong(io.ComfyNode):
    """Store the metadata of an ACE Music or YuE2-Kit FLAC in the graph.

    Choosing the FLAC copies them into the node, so a workflow that embeds
    itself, such as a video's, carries the song's settings too. The outputs
    are read from the stored copies; only the audio is read from the file.
    """

    @classmethod
    def define_schema(cls):
        stored = dict(multiline=True, default="", dynamic_prompts=False)
        return io.Schema(
            node_id="bno84.EmbedAceMusicKitSong",
            display_name="Embed ACE Music Kit song",
            is_experimental=True,
            category="audio/ACE Music",
            description="Choose an ACE Music or YuE2-Kit FLAC to store its prompt, "
                        "workflow, score and YAML plan. Outputs the audio and song settings.",
            inputs=[
                # Load Audio's own choice and upload: the FLAC can come from anywhere.
                LoadAudio.define_schema().inputs[0],
                io.String.Input("song_prompt", **stored, tooltip="The FLAC's embedded prompt, stored when the FLAC is chosen."),
                io.String.Input("song_workflow", **stored, tooltip="The FLAC's embedded workflow, stored when the FLAC is chosen."),
                io.String.Input("song_abc", **stored, tooltip="The FLAC's embedded score, stored when the FLAC is chosen."),
                io.String.Input("song_plan", **stored, tooltip="The exact YAML plan from the FLAC, if present."),
            ],
            outputs=[
                io.Audio.Output("audio"),
                io.String.Output("abc"),
                io.Float.Output("abc_seconds", tooltip="Nominal score duration from its tempo and meter."),
                io.Int.Output("bars"),
                io.Float.Output("tempo", tooltip="Quarter notes per minute, from the score's Q: field; 0 when absent."),
                io.String.Output("meter"),
                io.String.Output("key"),
                io.String.Output("lyrics", tooltip="The lyrics the song used: the Instrumental pair for an instrumental song."),
                io.String.Output("caption"),
                io.Boolean.Output("instrumental"),
                io.Int.Output("seed", tooltip="The seed typed in where the song started, not a derived one; 0 when absent."),
                io.String.Output("title", tooltip="FLAC title typed into the song's save node."),
                io.String.Output("artist", tooltip="FLAC artist typed into the song's save node."),
                io.String.Output("plan", tooltip="ACE Music Flash YAML plan, empty for YuE2 scores."),
            ],
        )

    @classmethod
    def validate_inputs(cls, audio, song_abc, song_plan, **kwargs):
        if not (song_abc.strip() or song_plan.strip()):
            return "Choose a kit FLAC to store its score or plan."
        return LoadAudio.validate_inputs(audio)

    @classmethod
    def fingerprint_inputs(cls, audio, **kwargs):
        return LoadAudio.fingerprint_inputs(audio)

    @classmethod
    def execute(cls, audio, song_prompt, song_workflow, song_abc, song_plan):
        data = song_data(audio)
        if (song_prompt, song_workflow, song_abc, song_plan) != (
                data["prompt"], data["workflow"], data["abc"], data["plan"]):
            raise ValueError(f"The stored data differs from {audio}. Choose the FLAC again to refresh it.")
        prompt = embedded_prompt({"prompt": song_prompt}) or {}
        found = lyrics_caption(prompt)
        info = player_info(prompt)
        try:
            score = summary(parse_score(song_abc)) if song_abc else {}
        except (ValueError, KeyError, TypeError, ArithmeticError):
            # Preserve the song and raw text even for unsupported ABC notation.
            score = {}
        fields = score.get("fields", {})
        key = fields.get("K", "").split()
        return io.NodeOutput(
            LoadAudio.execute(audio=audio)[0], song_abc, score.get("seconds", 0.0), score.get("bars", 0),
            tempo(fields.get("Q", "")) or 0.0, fields.get("M", ""), key[0] if key else "",
            found["lyrics"], found["caption"], bool(found["instrumental"]),
            first_seed(prompt) or 0, info["title"], info["artist"], song_plan,
        )
