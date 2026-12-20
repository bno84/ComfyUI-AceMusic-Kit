# ComfyUI-AceMusic-Kit

_[YuE2-Kit](https://github.com/bno84/ComfyUI-YuE2-Kit)’s workflow, now for ACE Music power users._

Turn lyrics and a caption into a song with ACE Music V1 Flash. Compose a new
score or build around bars from a recording. Each FLAC includes the ABC score
and YAML plan so you can reuse them later.

## Install

Requires **ComfyUI 0.49.0+**, the first release with native ACE Music V1 Flash.
Install these packs through ComfyUI-Manager or comfy-cli, then restart ComfyUI:

- [AceMusic-Kit](https://registry.comfy.org/publishers/bno84/nodes/comfyui-acemusic-kit)
  (`comfyui-acemusic-kit`).
- [ABC Preview](https://registry.comfy.org/publishers/bno84/nodes/comfyui-abcpreview)
  **0.5.0+** for notation, playback and the score timeline.
- [Audio Visualizer](https://registry.comfy.org/publishers/bno84/nodes/comfyui-audiovisualizer)
  **0.10.0+** for optional video export.

Put one checkpoint in `models/checkpoints/`. The template uses
[BF16](https://huggingface.co/Hippotes/ACE-Music-V1-Flash-ComfyUI/resolve/main/ace_music_v1_flash_bf16.safetensors)
by default. Choose [INT8 ConvRot](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash/resolve/main/checkpoints/ace_music_v1_flash_int8_convrot.safetensors)
for lower memory use.

## Getting started

![ACE Music Kit Song workflow](docs/workflow-screenshot.png)

Open **ACE Music Kit - Song workflow** under **ComfyUI-AceMusic-Kit** in the
template browser. Set **Lyrics + caption** and **Duration (seconds)**.
Leave **Use reference** off for a new song.

The template saves FLACs in `output/audio/acemusic/`. Keep ComfyUI metadata
enabled to retain the score and plan.

## Features

**Song planning.** Advanced Planner composes the ABC score from the same
YAML plan used to render the music. Plan and score have separate sampling
controls. **ACE Music Generate Plan** also works on its own.

**Reference scores.** Keep any range of bars from an ABC score and generate
an opening, a continuation or both. A recording works too. Drop it on the
planner to transcribe melody and chords into editable ABC with
[SheetSage2](https://huggingface.co/Comfy-Org/YuE2/resolve/main/audio_encoders/sheetsage2_bf16.safetensors)
(optional, in `models/audio_encoders/`).

**Score properties.** Flash can choose the tempo, key and meter, inherit them
from a reference or use your own values. With a reference, **locked** lets
you change the tempo while keeping the selected bars’ key and meter.
The locked BPM applies to both the plan and the ABC header (`Q:`).

**Caption and vocals.** The plan can use a generated description, your
original prompt or a custom caption. Choose a vocal language, leave it to
Flash with **Auto** or select **Instrumental**.

**Duration.** **Soft maximum** lets Flash plan a shorter song. **Target**
sets the plan to the requested length. Neither trims the finished score.

**Song history.** Search by caption, lyrics or path. Compare a saved song
with the current settings, restore individual settings or reuse selected
bars. History also reads ABC scores from YuE2-Kit FLACs.

**Embedded songs.** Each FLAC carries its ABC score and YAML plan. Reopen
the saved workflow or bring both into another graph with **Embed ACE Music
Kit song**. The audio stays in the original FLAC. The **Embedded song demo**
template uses it to make a visualizer video from a saved song.

**Score playback.** ABC Preview shows the notation and section timeline.
Playback uses [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS)
or another `.sf2` in `models/soundfonts/`.

**Visualizer video.** Optional MP4 export with the default background or
your own still image.

## Development

```bash
python3 -m unittest discover -s tests
node --test tests/*.mjs
PYTHONPATH=/path/to/ComfyUI python3 .github/scripts/bundle_smoke.py
```

See [porting notes](PORTING.md). The [ComfyUI fork](comfy_fork) uses
[GPLv3](comfy_fork/LICENSE). Original kit code uses [MIT](LICENSE).
