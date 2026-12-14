"""Run from the pack root with ComfyUI on PYTHONPATH. No models required."""

import importlib.util
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from comfy.cli_args import args
args.cpu = True

import folder_paths
import torch

spec = importlib.util.spec_from_file_location("kit", Path("__init__.py").resolve())
kit = importlib.util.module_from_spec(spec)
sys.modules["kit"] = kit
spec.loader.exec_module(kit)

abc = "X:1\nM:4/4\nL:1/8\nK:C\nV: Vocal\nC8|\nV: Ins\nz8|\n"
plan = "bpm: 120\ncaption: |\n  Café = 夜\n  Keep these spaces.  \n"
audio = {"waveform": torch.zeros(2, 2, 4410), "sample_rate": 44100}
save, embed = kit.SaveAceMusicFlacAbcPlan, kit.EmbedAceMusicKitSong
prompt = {
    "1": {"class_type": "bno84.AceMusicCaptionLyrics", "inputs": {"lyrics": "words", "caption": "jazz"}},
    "2": {"class_type": "AceMusicFlashGenerateABC", "inputs": {"seed": 123}},
    "12": {"class_type": "bno84.SaveAceMusicFlacAbcPlan", "inputs": {"flac_title": "Title", "flac_artist": "Artist"}},
}


def restore(files):
    audio_name = Path(files.splitlines()[0]).relative_to(directory).as_posix() + " [output]"
    data = kit.embed_song.song_data(audio_name)
    inputs = {f"song_{key}": data[key] for key in ("prompt", "workflow", "abc", "plan")}
    assert embed.validate_inputs(audio_name, **inputs) is True
    result = embed.execute(audio_name, **inputs).result
    assert result[0]["sample_rate"] == 44100
    assert result[0]["waveform"].shape == (1, 2, 4410)
    try:
        embed.execute(audio_name, **{**inputs, "song_plan": "different"})
    except ValueError as error:
        assert "differs" in str(error)
    else:
        raise AssertionError("Mismatched song accepted")
    return result



original = {"workflow": {"nodes": [
    {"id": 12, "type": "bno84.SaveAceMusicFlacAbcPlan", "properties": {"acemusic_plan": "old"}},
    {"id": 13, "type": "bno84.SaveYuE2Bundle", "properties": {"yue2_abc": "other"}},
]}}
with tempfile.TemporaryDirectory() as directory:
    folder_paths.set_output_directory(directory)
    for extra in (original, None):
        save.hidden = SimpleNamespace(extra_pnginfo=extra, unique_id="12", prompt=prompt)
        result = save.execute(audio, abc, "audio/song", plan, flac_player_info=True,
                              flac_artist=" Artist ", flac_title=" Title ", caption="jazz", lyrics="words")
        yaml, score, returned, files, title, artist = result.result
        assert returned is audio and (score, title, artist, yaml) == (abc, "Title", "Artist", plan)
        assert len(files.splitlines()) == 4 and all(Path(name).exists() for name in files.splitlines())
        assert len(result.ui["files"]) == 2 and result.ui["acemusic_plan"] == [plan]
        assert result.ui["acemusic_abc"] == [abc] and result.ui["acemusic_label"][0]
        restored = restore(files)
        assert restored[1] == abc and restored[3] == 1 and restored[-1] == plan
        assert restored[7:13] == ("words", "jazz", False, 123, "Title", "Artist")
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
        _, _, _, files, title, artist = save.execute(
            audio, abc=score, plan=yaml, flac_title="Track", flac_artist="Band").result
        assert (title, artist) == ("Track", "Band")
        path = Path(files.splitlines()[0])
        assert path.with_suffix(".abc").exists() == bool(score)
        restored = restore(files)
        assert (restored[1], restored[-1]) == (score, yaml)
        tags = kit.history.flac_info(Path(directory) / path)[1]
        assert "title" not in tags and "artist" not in tags
        assert kit.history.embedded_plan({"workflow": tags["workflow"]}) == yaml

    path = save.execute(audio, abc, flac_player_info=True, instrumental=True,
                        lyrics="[intro]", flac_instrumental_lyrics=False).result[3].splitlines()[0]
    assert "lyrics" not in kit.history.flac_info(Path(directory) / path)[1]

    for inputs, expected in [({"style": "old"}, "old"), ({"caption": "new", "style": "old"}, "new")]:
        path = save.execute(audio, abc, flac_player_info=True, **inputs).result[3].splitlines()[0]
        assert kit.history.flac_info(Path(directory) / path)[1]["comment"] == expected

    # A legacy YuE2 export can carry its score without any ACE tags.
    legacy = Path(directory) / "legacy.flac"
    legacy.write_bytes(Path(path).read_bytes())
    kit.flac_tags.write_tags(legacy, {"ACEMUSIC_ABC": "", "ACEMUSIC_PLAN": "", "workflow": "{}",
                                     "YUE2_ABC": abc, "prompt": '{"1":{"class_type":"bno84.LyricsStyle","inputs":{"style":"folk"}}}'})
    restored = restore(str(legacy))
    assert (restored[1], restored[8], restored[-1]) == (abc, "folk", "")
