# soundiff

[![test](https://github.com/booyoughurt/soundiff/actions/workflows/test.yml/badge.svg)](https://github.com/booyoughurt/soundiff/actions/workflows/test.yml)
![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-blue)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**See what changed inside an audio file, right in `git diff`: and *where* in the sound it changed.**

Git can't read audio, so every edit to a sound effect, music cue or voice line looks the same:

```
Binary files a/sfx/door.wav and b/sfx/door.wav differ
```

With soundiff, the same diff tells the story. Here someone retitled the file, added a loud click
at 3.2 s, and faded out the end:

```diff
 format   wav pcm_s16le 44100 Hz 2 ch 16 bit 1411 kbps
-duration 6.900 s
-audio    sha256:d51dbf6c670b
-loudness -16.0 LUFS, range 0.5 LU, true peak -13.0 dBTP
+duration 6.901 s
+tag      title=Door creak
+audio    sha256:5618bdb9dcbe
+loudness -14.5 LUFS, range 4.0 LU, true peak 1.0 dBTP
 edges    silence at start 0.30 s, at end 0.60 s
-bands    low  -29.0  mid  -19.0  high  -38.0 dB
-channels L  -18.5  R  -18.5
-warnings none
-envelope ▅▆▆▆▆▆▆▆▆▆▆▆▅
+bands    low  -28.0  mid  -18.5  high  -37.5 dB
+channels L  -17.5  R  -17.5
+warnings 1101 clipped samples
+envelope ▅▆▆▆▆▆▇▆▆▆▅▅▄
 @00:02.500  ▆ rms  -18.0  peak  -13.5
-@00:03.000  ▆ rms  -18.0  peak  -13.5
+@00:03.000  ▇ rms  -11.0  peak    0.0
 @00:03.500  ▆ rms  -18.0  peak  -13.5
 @00:04.000  ▆ rms  -18.0  peak  -13.5
-@00:05.000  ▆ rms  -18.0  peak  -13.5
-@00:05.500  ▆ rms  -18.0  peak  -13.5
-@00:06.000  ▅ rms  -20.0  peak  -13.5
+@00:05.000  ▅ rms  -19.0  peak  -13.5
+@00:05.500  ▅ rms  -22.5  peak  -16.0
+@00:06.000  ▄ rms  -28.0  peak  -20.5
```

That's real output, trimmed to the interesting lines (see [How the example was made](#how-the-example-was-made)). One Python file, no
packages to install, just ffmpeg.

## What you can see

| Line | Tells you |
|---|---|
| `format` | container, codec, sample rate, channels, bit depth, bitrate |
| `duration` | length in seconds |
| `tag` | title, artist, album and other tags (encoder stamps that change on every save are skipped) |
| `audio` | a fingerprint of the **decoded sound**. If it doesn't change, only tags or the file format changed: converting WAV to FLAC shows up as a `format` change and nothing else |
| `loudness` | integrated loudness (LUFS), loudness range and true peak, the numbers streaming platforms and game audio specs use |
| `edges` | silence at the start and end, so you notice an accidental trim or padding |
| `bands` | level of the lows (under 250 Hz), mids (250 Hz to 4 kHz) and highs (over 4 kHz), so an EQ, a filter or a muffled re-recording shows up even when the loudness barely moves |
| `channels` | level of each channel (stereo and up), so a hard pan or a lost side is easy to spot |
| `warnings` | clipping, DC offset, and a channel that went silent |
| `envelope` | the whole file's shape at a glance |
| `@mm:ss.sss` | one line per time slice with a level meter, RMS and peak. **Edits show up on the lines for the seconds they touched** |

Slices are 0.1 s for sound effects (up to 5 s), 0.5 s up to a minute, 2 s up to 10 minutes and
10 s beyond. The grid is fixed, so a small edit only changes its own lines.

## Install

You need **Python 3.8+** and **[ffmpeg](https://ffmpeg.org/download.html)** (with `ffprobe`).

```sh
git clone https://github.com/booyoughurt/soundiff
cd your-project
python /path/to/soundiff/soundiff.py --install            # this repo only
python /path/to/soundiff/soundiff.py --install --global   # every repo
```

`--install` sets `diff.audio.textconv` (plus `cachetextconv`, so each version is analysed only once)
and adds `diff=audio` for `.wav .mp3 .ogg .oga .opus .flac .m4a .aac .aif .aiff .wma` to
`.gitattributes`, or to your global attributes file with `--global`.

If ffmpeg isn't on your PATH, point to it before installing: `FFMPEG=/path/to/ffmpeg`.

<details><summary>Manual setup</summary>

```sh
git config diff.audio.textconv "python /path/to/soundiff.py"
git config diff.audio.cachetextconv true
echo '*.wav diff=audio' >> .gitattributes   # and any other extensions you use
```
</details>

## Use

```sh
git diff                                  # what changed in your sounds since the last commit
git log -p -- audio/music/theme.ogg       # the history of one track
git show HEAD -- '*.wav'                  # what the last commit did to your sound effects
python soundiff.py voice_042.wav          # inspect one file, no git needed
```

Works with **Git LFS**, including old commits, and with any tool built on `git diff`.
Add `--no-textconv` to see the raw binary diff again.

## Pull requests (GitHub Actions)

Put the readable diff of every changed audio file on your PR's checks page:

```yaml
# .github/workflows/audio-diff.yml
on: pull_request
jobs:
  audio-diff:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0, lfs: true }
      - uses: booyoughurt/soundiff@v1
```

If a file can't be read, the check fails and the summary says why. The same summary works
offline: `sh pr-summary.sh main > summary.md`.

## Reading the result

- **Only the `tag` line changed?** Metadata edit; the sound is identical.
- **`format` changed but `audio` didn't?** Lossless conversion (WAV ↔ FLAC ↔ AIFF).
- **Every slice moved by the same amount?** A gain change; the `loudness` line has the exact figure.
- **A few slices changed?** A local edit at those times: a cut, a click, a fade, a re-recorded word.
- **`edges` changed?** Something was trimmed or padded.
- **One side of `channels` dropped?** A bad pan, a mono-to-stereo mistake or a dead channel.
- **Only `bands` moved?** Someone EQ'd or filtered it: more `high` is brighter, less is duller.

## Limits

- It summarises; it doesn't play or show the waveform. Levels are rounded (0.5 dB, or 1 dB for lossy
  formats) so encoder noise doesn't flood the diff.
- Re-encoding an MP3, OGG or AAC file changes the decoded sound slightly. Expect small level changes
  across many slices, and a new `audio` fingerprint, even if nobody edited it.
- One audio stream per file (the first).
- Each new file version costs one ffmpeg decode: about a second for a 3-minute song, cached after that.

## Tests

```sh
sh test.sh
```

Builds a throwaway repo and checks 25 cases with real git diffs: a re-save gives no diff; a click is
found at the right time and nowhere else; clipping, tag changes, lossless conversion, gain, an EQ, a dead channel, trimmed
silence, a fade-out, OGG and mono files are all reported correctly; a broken file gives a clear error;
a 10-minute file finishes in seconds; Git LFS and `--install --global` work; and the PR summary covers every changed file and fails loudly on a broken one. CI runs it on Linux,
macOS and Windows.

## How the example was made

A 6-second 440 Hz tone with light noise and silence at both ends, committed, then:

```sh
ffmpeg -i door.wav -af "asetnsamples=64,volume=volume=8:enable='between(t,3.2,3.25)',afade=t=out:st=5:d=1.9" \
       -metadata title="Door creak" new.wav
```

## License

[MIT](LICENSE)
