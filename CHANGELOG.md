# Changelog

## 1.0.0 — 2026-12-19

First release.

- Readable text for audio files: format, duration, tags, decoded-sound fingerprint, loudness
  (LUFS, range, true peak), silence at the edges, clipping and DC offset warnings, an envelope,
  and one line per time slice so diffs show where a sound changed.
- Fixed time-slice grid by length, so small edits stay local in the diff.
- Rounding tuned per codec, so lossless conversions and re-saves produce no slice changes.
- `--install` / `--install --global` for one-step git setup; works with Git LFS.
