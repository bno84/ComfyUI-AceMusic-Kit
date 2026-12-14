"""Save and restore the two string outputs of ACE Music Flash Generate ABC."""

from copy import deepcopy
from pathlib import Path

import folder_paths
from comfy.cli_args import args
from comfy_api.latest import io, ui

from .flac_tags import saved_tags, write_tags
from .history import embedded_abc, embedded_plan, flac_info, flac_within
from .saved_score import BUNDLE, embed_abc, strip_abc


class SaveAceMusicBundle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=BUNDLE, display_name="Save ACE Music FLAC + ABC + Plan",
            category="audio/ACE Music", is_output_node=True,
            description="Connect both outputs of ACE Music Flash Generate ABC to preserve the score and YAML plan.",
            inputs=[
                io.Audio.Input("audio"),
                io.String.Input("abc", force_input=True, optional=True),
                io.String.Input("plan", force_input=True, optional=True,
                                tooltip="Connect the YAML plan from Generate ABC. Leave empty for a YuE2 score."),
                io.String.Input("filename_prefix", default="audio/acemusic/song"),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo, io.Hidden.unique_id],
            outputs=[io.String.Output("path", tooltip="First saved FLAC, relative to the output directory.")],
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")

    @classmethod
    def execute(cls, audio, abc="", filename_prefix="audio/acemusic/song", plan=""):
        if not (abc.strip() or plan.strip()):
            raise ValueError("Connect an ABC score, a YAML plan, or both from Generate ABC.")
        if args.disable_metadata:
            raise ValueError("Saving an ABC score and plan requires metadata. Use Save Audio for audio only.")
        # Isolate this output from other ACE Music and YuE2 savers in the graph.
        original = cls.hidden.extra_pnginfo
        try:
            if original and original.get("workflow"):
                extra = deepcopy(original)
                strip_abc(extra["workflow"])
                embed_abc(extra, cls.hidden.unique_id, abc, plan)
                cls.hidden.extra_pnginfo = extra
            saved = ui.AudioSaveHelper.save_audio(audio, filename_prefix, io.FolderType.output, cls, format="flac")
        finally:
            cls.hidden.extra_pnginfo = original
        tags = saved_tags(abc, {}, plan=plan)
        paths = [Path(item.subfolder) / item.filename for item in saved]
        for path in paths:
            write_tags(Path(folder_paths.get_output_directory()) / path, tags)
        return io.NodeOutput(paths[0].as_posix(), ui=ui.SavedAudios(saved).as_dict())


class LoadAceMusicBundle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="bno84.LoadAceMusicBundle", display_name="Load ACE Music ABC + Plan from FLAC",
            category="audio/ACE Music",
            description="Restore the exact ABC and YAML strings. A YuE2 score has an empty plan.",
            inputs=[io.String.Input("path", default="", dynamic_prompts=False,
                                    tooltip="FLAC path relative to the ComfyUI output directory.")],
            outputs=[io.String.Output("abc", display_name="abc"), io.String.Output("plan", display_name="plan")],
        )

    @classmethod
    def fingerprint_inputs(cls, path):
        stat = flac_within(folder_paths.get_output_directory(), path).stat()
        return (stat.st_mtime_ns, stat.st_size, stat.st_ino)

    @classmethod
    def execute(cls, path):
        file = flac_within(folder_paths.get_output_directory(), path)
        _, tags = flac_info(file)
        abc, plan = embedded_abc(tags), embedded_plan(tags)
        if not abc and not plan:
            raise ValueError("This FLAC contains no embedded ABC or YAML plan. Save it with Save ACE Music FLAC + ABC + Plan.")
        return io.NodeOutput(abc or "", plan)
