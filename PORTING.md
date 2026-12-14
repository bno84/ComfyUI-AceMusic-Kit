# Porting notes for 0.1.0 (unreleased)

The starting point is ComfyUI-YuE2-Kit 0.9.3 at `f291686`.
Use `git show f291686:__init__.py` or the local branch `reference/yue2-kit`
to inspect the original nodes, frontend, workflows and tests.
Keep the packs installable together. Prefix new node and extension IDs with
`bno84.AceMusic` and reserve `/acemusic-kit/` for any server routes.

## Before settling the workflow

- Capture a short native run with and without ABC. Check how
  `AceMusicFlashGenerateABC` outputs map to `TextEncodeAceMusicFlash`,
  including plan mode, explicit ABC, duration and seed. Check the duration
  returned by the encoder against the decoded audio. Determine where
  `EmptyAceMusicFlashLatentAudio` is useful. The local schema for
  `SampleAceMusicFlash` takes model, conditioning, seed, sampler and steps.
- Compare real scores with the two-voice fixtures in `tests/test_splice.py`.
  The retained `splice.py` tests cover the original dialect only. Check
  headers, rests, grouping and section markers before enabling bar edits.
  Revisit score continuation, reference transcription and preview separately.
- Verify model folders, filenames, licenses and hosted downloads before
  wiring up `model_files.py`. Avoid assuming the old checkpoint, SheetSage2,
  instrumental LoRA or NAR adapter layout. Check whether a model picker is needed.

## After choosing the graph

- Decide which prompt controls and reference inputs belong in the UI.
  Revisit FLAC export, embedded scores and history together. Define metadata
  keys, caption recovery and which of the planning and sampling seeds to save.
- Add a small API fixture and editor template, then test loading, queueing,
  saving and reopening with both packs installed. Check the genbox ROCm decoder
  workaround during an audio run. Add a development mount when ready.
- Confirm the repository URL, add artwork, verify a minimum ComfyUI release,
  and restore registry validation and publishing before tagging a release.
