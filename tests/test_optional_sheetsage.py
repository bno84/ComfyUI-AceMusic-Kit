import importlib
import sys
import unittest
from unittest.mock import Mock, patch

from test_plan_score import api, input_kind, io, package


class OptionalSheetSageTests(unittest.TestCase):
    def test_missing_model_only_fails_on_use_and_subfolders_resolve(self):
        folders, native = Mock(), Mock()
        folders.get_filename_list.return_value = []
        modules = {"folder_paths": folders, "comfy_api.latest": api, "comfy_extras.nodes_audio_encoder": native}
        with patch.dict(sys.modules, modules), patch.object(io, "AudioEncoder", input_kind(), create=True):
            module = importlib.import_module(package.__name__ + ".optional_sheetsage")
            node = module.AceMusicOptionalSheetSage2
            name = module.DEFAULT
            self.assertEqual(node.define_schema()["inputs"][0]["options"], [name])
            self.assertTrue(node.validate_inputs(name))
            self.assertIsNone(node.fingerprint_inputs(name))
            with self.assertRaisesRegex(ValueError, "audio_encoders"):
                node.execute(name)
            native.AudioEncoderLoader.execute.assert_not_called()
            folders.get_filename_list.return_value = ["music/" + name]
            node.execute(name)
            native.AudioEncoderLoader.execute.assert_called_once_with("music/" + name)
