"""Check model file lookup and install hints without ComfyUI."""

import importlib.util
import tempfile
import unittest
from unittest import mock
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "acemusic_model_files", Path(__file__).resolve().parents[1] / "model_files.py"
)
model_files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model_files)

LORA = "adapter_comfyui.safetensors"
CKPT = "example_checkpoint.safetensors"
CKPT_SUB = f"acemusic/{CKPT}"


def described(node_type, name, directory, **details):
    return {"type": node_type, "properties": {
        "models": [{"name": name, "url": f"https://example.org/{name}", "directory": directory}],
        "bno84.model": details,
    }}


WORKFLOW = {
    "nodes": [{"type": "Note", "properties": {}}],
    "definitions": {"subgraphs": [{"nodes": [
        described("bno84.AceMusicCheckpointFile", CKPT, "checkpoints", label="Example checkpoint", use="Needed for every song."),
        described("bno84.AceMusicOptionalLoraFile", LORA, "loras", label="Instrumental LoRA",
                  use="Turn it off to continue without it.", license="CC BY-NC 4.0 (non-commercial)"),
        {"type": "bno84.AceMusicOptionalLoraFile", "properties": {"models": [{"name": "x", "url": "u", "directory": "loras"}]}},
    ]}]},
}
MODELS = model_files.workflow_models(WORKFLOW)


class ResolveTests(unittest.TestCase):
    def test_exact_match_wins_over_same_name_in_subfolder(self):
        self.assertEqual(model_files.resolve(LORA, [f"loras/{LORA}", LORA]), LORA)

    def test_finds_the_same_file_name_in_a_subfolder(self):
        self.assertEqual(model_files.resolve(LORA, ["other.safetensors", f"loras/{LORA}"]), f"loras/{LORA}")
        self.assertEqual(model_files.resolve(f"old/{LORA}", [f"new/{LORA}"]), f"new/{LORA}")
        self.assertEqual(model_files.resolve(LORA, [f"loras\\{LORA}"]), f"loras\\{LORA}")

    def test_missing(self):
        self.assertIsNone(model_files.resolve(LORA, []))
        self.assertIsNone(model_files.resolve(LORA, ["ar_lora_inst_v2.safetensors"]))


class HostFileTests(unittest.TestCase):
    """Comfy on Civitai replaces a linked file node's value with the path it downloaded to."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        base = Path(self.folder.name)
        self.root = base / "resources"
        (self.root / "Default").mkdir(parents=True)
        name = "urn:air:other:checkpoint:huggingface:Comfy-Org%2FExample@main%2Fcheckpoints%2Fexample_checkpoint.safetensors"
        self.air = self.root / "Default" / name
        self.air.write_bytes(b"")
        self.plain = self.root / CKPT
        self.plain.write_bytes(b"")
        self.outside = base / name
        self.outside.write_bytes(b"")
        staging = mock.patch.object(model_files, "HOST_MODELS", str(self.root))
        staging.start()
        self.addCleanup(staging.stop)

    def tearDown(self):
        self.folder.cleanup()

    def resolve(self, name, available=()):
        return model_files.resolve(name, list(available), host_files=True)

    def test_an_existing_air_file_in_the_staging_folder_is_used_as_given(self):
        self.assertEqual(self.resolve(str(self.air)), str(self.air))

    def test_any_staging_pool_is_accepted(self):
        # Civitai moved staged files from RamDisk/ to Default/ in December 2026.
        ram = self.root / "RamDisk" / self.air.name
        ram.parent.mkdir()
        ram.write_bytes(b"")
        self.assertEqual(self.resolve(str(ram)), str(ram))

    def test_host_files_are_off_unless_asked_for(self):
        # The resolve route uses the default, so it cannot be used to probe for files.
        self.assertIsNone(model_files.resolve(str(self.air), []))

    def test_air_files_outside_the_staging_folder_are_refused(self):
        self.assertIsNone(self.resolve(str(self.outside)))
        self.assertIsNone(self.resolve(str(self.root / "Default" / ".." / ".." / self.outside.name)))

    def test_a_host_may_link_its_staged_files_elsewhere(self):
        # Only the host can place a link in its staging folder, e.g. into a download cache.
        link = self.air.parent / ("urn:air:link" + self.air.name.removeprefix("urn:air"))
        link.symlink_to(self.outside)
        self.assertEqual(self.resolve(str(link)), str(link))

    def test_no_staging_folder_means_no_host_files(self):
        self.assertIsNone(model_files.host_file(str(self.air), root=""))

    def test_other_paths_are_still_looked_up_by_name(self):
        # Any other absolute file is refused, even one with a model's name.
        self.assertIsNone(self.resolve(str(self.plain)))
        self.assertEqual(self.resolve(str(self.plain), [CKPT_SUB]), CKPT_SUB)
        self.assertIsNone(self.resolve(str(self.air) + ".missing"))
        self.assertIsNone(self.resolve(self.air.name))


class WorkflowTests(unittest.TestCase):
    def test_reads_only_described_file_nodes_inside_subgraphs(self):
        self.assertEqual([(m["type"], m["folder"], m["filename"], m["label"]) for m in MODELS], [
            ("bno84.AceMusicCheckpointFile", "checkpoints", CKPT, "Example checkpoint"),
            ("bno84.AceMusicOptionalLoraFile", "loras", LORA, "Instrumental LoRA"),
        ])

    def test_mixed_workflow_keeps_defaults_scoped_to_the_node_type(self):
        models = model_files.workflow_models({"nodes": [
            described("bno84.CheckpointFile", "yue2.safetensors", "checkpoints"),
            described("bno84.AceMusicCheckpointFile", "flash.safetensors", "checkpoints"),
        ]})
        for node, expected in [("bno84.CheckpointFile", "yue2.safetensors"),
                               ("bno84.AceMusicCheckpointFile", "flash.safetensors")]:
            self.assertEqual(model_files.file_choices(node, [], False, models), [expected])

    def test_a_download_kept_in_the_details_still_describes_the_file(self):
        node = {"type": "bno84.AceMusicOptionalAudioEncoderFile", "properties": {"bno84.model": {
            "label": "Example encoder", "download": {"name": "s.safetensors", "url": "https://example.org/s", "directory": "audio_encoders"}}}}
        self.assertEqual(model_files.workflow_models({"nodes": [node]}), [{
            "type": "bno84.AceMusicOptionalAudioEncoderFile", "folder": "audio_encoders", "filename": "s.safetensors",
            "url": "https://example.org/s", "label": "Example encoder"}])


class ChoiceTests(unittest.TestCase):
    def choices(self, node_type, available, required):
        return model_files.file_choices(node_type, available, required, MODELS)

    def test_optional_default_is_listed_even_when_absent(self):
        self.assertEqual(self.choices("bno84.AceMusicOptionalLoraFile", ["mine.safetensors"], False), [LORA, "mine.safetensors"])

    def test_bare_default_listed_when_only_a_subfolder_copy_exists(self):
        self.assertEqual(self.choices("bno84.AceMusicOptionalLoraFile", [f"loras/{LORA}"], False), [LORA, f"loras/{LORA}"])
        self.assertEqual(self.choices("bno84.AceMusicCheckpointFile", [CKPT_SUB], True), [CKPT_SUB, CKPT])

    def test_absent_required_default_stays_unlisted_so_comfyui_warns(self):
        self.assertEqual(self.choices("bno84.AceMusicCheckpointFile", ["other.safetensors"], True), ["other.safetensors"])

    def test_defaults_of_other_node_types_are_not_listed(self):
        self.assertEqual(self.choices("bno84.AceMusicOptionalAudioEncoderFile", [], False), [])


class MessageTests(unittest.TestCase):
    def test_described_file_names_source_license_folder_and_how_to_skip(self):
        self.assertEqual(model_files.missing_message("loras", f"loras/{LORA}", MODELS), (
            f"Instrumental LoRA is not installed: {LORA} was not found in ComfyUI/models/loras/ or its subfolders. "
            f"Download it from https://example.org/{LORA}, save it in ComfyUI/models/loras/, and queue again. "
            "Its license is CC BY-NC 4.0 (non-commercial). Turn it off to continue without it."
        ))

    def test_other_files_get_only_the_folder(self):
        self.assertEqual(model_files.missing_message("loras", "mine.safetensors", MODELS),
                         "mine.safetensors was not found in ComfyUI/models/loras/ or its subfolders. "
                         "Install it there or choose another file.")
        self.assertNotIn("Instrumental", model_files.missing_message("checkpoints", LORA, MODELS))


if __name__ == "__main__":
    unittest.main()
