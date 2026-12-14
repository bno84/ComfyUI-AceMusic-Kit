# ComfyUI-AceMusic-Kit

**0.1.0 · Unreleased** — Helpers for ComfyUI's native ACE Music V1 Flash nodes.

The first node, **ACE Music Caption + Lyrics**, passes both strings through unchanged.
Connect its outputs to the matching inputs on `AceMusicFlashGenerateABC` and
`TextEncodeAceMusicFlash` to edit the song prompt in one place.

For development, place this checkout in ComfyUI's `custom_nodes/` and restart
ComfyUI. The pack has no extra Python dependencies. Use a ComfyUI build with
ACE Music V1 Flash support. The initial CI pin is `6fe8a34635f2`.

The workflow is still open. No template or model downloads are bundled.
See [the porting notes](PORTING.md) for the remaining work.

Run the standalone checks with `python3 -m unittest discover -s tests`.
