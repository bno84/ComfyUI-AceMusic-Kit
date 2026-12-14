# ACE Music Flash frontend

`bno84.AceMusicPrompt` uses ComfyUI's multiline caption and lyrics widgets.
`saved_score.js` adds the audio player, score summary, ABC and YAML viewers,
preview and reference actions to the ACE Music saver. It reads execution
results and saved workflow properties without extra server routes.

- `song_history.js` lists and plays saved FLACs, previews selections and
  opens embedded graphs. `history_settings.js` follows compiled inputs to
  restore editable widgets, including promoted subgraph controls.
- `embed_song.js` copies the selected FLAC's metadata from
  `/acemusic-kit/song-data`, shows the audio player and lets the user reopen
  the stored workflow. The stored strings survive without the original file.
- `pack_routes.js` classifies the structured Comfy on Civitai 501 response and
  plain 404 responses as unavailable. Both kits preserve JSON errors from
  handlers. The error message names the local kit.
- `score_strip.js` shares YuE2's bar geometry, section colors, labels and
  selection overlay. ACE Music uses its own DOM names. The summary formats
  supplied score fields and does not parse ABC or assume how ACE Music Flash
  generates it.

Run `node --test tests/test_frontend.mjs` to check the shared behavior.

## Modules still in the YuE2 reference

| Files | What needs revision |
| --- | --- |
| `score.js`, `score_state.js` | Separate shared range math from YuE2 opening, anchor and continuation controls. |
| `lyrics_style.js` | Keep the ACE text and duration controls in a subgraph. |
| `reference_input.js`, `reference_transcribe.js` | Decide whether to retain SheetSage2 transcription and its queue hooks. |
| `hosted_models.js`, `model_status.js` | Use the core checkpoint loader for ACE Music. |
| `legacy_bypass.js` | Leave YuE2 workflow migration to the installed YuE2 pack. |
