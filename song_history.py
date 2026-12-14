"""ComfyUI display node and output-directory routes for ACE Music song history."""

import asyncio
import struct
from threading import Lock

import folder_paths
from aiohttp import web
from comfy_api.latest import io
from server import PromptServer

from .score import preview
from .history import SongIndex, resolve_song, slice_score, song_detail


class AceMusicSongHistory(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="bno84.AceMusicSongHistory", display_name="ACE Music Song History",
            is_experimental=True,
            category="audio/ACE Music",
            description="Browse saved FLACs, play songs, recover settings and reuse ABC and YAML plans.",
            inputs=[], outputs=[],
        )

    @classmethod
    def execute(cls):
        return io.NodeOutput()


_index = SongIndex()
_lock = Lock()


def list_songs(root, query, offset, limit):
    with _lock:
        return _index.list(root, query, offset, limit)


def selection(root, path, start, end):
    _, song = resolve_song(root, path)
    abc, warnings = slice_score(song["abc"], start, end)
    return {"abc": abc, "warnings": warnings}


if getattr(PromptServer, "instance", None) is not None:
    routes = PromptServer.instance.routes

    @routes.post("/acemusic-kit/score/preview")
    async def score_preview(request):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("Expected ABC and a bar range.")
            data = await asyncio.to_thread(preview, body.get("abc"), body.get("start", 1), body.get("end", 0))
            return web.json_response(data)
        except (ValueError, ArithmeticError) as exc:
            return web.json_response({"error": str(exc)}, status=400)

    @routes.get("/acemusic-kit/history")
    async def history(request):
        try:
            offset = max(0, int(request.query.get("offset", 0)))
            limit = min(100, max(1, int(request.query.get("limit", 20))))
        except ValueError:
            return web.json_response({"error": "Invalid page range."}, status=400)
        return web.json_response(await asyncio.to_thread(
            list_songs, folder_paths.get_output_directory(), request.query.get("q", ""), offset, limit))

    @routes.get("/acemusic-kit/history/song")
    async def detail(request):
        try:
            return web.json_response(await asyncio.to_thread(
                song_detail, folder_paths.get_output_directory(), request.query.get("path", "")))
        except (OSError, ValueError, struct.error) as error:
            return web.json_response({"error": str(error)}, status=400)

    @routes.post("/acemusic-kit/history/slice")
    async def slice_song(request):
        try:
            body = await request.json()
            return web.json_response(await asyncio.to_thread(
                selection, folder_paths.get_output_directory(), str(body["path"]), int(body["start"]), int(body["end"])))
        except (OSError, ValueError, TypeError, KeyError, struct.error) as error:
            return web.json_response({"error": str(error)}, status=400)
