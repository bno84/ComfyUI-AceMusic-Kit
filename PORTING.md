# Porting notes for 0.1.0 (unreleased)

The starting point is ComfyUI-YuE2-Kit 0.9.3 at `f291686`.
Use `git show f291686:__init__.py` or the local branch `reference/yue2-kit`
to inspect the original nodes, frontend, workflows and tests.
Keep the packs installable together. Include `AceMusic` in new bno84 node and extension IDs and reserve `/acemusic-kit/` for any server routes.

## Compatibility checks

- `plan_score.py` exposes generation and offline reuse. `score.py` checks
  the written bars. `comfy_fork/nodes_ace.py` handles the ACE Music Flash plan and ABC
  envelope. YuE2 token-prefix continuation has no direct equivalent here.
- `bundle.py`, `saved_score.py` and `flac_tags.py` store the generated ABC and
  YAML plan together. `history.py` reads ACE Music and YuE2 score metadata,
  recovers captions and lyrics, and exposes the YAML in song details.
  The original planner spans describe YuE2 Advanced Score only.
- An existing ACE Music Flash run supplied a 70-bar score and a YAML plan.
  Both strings survived native FLAC saving with and without a workflow.
  The shared history parser and `splice.py` both accepted the score.
- `model_files.py` keeps workflow defaults scoped to node IDs.
  `optional_lora.py` retains native loading and the YuE2 NAR format check.
  This does not establish compatibility of any particular adapter weights.
- [Frontend modules](web/README.md) include route checks and bar rendering.
  Keep the original YuE2 hooks out of the active pack. Song History uses
  the ACE routes and restores native controls through subgraph links.
- Keep template version checks with the original workflow until a new
  template defines its dependencies. The smoke test checks node registration
  independently of a graph.

## Before settling the workflow

- Capture a short native run with and without ABC. Check how
  `AceMusicFlashGenerateABC` outputs map to `TextEncodeAceMusicFlash`,
  including plan mode, explicit ABC, duration and seed. Check the duration
  returned by the encoder against the decoded audio. Determine where
  `EmptyAceMusicFlashLatentAudio` is useful. The local schema for
  `SampleAceMusicFlash` takes model, conditioning, seed, sampler and steps.
- Check more scores against the two-voice fixtures in `tests/test_splice.py`. Compare
  headers, rests, grouping and section markers when testing bar edits.
- Keep the core checkpoint loader. There is one model and no optional LoRAs.
  Check whether SheetSage2 transcription can be reused before deciding
  whether any optional audio encoder controls are needed.
- Keep caption, lyrics and duration together in a subgraph. History reads
  the compiled primitive links and restores promoted inputs.

## After choosing the graph

- Add a small API fixture and editor template, then test loading, queueing,
  saving and reopening with both packs installed. Check the genbox ROCm decoder
  workaround during an audio run.
- Confirm the repository URL, add artwork, verify a minimum ComfyUI release,
  and restore registry validation and publishing before tagging a release.

## Flash defaults and audio check

Compared the live ComfyUI schemas with [ACE Music Flash at 5ea44b7](https://github.com/ACE-Music/ACE-Music-V1-Flash/tree/5ea44b700136fdbc12cf75cfc3f2048c5efa942f/acemusic).
All three stages match the sampling defaults in `options.py`.

| Stage | Temperature | Top p | Top k | Repetition penalty | Window |
| --- | ---: | ---: | ---: | ---: | ---: |
| Plan | 1 | 0.9 | 30 | 1 | 0 |
| ABC | 0.7 | 0.9 | 30 | 1.005 | 100 |
| Music tokens | 1 | 0.95 | 100 | 1.2 | 50 |

Maximum plan and ABC budgets match `lm/stages.py` at 1024 and 8192 tokens.
Both default to two loop passes as in `lm/loop_config.py`. The kit allows
depths through 20, while upstream's launch setting accepts 1 through 3.

Audio sampling is a separate choice. Upstream `solver.py` defaults to
midpoint with 16 steps. ComfyUI's native Flash sampler defaults to AB3
with 15 steps, which matches upstream's step count when AB3 is selected.

A ROCm smoke test used Advanced Planner with English (en), seed 421 and
a 12-second limit. TextEncodeAceMusicFlash received the generated ABC
and supplied YAML plan. Its duration output drove EmptyAceMusicFlashLatentAudio.
KSampler with AB3, 15 steps, simple scheduling and CFG 1 produced a latent
that decoded to 12 seconds of stereo audio at 48 kHz, matching the encoder.
