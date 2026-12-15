"""Check the published song template without models or a ComfyUI server."""

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "example_workflows" / "ACE Music Kit - Song workflow.json"


class SongTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        cls.subgraphs = {graph["id"]: graph for graph in cls.workflow["definitions"]["subgraphs"]}

    def node(self, kind, graph=None):
        matches = [node for node in (graph or self.workflow)["nodes"] if node["type"] == kind]
        self.assertEqual(len(matches), 1, kind)
        return matches[0]

    def assert_connected(self, origin, output, target, input_):
        link_id = next(slot["link"] for slot in target["inputs"] if slot["name"] == input_)
        self.assertIn(link_id, next(slot["links"] for slot in origin["outputs"] if slot["name"] == output))

    def test_links_match_sockets_on_both_ends(self):
        for graph in [self.workflow, *self.subgraphs.values()]:
            with self.subTest(graph=graph.get("name", "song")):
                nodes = {node["id"]: node for node in graph["nodes"]}
                outputs = {key: [set(slot["links"] or ()) for slot in node.get("outputs", [])]
                           for key, node in nodes.items()}
                inputs = {key: [{slot["link"]} if slot.get("link") is not None else set()
                                for slot in node.get("inputs", [])] for key, node in nodes.items()}
                if graph is not self.workflow:
                    outputs[graph["inputNode"]["id"]] = [set(port["linkIds"]) for port in graph["inputs"]]
                    inputs[graph["outputNode"]["id"]] = [set(port["linkIds"]) for port in graph["outputs"]]
                self.assertEqual(len(nodes), len(graph["nodes"]))
                seen = set()
                for link in graph["links"]:
                    link_id, origin, out_slot, target, in_slot, _ = link if isinstance(link, list) else (
                        link["id"], link["origin_id"], link["origin_slot"],
                        link["target_id"], link["target_slot"], link["type"],
                    )
                    self.assertNotIn(link_id, seen)
                    seen.add(link_id)
                    outputs[origin][out_slot].remove(link_id)
                    inputs[target][in_slot].remove(link_id)
                self.assertFalse(any(links for slots in outputs.values() for links in slots))
                self.assertFalse(any(links for slots in inputs.values() for links in slots))

    def test_plan_and_score_reach_the_renderer_and_saver(self):
        acoustic = next(graph for graph in self.subgraphs.values() if graph["name"] == "Acoustic")
        renderer = self.node(acoustic["id"])
        planner = self.node("bno84.AceMusicAdvancedPlanner")
        saver = self.node("bno84.SaveAceMusicFlacAbcPlan")
        music = self.node("TextEncodeAceMusicFlash", acoustic)
        self.assertEqual(music["widgets_values_named"]["plan_mode"], "use supplied plan")
        self.assertFalse(music["widgets_values_named"]["use_abc"])
        for port, output, music_input, passthrough in (
            ("plan", "Plan", "plan_mode.plan", "Plan passthrough"),
            ("abc", "ABC", "abc", "ABC passthrough"),
        ):
            self.assert_connected(planner, output.lower(), renderer, port)
            renderer_output = next(slot["name"] for slot in renderer["outputs"] if slot.get("label") == output)
            self.assert_connected(renderer, renderer_output, saver, port)
            graph_input = next(slot for slot in acoustic["inputs"] if slot["name"] == port)
            graph_output = next(slot for slot in acoustic["outputs"] if slot.get("label") == output)
            links = {link["id"]: link for link in acoustic["links"]}
            reroute = next(node for node in acoustic["nodes"]
                           if node["id"] == links[graph_input["linkIds"][0]]["target_id"])
            self.assert_connected(reroute, "", music, music_input)
            through = next(node for node in acoustic["nodes"] if node.get("title") == passthrough)
            self.assert_connected(reroute, "", through, "value")
            self.assertEqual(links[graph_output["linkIds"][0]]["origin_id"], through["id"])
        self.assertEqual([o["name"] for o in planner["outputs"]], ["abc", "plan", "report", "plan_duration"])
        self.assertNotIn("duration_source", planner["widgets_values_named"])
        self.assert_connected(planner, "plan_duration", renderer, "duration")
        leeway = next(n for n in acoustic["nodes"] if n.get("title") == "Duration leeway")
        self.assertEqual(renderer["widgets_values_named"]["values.b"], 15)
        self.assertEqual(renderer["widgets_values"][-1], 15)
        self.assertEqual(leeway["widgets_values_named"]["value"], 15)
        self.assertEqual(leeway["widgets_values"], [15])
        self.assertEqual(planner["widgets_values"][0], "soft maximum")
        self.assert_connected(renderer, "AUDIO", saver, "audio")

    def test_template_defaults_and_dependencies(self):
        planner = self.node("bno84.AceMusicAdvancedPlanner")
        saver = self.node("bno84.SaveAceMusicFlacAbcPlan")
        loader = self.node("CheckpointLoaderSimple")
        image = self.node("LoadImage")
        self.assertEqual(planner["widgets_values_named"]["language"], "Auto")
        self.assertEqual(planner["widgets_values"][2:4], [120, 4])
        self.assertEqual(planner["widgets_values_named"]["bpm"], 120)
        self.assertEqual(planner["widgets_values_named"]["timesignature"], 4)
        self.assertEqual(planner["widgets_values"][5], "Auto")
        seed = self.node("SeedNode")
        self.assertGreater(seed["widgets_values_named"]["seed"], 0)
        self.assertEqual(seed["widgets_values"], [seed["widgets_values_named"]["seed"], "randomize"])
        self.assertFalse(saver["widgets_values_named"]["flac_player_info"])
        self.assertFalse(saver["widgets_values"][1])
        self.assertEqual(planner["widgets_values_named"]["abc"], "")
        self.assertEqual(planner["widgets_values"][-4:], [1.005, 100, 4096, 2])
        for name, value in (("abc_repetition_penalty", 1.005), ("max_abc_tokens", 4096), ("abc_loop_depth", 2)):
            self.assertEqual(planner["widgets_values_named"][name], value)
        self.assertFalse(planner["widgets_values_named"]["opening_generate"])
        self.assertTrue(planner["widgets_values_named"]["continue_generate"])
        self.assertIs(planner["widgets_values"][14], True)
        self.assertEqual(saver["widgets_values_named"]["flac_artist"], "")
        self.assertFalse(any(key.startswith("acemusic_") for key in saver["properties"]))
        self.assertNotIn("frontendVersion", self.workflow["extra"])
        self.assertEqual(image["mode"], 4)
        self.assertEqual(image["widgets_values_named"]["image"], "")
        self.assertFalse(self.node("AudioVisualizer")["widgets_values_named"]["enabled"])
        self.assertEqual(loader["widgets_values"], ["ace_music_v1_flash_bf16.safetensors"])
        self.assertEqual(loader["widgets_values_named"]["ckpt_name"], loader["widgets_values"][0])
        self.assertFalse(any(n["type"] == "VAEComputeDtype"
                             for graph in [self.workflow, *self.subgraphs.values()] for n in graph["nodes"]))
        self.assertEqual(loader["widgets_values_named"]["ckpt_name"], loader["properties"]["models"][0]["name"])
        self.assertTrue(TEMPLATE.with_suffix(".jpg").is_file())
        project_version = re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)
        for node in self.workflow["nodes"]:
            with self.subTest(node=node["type"]):
                pack, version = node["properties"].get("cnr_id"), node["properties"].get("ver")
                if node["type"].startswith("bno84.ABC"):
                    self.assertEqual((pack, version), ("comfyui-abcpreview", "0.5.0"))
                elif node["type"].startswith("bno84."):
                    self.assertEqual((pack, version), ("comfyui-acemusic-kit", project_version))
                elif node["type"] == "AudioVisualizer":
                    self.assertEqual((pack, version), ("comfyui-audiovisualizer", "0.10.0"))


if __name__ == "__main__":
    unittest.main()
