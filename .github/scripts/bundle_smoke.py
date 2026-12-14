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
        path, = save.execute(audio, abc, "audio/song", plan).result
        assert load.execute(path).result == (abc, plan)
        assert save.hidden.extra_pnginfo is extra
        assert original["workflow"]["nodes"][0]["properties"] == {"acemusic_plan": "old"}
        assert original["workflow"]["nodes"][1]["properties"] == {"yue2_abc": "other"}
    files = list(Path(directory).glob("audio/*.flac"))
    assert len(files) == 4
    for file in files:
        tags = kit.history.flac_info(file)[1]
        assert tags["acemusic_plan"] == plan and tags["acemusic_abc"] == abc
        if "workflow" in tags:
            assert kit.history.embedded_plan({"workflow": tags["workflow"]}) == plan

    for score, yaml in ((abc, ""), ("", plan)):
        save.hidden = SimpleNamespace(extra_pnginfo=original, unique_id="12", prompt={})
        path, = save.execute(audio, abc=score, plan=yaml).result
        assert load.execute(path).result == (score, yaml)
        tags = kit.history.flac_info(Path(directory) / path)[1]
        assert kit.history.embedded_plan({"workflow": tags["workflow"]}) == yaml
