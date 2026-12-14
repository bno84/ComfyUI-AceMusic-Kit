"""Run from the pack root with ComfyUI on PYTHONPATH. No models required."""

import importlib.util
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import folder_paths
import torch

spec = importlib.util.spec_from_file_location("kit", Path("__init__.py").resolve())
kit = importlib.util.module_from_spec(spec)
sys.modules["kit"] = kit
spec.loader.exec_module(kit)

abc = "X:1\nM:4/4\nL:1/8\nK:C\nV: Vocal\nC8|\nV: Ins\nz8|\n"
plan = "bpm: 120\ncaption: |\n  Café = 夜\n  Keep these spaces.  \n"
audio = {"waveform": torch.zeros(2, 2, 4410), "sample_rate": 44100}
save, load = kit.SaveAceMusicBundle, kit.LoadAceMusicBundle
original = {"workflow": {"nodes": [
    {"id": 12, "type": "bno84.SaveAceMusicBundle", "properties": {"acemusic_plan": "old"}},
    {"id": 13, "type": "bno84.SaveYuE2Bundle", "properties": {"yue2_abc": "other"}},
]}}
with tempfile.TemporaryDirectory() as directory:
    folder_paths.set_output_directory(directory)
    for extra in (original, None):
        save.hidden = SimpleNamespace(extra_pnginfo=extra, unique_id="12", prompt={})
        result = save.execute(audio, abc, "audio/song", plan, flac_player_info=True,
                              flac_artist=" Artist ", flac_title=" Title ", caption="jazz", lyrics="words")
        path, files, returned, score, title, artist, yaml = result.result
        assert returned is audio and (score, title, artist, yaml) == (abc, "Title", "Artist", plan)
        assert len(files.splitlines()) == 4 and all(Path(name).exists() for name in files.splitlines())
        assert len(result.ui["files"]) == 2 and result.ui["acemusic_plan"] == [plan]
        assert result.ui["acemusic_abc"] == [abc] and result.ui["acemusic_label"][0]
        assert load.execute(path).result == (abc, plan)
        assert save.hidden.extra_pnginfo is extra
        assert original["workflow"]["nodes"][0]["properties"] == {"acemusic_plan": "old"}
        assert original["workflow"]["nodes"][1]["properties"] == {"yue2_abc": "other"}
    files = list(Path(directory).glob("audio/*.flac"))
    assert len(files) == 4
    for file in files:
        tags = kit.history.flac_info(file)[1]
        assert tags["acemusic_plan"] == plan and tags["acemusic_abc"] == abc
        assert file.with_suffix(".abc").read_text() == abc
        assert (tags["title"], tags["artist"], tags["comment"], tags["lyrics"]) == ("Title", "Artist", "jazz", "words")
        if "workflow" in tags:
            assert kit.history.embedded_plan({"workflow": tags["workflow"]}) == plan

    for score, yaml in ((abc, ""), ("", plan)):
        save.hidden = SimpleNamespace(extra_pnginfo=original, unique_id="12", prompt={})
        path, _, _, _, title, artist, _ = save.execute(
            audio, abc=score, plan=yaml, flac_title="Track", flac_artist="Band").result
        assert (title, artist) == ("Track", "Band")
        assert (Path(directory) / path).with_suffix(".abc").exists() == bool(score)
        assert load.execute(path).result == (score, yaml)
        tags = kit.history.flac_info(Path(directory) / path)[1]
        assert "title" not in tags and "artist" not in tags
        assert kit.history.embedded_plan({"workflow": tags["workflow"]}) == yaml

    path = save.execute(audio, abc, flac_player_info=True, instrumental=True,
                        lyrics="[intro]", flac_instrumental_lyrics=False).result[0]
    assert "lyrics" not in kit.history.flac_info(Path(directory) / path)[1]

    for inputs, expected in [({"style": "old"}, "old"), ({"caption": "new", "style": "old"}, "new")]:
        path = save.execute(audio, abc, flac_player_info=True, **inputs).result[0]
        assert kit.history.flac_info(Path(directory) / path)[1]["comment"] == expected
