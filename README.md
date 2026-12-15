# ComfyUI-AceMusic-Kit

**0.1.0 · Unreleased** — Helpers for ComfyUI's native ACE Music V1 Flash nodes.

## Getting started

Install this pack in ComfyUI's `custom_nodes/` alongside
[ABC Preview 0.5.0+](https://github.com/bno84/ComfyUI-ABCPreview) for notation,
playback and the score timeline, and
[Audio Visualizer 0.10.0+](https://github.com/bno84/ComfyUI-AudioVisualizer) for
the template's video branch. Use a ComfyUI build with native ACE Music V1 Flash
support. See [Development](#development) for the version used in CI.

Open **ACE Music Kit - Song workflow** in ComfyUI's template browser under
**ComfyUI-AceMusic-Kit**, or open the JSON from `example_workflows/`.

1. Put the [default BF16 checkpoint](https://huggingface.co/Hippotes/ACE-Music-V1-Flash-ComfyUI/resolve/main/ace_music_v1_flash_bf16.safetensors)
   in `models/checkpoints/`. The [INT8 ConvRot checkpoint](https://huggingface.co/Comfy-Org/ACE-Music-V1-Flash/resolve/main/checkpoints/ace_music_v1_flash_int8_convrot.safetensors)
   is a lower-memory option. The workflow uses ComfyUI’s default VAE precision.
2. Edit **Lyrics + caption** and set **Duration (seconds)**. The example uses
   English lyrics. Leave `language` on **Auto** for Flash to choose the language,
   or select a specific language or **Instrumental**.
3. Leave `use_reference` off for a new score, then run. **Seed · shared**
   randomizes after each run by default. Change it to **fixed** to reuse a seed.

**ABC preview** and **ABC timeline** display the generated score. Put
[GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS) or another SF2 in
`models/soundfonts/` for playback. **YAML plan** and **Score report** show what
the planner used. **Acoustic** renders the song, and **Final outputs** saves
FLACs under `output/audio/acemusic/` with the ABC and plan embedded. Keep
ComfyUI metadata enabled. Optional FLAC player info is off by default.

**Visualizer video** is off by default. Enable it to render an MP4 using the
Audio Visualizer pack's default background. For a custom background, un-bypass
**Visualizer still** and choose an image. Install
[SheetSage2](https://huggingface.co/Comfy-Org/YuE2/resolve/main/audio_encoders/sheetsage2_bf16.safetensors)
in `models/audio_encoders/` if you want to open and transcribe a recording
as a reference.

## Save a song with its plan

1. Group caption, lyrics and duration in a subgraph using two
   multiline strings and a float. Connect them to **ACE Music Flash Generate ABC**
   and **ACE Music Flash Generate Music**.
2. Connect Generate ABC's `abc` and `plan` outputs to Generate Music. Select
   **use supplied plan** under **Plan mode** to expose the plan input.
3. Connect those same two outputs and the final decoded audio to
   **Save ACE Music FLAC + ABC + Plan**. Each FLAC in the batch gets both
   strings. You can also save either one alone.

The saver records the YAML verbatim, including indentation, Unicode and line
breaks. It writes `ACEMUSIC_PLAN` and `ACEMUSIC_ABC` Vorbis comments and
copies both strings into the saved workflow when available. It requires
metadata to be enabled. Only connect the plan used for the audio. A plan
generated internally by Generate Music is unavailable to the saver.

## Player metadata and saved files

Enable `flac_player_info` to write title, artist, lyrics, caption as the
comment, and the ABC tempo and key. Connect the prompt’s `caption` output to the saver’s `caption` input.
For instrumental tracks, connect `instrumental` and turn off `flac_instrumental_lyrics` to omit section tags from the player's lyrics field.

Each FLAC embeds its score and plan when provided. The `files` output lists
only FLAC paths, one per batch item. The node passes through audio, ABC, plan, title and artist
even when player tags are off.

Expand **Embedded ABC** or **Embedded YAML plan** to read the saved text.
**Show in ABC Preview** updates the workflow's ABC Preview and Timeline nodes.
**Use as reference** sends the ABC to Advanced Planner with reference properties.
The bar selection resets to the whole supplied score.
Disconnect linked reference fields first. Choose a target if several exist.

## Plan and compose

Connect duration and seed as inputs on both planner nodes.

**ACE Music Generate Plan** takes an ACE Music Flash CLIP, caption, lyrics,
duration and seed. It always generates a YAML plan and stops before ABC.

**ACE Music Advanced Planner** returns ABC, the plan, a report and `plan_duration`.
Connect ABC and the plan to Generate Music and select **use supplied plan**.
Share caption and lyrics with the music node. Connect `plan_duration` to the
Acoustic subgraph, which adds render leeway separately.

`duration_mode` controls the YAML sent to ABC generation. **Soft maximum**
keeps shorter model predictions and caps longer ones at the input seconds.
**Target** sets the plan to the input seconds. Neither mode trims the score.
The written music may run a few seconds longer or shorter. The output
`plan_duration` is the value in the final plan.

Choose a score source.

- With `use_reference` off, the planner writes the plan first, then composes ABC from that exact plan.
  `generate_continuation` stays on because the model generates the whole score.
- With `use_reference` on, the planner takes pasted or linked ABC. Select inclusive bars before planning.
  Enable `generate_opening` to add `opening_bars` before the selection.
  Turn off `generate_continuation` to stop at the last selected bar.
  The score strip identifies each stage and the report gives its bar count.
  Include the added bars in your duration budget.

The top strip keeps showing the requested stages after generation. Unknown
lengths stay faded. ABC Timeline shows the completed score. The lower strip shows the full
reference. Drag across it to select bars or drag either edge to trim.
Paste ABC, drop an ABC or audio file on the planner, or choose **Open ABC or audio…**.
Opening audio queues SheetSage2 using the connected encoder
and fills the ABC editor. This turns on `use_reference` with reference properties.
Connect **Load SheetSage2 (optional)** to `audio_encoder`.
The default `sheetsage2_bf16.safetensors` can live in any subfolder of
`models/audio_encoders`. A missing file only matters when opening audio.
The core Load Audio Encoder node also works.
SheetSage2 always uses **full** mode to include chords. Running the
planner uses the ABC without loading the encoder or reading the recording.
If the last note cannot fit the decoded subbeat grid, try adding a second
of silence before transcription.

`score_properties` controls the starting values.

- **generated** lets Flash choose tempo, key and beats per bar.
- **reference** reads all three from the selected ABC. Flash fills missing values.
- **locked** uses your tempo. For a new score, set key and beats per bar too.
  Reused scores keep the selected key and meter. Tempo changes affect the
  plan and leave the written ABC intact.

Disabled fields keep their values for later. `language` and `caption_mode` are
independent of score properties. Choose **Auto** to let Flash decide,
**Instrumental** to write `zxx`, or a named language such as **English (en)**
from the 50 [vocal training languages](https://github.com/ACE-Music/ACE-Music-V1-Flash/blob/main/acemusic/lm/conditions.py).
Auto can require a CLIP even with locked properties. If Flash omits language,
the plan keeps it absent. ComfyUI then uses English for lyrics with words and
`zxx` for instrumental input. `caption_mode` independently generates
a description, reuses the prompt or takes custom text. The planner writes
bpm, caption, duration, keyscale, optional language and timesignature in that order.
Flash samples a full plan once per attempt. The planner applies overrides before composing ABC.
Plan and ABC each have temperature, top p, top k, repetition penalty,
repetition window, token budget and loop depth, in that order. Plan sampling
defaults to 1,024 tokens per call and ABC to 4,096 (maximum 8,192). Both depths default to 2.
Opening an older workflow copies its shared depth into both controls.

## Browse and restore songs

Add **ACE Music Song History** to the graph. It lists output FLACs newest
first and refreshes after a save. Filter by path, caption or lyrics. Play a
track or click its row to compare the saved settings with the open graph.
Native ACE runs without a saved score and YuE2 score exports also appear.

- Click a section or drag across the score to select groups of bars. Preview,
  copy or play from near the selection. **Use as reference** sends the selected
  ABC to Advanced Planner. This leaves the saved file untouched.
- Expand the text sections to read or copy the raw plan, ABC, caption and
  lyrics. **Open song workflow** loads the embedded graph in a separate tab.
- Restore seeds, text, duration or sampling individually. **Restore settings**
  applies those groups together without changing graph wiring, model choices
  or plan mode. Stage-specific seeds are fixed where supported. Conflicting
  values on a shared control stop the restore. Computed inputs and seeds
  outside JavaScript's safe integer range cannot be restored directly.

## Embed a song in another workflow

Choose or upload a FLAC in **Embed ACE Music Kit song**. The node stores
the prompt, workflow, ABC and YAML plan in **Stored song data**. These
strings travel with the graph. The original audio stays in the FLAC.
Keep it available to run the node. **Open song workflow** opens the
embedded workflow in a separate tab when present.

Connect `abc` and `plan` to Generate Music with **use supplied plan** selected.
The other outputs are audio, written duration, bars, tempo, meter, key,
lyrics, caption, instrumental flag, seed, title and artist. A plan-only
file has empty ABC and zero score timing. YuE2-Kit scores have no YAML plan.
An ordinary Save Audio file containing only links to generated outputs
cannot recover those strings.

The earlier development build's path loader has been removed. Replace it
with the embed node and select the FLAC. The saver starts with `plan`, `abc`, `audio`
on both sides. The remaining inputs are `lyrics`, `caption`, `instrumental`
and the remaining outputs are `files`, `title`, `artist`. The editor remaps
named links on load. Update numeric output indices in older API prompts.

## Development

Place this checkout in ComfyUI's `custom_nodes/` and restart ComfyUI.
Use a build with ACE Music V1 Flash support. CI pins `6fe8a34635f2`.
The pack depends on PyYAML. The song template and its preview image live in
`example_workflows/`.

Run `python3 -m unittest discover -s tests` and `node --test tests/*.mjs`.
With ComfyUI's dependencies installed, run
`PYTHONPATH=/path/to/ComfyUI python3 .github/scripts/bundle_smoke.py`
to test native FLAC saving. See [porting notes](PORTING.md) for remaining work.

## ACE generation backend

Advanced Planner uses the Python fork in [comfy_fork](comfy_fork). Its
[entry points](comfy_fork/nodes_ace.py) can generate a YAML plan alone,
generate ABC from a supplied or fresh plan, and produce music conditioning.
A supplied plan skips plan sampling. The duration input still overrides
the YAML duration. The separate conditioning call is a Python API.
Existing core nodes keep their original behavior.

ComfyUI still provides the loader, tokenizer, model weights, token sampling
and device management. Each forked file records its upstream revision and
changes. The fork uses the [ComfyUI GPLv3 license](comfy_fork/LICENSE).
The original kit code retains its [MIT notice](LICENSE).
