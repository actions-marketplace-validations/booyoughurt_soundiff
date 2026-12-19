# Changelog

## 1.1.0 — 2026-12-19

- `bands` line: low, mid and high band levels, so EQ and filter changes show up.
- `channels` line for stereo and multichannel files, plus a warning when a channel goes silent.
- GitHub Action (`booyoughurt/soundiff@v1`) and `pr-summary.sh`: readable audio diffs on pull
  requests. The check fails if a file can't be read.
- Contributing guide and bug report template.

## 1.0.0 — 2026-12-19

First release.

- Readable text for audio files: format, duration, tags, decoded-sound fingerprint, loudness
  (LUFS, range, true peak), silence at the edges, clipping and DC offset warnings, an envelope,
  and one line per time slice so diffs show where a sound changed.
- Fixed time-slice grid by length, so small edits stay local in the diff.
- Rounding tuned per codec, so lossless conversions and re-saves produce no slice changes.
- `--install` / `--install --global` for one-step git setup; works with Git LFS.
