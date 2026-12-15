# ComfyUI-AceMusic-Kit

Turn lyrics and a caption into a song with ACE Music V1 Flash. Compose a new
score or build around bars from a recording. Each FLAC includes the ABC score
and YAML plan so you can reuse them later.

## Install

Use a ComfyUI build with native ACE Music V1 Flash support. Clone this repo
into `ComfyUI/custom_nodes/` and install PyYAML in ComfyUI's Python environment.
Install both packs for the song template, then restart ComfyUI.

- [ABC Preview](https://github.com/bno84/ComfyUI-ABCPreview) **0.5.0+** for notation, playback and the score timeline.
- [Audio Visualizer](https://github.com/bno84/ComfyUI-AudioVisualizer) **0.10.0+** for optional video export.

Put one checkpoint in `models/checkpoints/`. The template uses
[BF16](https://huggingface.co/Hippotes/ACE-Music-V1-Flash-ComfyUI/resolve/main/ace_music_v1_flash_bf16.safetensors)
by default. Choose [INT8 ConvRot](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash/resolve/main/checkpoints/ace_music_v1_flash_int8_convrot.safetensors)
for lower memory use.

## Make a song

Open **ACE Music Kit - Song workflow** under **ComfyUI-AceMusic-Kit** in the
template browser, or load the [workflow JSON](example_workflows/ACE%20Music%20Kit%20-%20Song%20workflow.json).

1. Select your checkpoint. Edit **Lyrics + caption** and set **Duration (seconds)**.
2. In **ACE Music Advanced Planner**, leave **Use reference** off for a new
   score. Choose **Auto**, a vocal language or **Instrumental**.
3. Run the workflow. Set **Seed · shared** to **fixed** to reuse the seed.

**ABC preview** shows the score. For playback, put [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS)
or another `.sf2` in `models/soundfonts/`. **Final outputs** saves FLACs in
`output/audio/acemusic/`. Keep ComfyUI metadata enabled.

Enable **Visualizer video** for an MP4. To use your own background, un-bypass
**Visualizer still** and choose an image.

## Work with a reference

Paste or drop ABC on **Advanced Planner**. To transcribe a recording, install
[SheetSage2](https://huggingface.co/Comfy-Org/YuE2/resolve/main/audio_encoders/sheetsage2_bf16.safetensors)
in `models/audio_encoders/` and drop the audio file on the planner.

Turn on **Use reference** and drag across the lower score strip to select bars.
Enable **Generate opening** to add bars before them. Turn off **Generate
continuation** to end on the last selected bar.

**Score properties** lets Flash choose the tempo, key and meter (**generated**)
or take them from the score (**reference**). Use **locked** to change the
tempo while keeping the reference key and meter.

**Duration** includes the opening and continuation. **Soft maximum** allows
a shorter plan. **Target** sets the plan to the requested length. The finished
score can run a few seconds longer or shorter.

## Reuse a saved song

In **ACE Music Song History**, select bars and click **Use as reference**.
**Restore settings** brings back seeds, text, duration and sampling settings.
**Open song workflow** loads the saved graph in a separate tab.

Use **Embed ACE Music Kit song** to bring the score, plan and settings into
another workflow. Keep the original FLAC available to run the node.

## Build your own workflow

Connect the planner's `abc` and `plan` to **ACE Music Flash Generate Music**
and choose **use supplied plan**. Share the caption and lyrics between both
nodes. Connect the same ABC and plan plus the decoded audio to **Save ACE
Music FLAC + ABC + Plan**. The saver can't access a plan generated inside
Generate Music.

## Development

```bash
python3 -m unittest discover -s tests
node --test tests/*.mjs
PYTHONPATH=/path/to/ComfyUI python3 .github/scripts/bundle_smoke.py
```

See [porting notes](PORTING.md). The [ComfyUI fork](comfy_fork) uses
[GPLv3](comfy_fork/LICENSE). Original kit code uses [MIT](LICENSE).
