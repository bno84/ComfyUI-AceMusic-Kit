# ComfyUI-AceMusic-Kit

**0.1.0 · Unreleased** — Helpers for ComfyUI's native ACE Music V1 Flash nodes.

## Save a song with its plan

1. Group caption, lyrics and maximum duration in a subgraph using two
   multiline strings and a float. Connect them to **ACE Music Flash Generate ABC**
   and **ACE Music Flash Generate Music**. History also supports existing
   **ACE Music Caption + Lyrics** nodes.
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

Enable **FLAC player info** to write title, artist, lyrics, caption as the
comment, and the ABC tempo and key. Connect the prompt’s `caption` output to the saver’s `caption` input.
For instrumental tracks, connect `instrumental` and turn off **FLAC lyrics
for instrumental** to omit section tags from the player's lyrics field.

Each FLAC with a score gets a matching `.abc` file. The `files` output lists
all batch paths. The node passes through audio, ABC, plan, title and artist
even when player tags are off.

Expand **Embedded ABC** or **Embedded YAML plan** to read the saved text.
**Show in ABC Preview** updates the workflow's ABC Preview and Timeline nodes.
**Use as reference** loads both strings into ACE Music Advanced Score in
reuse mode and resets the bar range to the whole score. Disconnect linked
reference fields first. If several targets exist, choose one from the menu.

## Plan before generating ABC

**ACE Music Advanced Plan** outputs one YAML string. Choose **generate**
to connect the core ACE Music Flash CLIP, caption, lyrics, duration and seed.
Caption and lyrics are text sockets. Switching modes keeps connections in place
and evaluates only the inputs for the selected mode.
Adjust temperature, top-k, top-p, repetition penalty, penalty window and
loop depth here. This stage stops before ABC generation.

Choose **use supplied plan** to paste or connect an existing YAML mapping.
The node preserves comments and formatting and needs no model in this mode.
Connect its output to Advanced Score's plan input. Keep duration consistent
across stages and save the plan returned by the score stage.

## Reuse or select bars

**ACE Music Advanced Score** accepts a supplied ABC score and plan in
**reuse** mode without loading a model. It can select an inclusive bar range
from grouped YuE2 or ACE Music Flash notation. The plan stays unchanged, so
review its duration and structure after cutting bars. **Generate** mode
requires an ACE Music Flash CLIP and produces a fresh score and plan.

## Browse and restore songs

Add **ACE Music Song History** to the graph. It lists output FLACs newest
first and refreshes after a save. Filter by path, caption or lyrics. Play a
track or click its row to compare the saved settings with the open graph.
Native ACE runs without a saved score and YuE2 score exports also appear.

- Click a section or drag across the score to select groups of bars. Preview,
  copy or play from near the selection. **Use as reference** sends the selected
  ABC and the original full-song YAML to ACE Music Advanced Score. Review the
  plan after a cut. The selection never rewrites the saved file.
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
There are no extra Python dependencies or bundled workflows.

Run `python3 -m unittest discover -s tests` and `node --test tests/*.mjs`.
With ComfyUI's dependencies installed, run
`PYTHONPATH=/path/to/ComfyUI python3 .github/scripts/bundle_smoke.py`
to test native FLAC saving. See [porting notes](PORTING.md) for remaining work.

## ACE generation backend

Advanced Score uses the Python fork in [comfy_fork](comfy_fork). Its
[entry points](comfy_fork/nodes_ace.py) can generate a YAML plan alone,
generate ABC from a supplied or fresh plan, and produce music conditioning.
A supplied plan skips plan sampling. The duration input still overrides
the YAML duration. The separate conditioning call is a Python API.
Existing core nodes keep their original behavior.

ComfyUI still provides the loader, tokenizer, model weights, token sampling
and device management. Each forked file records its upstream revision and
changes. The fork uses the [ComfyUI GPLv3 license](comfy_fork/LICENSE).
The original kit code retains its [MIT notice](LICENSE).
