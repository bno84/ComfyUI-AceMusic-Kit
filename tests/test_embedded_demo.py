"""Check the Embedded song demo template without models or a ComfyUI server."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "example_workflows" / "ACE Music Kit - Embedded song demo.json"


class EmbeddedDemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        cls.nodes = {node["id"]: node for node in cls.workflow["nodes"]}

    def test_links_match_sockets_on_both_ends(self):
        outputs = {key: [set(slot["links"] or ()) for slot in node.get("outputs", [])] for key, node in self.nodes.items()}
        inputs = {key: [{slot["link"]} if slot.get("link") is not None else set() for slot in node.get("inputs", [])]
                  for key, node in self.nodes.items()}
        for link_id, origin, out_slot, target, in_slot, _ in self.workflow["links"]:
            outputs[origin][out_slot].remove(link_id)
            inputs[target][in_slot].remove(link_id)
        self.assertFalse(any(links for slots in outputs.values() for links in slots))
        self.assertFalse(any(links for slots in inputs.values() for links in slots))

    def test_embed_node_matches_its_schema(self):
        source = (ROOT / "embed_song.py").read_text(encoding="utf-8")
        schema = source[source.index("outputs=["):source.index("@classmethod", source.index("outputs=["))]
        names = re.findall(r'io\.\w+\.Output\("(\w+)"', schema)
        embed = next(node for node in self.nodes.values() if node["type"] == "bno84.EmbedAceMusicKitSong")
        self.assertEqual([slot["name"] for slot in embed["outputs"]], names)
        self.assertEqual(list(embed["widgets_values_named"]),
                         ["audio", "upload", "song_prompt", "song_workflow", "song_abc", "song_plan"])
        self.assertTrue(all(value == "" for value in embed["widgets_values"]))

    def test_defaults_stay_kit_neutral(self):
        text = json.dumps(self.workflow)
        self.assertNotIn("yue2", text.lower())
        still = next(node for node in self.nodes.values() if node["type"] == "LoadImage")
        self.assertEqual(still["mode"], 4)
        visualizer = next(node for node in self.nodes.values() if node["type"] == "AudioVisualizer")
        self.assertEqual(visualizer["widgets_values_named"]["filename_prefix"], "audio/acemusic/song_viz")
        self.assertTrue((ROOT / "example_workflows" / "ACE Music Kit - Embedded song demo.jpg").is_file())


if __name__ == "__main__":
    unittest.main()
