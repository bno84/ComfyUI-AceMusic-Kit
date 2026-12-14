"""Save and restore the two string outputs of ACE Music Flash Generate ABC."""

from copy import deepcopy
from pathlib import Path

import folder_paths
from comfy.cli_args import args
from comfy_api.latest import io, ui

from .flac_tags import music_tags, saved_tags, write_tags
from .history import embedded_abc, embedded_plan, flac_info, flac_within, score_label
from .saved_score import BUNDLE, LABEL_PROPERTY, PLAN_PROPERTY, PROPERTY, embed_abc, strip_abc


class SaveAceMusicBundle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id=BUNDLE, display_name="Save ACE Music FLAC + ABC + Plan",
            category="audio/ACE Music", is_output_node=True, accept_all_inputs=True,
            description="Connect both outputs of ACE Music Flash Generate ABC to preserve the score and YAML plan.",
            inputs=[
                io.Audio.Input("audio"),
                io.String.Input("abc", force_input=True, optional=True),
                io.String.Input("plan", force_input=True, optional=True,
                                tooltip="Connect the YAML plan from Generate ABC. Leave empty for a YuE2 score."),
                io.String.Input("filename_prefix", default="audio/acemusic/song"),
                io.Boolean.Input("flac_player_info", display_name="FLAC player info", default=False, optional=True,
                                 tooltip="Also write the title, artist, lyrics, caption (as the comment), BPM and key into the FLAC, "
                                         "where music players show them. BPM and key come from the ABC. This rewrites "
                                         "only the FLAC metadata. This saver requires metadata to be enabled."),
                io.String.Input("flac_artist", display_name="FLAC artist", default="", optional=True,
                                tooltip="Written to the FLAC with FLAC player info, and passed to the artist output. Empty: none."),
                io.String.Input("flac_title", display_name="FLAC title", default="", optional=True,
                                tooltip="Written to the FLAC with FLAC player info, and passed to the title output. "
                                        "Empty: none, and players show the file name."),
                io.Boolean.Input("flac_instrumental_lyrics", display_name="FLAC lyrics for instrumental", default=True, optional=True,
                                 tooltip="Also write lyrics for instrumental mode, its section tags such as [intro], into FLAC player info."),
                # Link-only, for FLAC player info; unconnected or empty means none.
                io.String.Input("lyrics", force_input=True, optional=True,
                                tooltip="Written to the FLAC's lyrics with FLAC player info. Connect the lyrics used for this song."),
                io.String.Input("caption", force_input=True, optional=True,
                                tooltip="Written as the FLAC's comment with FLAC player info. Connect the ACE Music caption."),
                io.Boolean.Input("instrumental", force_input=True, optional=True,
                                 tooltip="Whether this song is instrumental."),
            ],
            hidden=[io.Hidden.prompt, io.Hidden.extra_pnginfo, io.Hidden.unique_id],
            outputs=[
                # Keep the original ACE path slot connected to existing loaders.
                io.String.Output("path", tooltip="First FLAC relative to the output directory."),
                io.String.Output("files", tooltip="All saved FLAC and ABC paths, one per line."),
                io.Audio.Output("audio"),
                io.String.Output("abc"),
                io.String.Output("title"),
                io.String.Output("artist"),
                io.String.Output("plan"),
            ],
        )

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return float("nan")

    @classmethod
    def execute(cls, audio, abc="", filename_prefix="audio/acemusic/song", plan="",
                flac_player_info=False, flac_artist="", flac_title="", flac_instrumental_lyrics=True,
                lyrics="", caption=None, instrumental=False, **legacy):
        if not (abc.strip() or plan.strip()):
            raise ValueError("Connect an ABC score, a YAML plan, or both from Generate ABC.")
        if args.disable_metadata:
            raise ValueError("Saving an ABC score and plan requires metadata. Use Save Audio for audio only.")
        # Early ACE API prompts named the caption input after YuE2's style.
        if caption is None:
            caption = legacy.get("style", "")
        info = music_tags(abc, flac_title, flac_artist, caption, lyrics, instrumental, flac_instrumental_lyrics)
        try:
            label = score_label(abc) if abc else ""
        except (ValueError, TypeError, KeyError, ArithmeticError):
            # A score outside the supported notation can still be saved verbatim.
            label = ""
        # Isolate this output from other ACE Music and YuE2 savers in the graph.
        original = cls.hidden.extra_pnginfo
        try:
            if original and original.get("workflow"):
                extra = deepcopy(original)
                strip_abc(extra["workflow"])
                embed_abc(extra, cls.hidden.unique_id, abc, plan, label)
                cls.hidden.extra_pnginfo = extra
            saved = ui.AudioSaveHelper.save_audio(audio, filename_prefix, io.FolderType.output, cls, format="flac")
        finally:
            cls.hidden.extra_pnginfo = original
        tags = saved_tags(abc, info if flac_player_info else {}, plan=plan)
        files, scores = [], []
        for item in saved:
            path = Path(folder_paths.get_output_directory()) / item.subfolder / item.filename
            write_tags(path, tags)
            files.append(str(path))
            if abc:
                score = path.with_suffix(".abc")
                with score.open("x", encoding="utf-8", newline="") as handle:
                    handle.write(abc)
                files.append(str(score))
                scores.append(ui.SavedResult(score.name, item.subfolder, io.FolderType.output))
        first = Path(saved[0].subfolder) / saved[0].filename
        return io.NodeOutput(
            first.as_posix(), "\n".join(files), audio, abc, info.get("TITLE", ""), info.get("ARTIST", ""), plan,
            ui={**ui.SavedAudios(saved).as_dict(), "files": scores,
                PROPERTY: [abc], PLAN_PROPERTY: [plan], LABEL_PROPERTY: [label]},
        )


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
