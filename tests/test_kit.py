"""Keep existing YuE2 songs readable alongside ACE Music V1 Flash songs."""

import importlib
import json
import struct
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# history imports saved_score as a sibling, so load it as part of a package.
package = types.ModuleType("kit_test_pack")
package.__path__ = [str(ROOT)]
sys.modules[package.__name__] = package
history = importlib.import_module(package.__name__ + ".history")
HEADER = 'X:1\nT:\nM:4/4\nL:1/16\nQ:1/4=120\nV: Vocal clef=treble\nV: Ins clef=treble\nK:Em\n'
SCORE = HEADER + """% intro
V: Vocal
z16|z16|z16|z16|
V: Ins
e16|e16|e16|e16|
% verse
V: Vocal
e16|e16|e16|e16-|
V: Ins
b16|b16|b16|b16|
V: Vocal
e16|e16|e16|e16|
V: Ins
b16|b16|b16|b16|
% chorus
V: Vocal
M:3/4
Q:1/4=90
g12|g12|
V: Ins
M:3/4
d12|d12|
"""


def flac_bytes(seconds=2.5, rate=44100, tags=None):
    info = bytearray(34)
    samples = int(seconds * rate)
    # Sample rate (20 bits), channels-1 (3), bits-1 (5), total samples (36).
    packed = (rate << 44) | (1 << 41) | (15 << 36) | samples
    info[10:18] = packed.to_bytes(8, "big")
    vendor = b"test"
    comments = [f"{key}={value}".encode() for key, value in (tags or {}).items()]
    block = struct.pack("<I", len(vendor)) + vendor + struct.pack("<I", len(comments))
    for comment in comments:
        block += struct.pack("<I", len(comment)) + comment
    return (b"fLaC" + bytes([0]) + len(info).to_bytes(3, "big") + bytes(info)
            + bytes([0x84]) + len(block).to_bytes(3, "big") + block)



class HistoryTests(unittest.TestCase):
    def test_sections_and_slices(self):
        summary = history.summary(history.parse_score(SCORE))
        self.assertEqual([(s["label"], s["bar"], s["bars"]) for s in summary["sections"]],
                         [("intro", 0, 4), ("verse", 4, 8), ("chorus", 12, 2)])
        self.assertAlmostEqual(summary["seconds"], 12 * 2 + 2 * 2)
        abc, warnings = history.slice_score(SCORE, 2, 3)
        self.assertEqual(abc, HEADER + "% verse\nV: Vocal\ne16|e16|e16|e16|\nV: Ins\nb16|b16|b16|b16|\n")
        self.assertEqual(warnings, ["A note is tied into bar 9 from before the selection."])
        self.assertIn("M:3/4\nL:1/16\nQ:1/4=90\n", history.slice_score(SCORE + "V: Vocal\ng12|\nV: Ins\nd12|\n", 4, 5)[0])

    def test_planner_spans(self):
        prompt = {"score": dict(class_type="bno84.YuE2AdvancedScore", inputs=dict(header_mode="locked",
            anchor_use=True, anchor_abc=SCORE, anchor_start=1, anchor_end=0,
            opening_generate=True, opening_bars=8))}
        spans = history.planner_spans(prompt, 26)
        self.assertEqual([(s["stage"], s["start"], s["end"]) for s in spans],
                         [("Opening", 0, 8), ("Reference", 8, 22), ("Continuation", 22, 26)])

    def test_lists_saved_pairs_and_refuses_outside_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            songs = root / "audio" / "yue2"
            songs.mkdir(parents=True)
            prompt = {"32": {"class_type": "bno84.LyricsStyle", "inputs": {"lyrics": "[chorus]", "style": "dark rave"}},
                      "9": {"class_type": "Other", "inputs": {}, "is_changed": [float("nan")]}}
            (songs / "song_00001.flac").write_bytes(flac_bytes(tags={"prompt": json.dumps(prompt)}))
            (songs / "song_00001.abc").write_text(SCORE, encoding="utf-8")
            (songs / "lonely.flac").write_bytes(flac_bytes())
            found = history.SongIndex().list(root, "DARK")
            self.assertEqual([(s["name"], s["score"]["bars"]) for s in found["songs"]], [("song_00001", 14)])
            json.dumps(history.song_detail(root, "audio/yue2/song_00001.flac"), allow_nan=False)
            for path in ["../secret.flac", "/etc/passwd", "audio/yue2/lonely.flac"]:
                with self.assertRaises(ValueError):
                    history.resolve_song(root, path)
