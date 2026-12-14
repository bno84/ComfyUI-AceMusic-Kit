# ACE Music Flash frontend

`bno84.AceMusicPrompt` uses ComfyUI's multiline caption and lyrics widgets.
The modules here install no extensions and make no requests. They can be used
by future ACE Music UI without reaching into an installed YuE2-Kit.

- `pack_routes.js` classifies the structured Comfy on Civitai 501 response and
  plain 404 responses as unavailable. Both kits preserve JSON errors from
  handlers. The error message names the local kit. ACE Music Kit currently has
  no server routes.
- `score_strip.js` shares YuE2's bar geometry, section colors, labels and
  selection overlay. ACE Music uses its own DOM names. The summary formats
  supplied score fields and does not parse ABC or assume how ACE Music Flash
  generates it.

Run `node --test tests/test_frontend.mjs` to check the shared behavior.

## Modules still in the YuE2 reference

| Files | What needs revision |
| --- | --- |
| `audio_widgets.js`, `embed_song.js` | Adapt upload and preview hooks to the new saver and loader. The current loader takes an output path. |
| `saved_score.js`, `song_history.js` | Restore both the plan and score and distinguish ACE encoding and sampling settings. |
| `score.js`, `score_state.js` | Separate shared range math from YuE2 opening, anchor and continuation controls. |
| `lyrics_style.js` | Revisit the instrumental prompt variants and YuE2 LoRA guidance. |
| `reference_input.js`, `reference_transcribe.js` | Decide whether to retain SheetSage2 transcription and its queue hooks. |
| `hosted_models.js`, `model_status.js` | Define model file nodes and the resolver route before exposing download controls. |
| `legacy_bypass.js` | Leave YuE2 workflow migration to the installed YuE2 pack. |
