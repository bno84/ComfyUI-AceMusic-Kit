# Porting notes for 0.1.0 (unreleased)

The starting point is ComfyUI-YuE2-Kit 0.9.3 at `f291686`.
Use `git show f291686:__init__.py` or the local branch `reference/yue2-kit`
to inspect the original nodes, frontend, workflows and tests.
Keep the packs installable together. Include `AceMusic` in new bno84 node and extension IDs and reserve `/acemusic-kit/` for any server routes.

## Compatibility checks

- `score_nodes.py` exposes generation and offline reuse. `score.py` checks
  the written bars. `planning.py` handles the ACE Music Flash plan and ABC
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
  Keep the original YuE2 hooks out of the active pack. The prompt, reference,
  score, history and model panels depend on node schemas or routes still under review.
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
  Revisit score continuation, reference transcription and preview separately.
- Verify model folders, filenames, licenses and hosted downloads before
  wiring up `model_files.py`. Avoid assuming the old checkpoint, SheetSage2,
  instrumental LoRA or NAR adapter layout. Check whether a model picker is needed.

## After choosing the graph

- Decide which prompt controls and reference inputs belong in the UI.
  Decide how the history UI should present separate planning, encoding and
  sampling seeds. Consider file upload and browsing for the FLAC loader.
- Add a small API fixture and editor template, then test loading, queueing,
  saving and reopening with both packs installed. Check the genbox ROCm decoder
  workaround during an audio run. Add a development mount when ready.
- Confirm the repository URL, add artwork, verify a minimum ComfyUI release,
  and restore registry validation and publishing before tagging a release.
