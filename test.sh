#!/bin/sh
# End-to-end checks in a throwaway repo: each kind of audio edit must show up in `git diff`
# where it should, and nothing else should change. Needs ffmpeg on PATH (or FFMPEG=/path/to/ffmpeg).
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
FF="${FFMPEG:-ffmpeg}"
PY="${PYTHON:-python3}"; "$PY" -c pass >/dev/null 2>&1 || PY=python  # python3 can be a Store stub on Windows
T="$(mktemp -d)"; cd "$T"
git init -q
"$PY" "$HERE/soundiff.py" --install >/dev/null

ff() { "$FF" -v error -y "$@"; }
# 6 s tone + light noise, 0.3 s silence before, 0.6 s after: like a short music cue
ff -f lavfi -i "sine=frequency=440:duration=6" -f lavfi -i "anoisesrc=d=6:a=0.02" \
   -filter_complex "[0][1]amix=2,volume=4,apad=pad_dur=0.6,adelay=300:all=1" -ac 2 -ar 44100 cue.wav
ff -i cue.wav cue.ogg
git add . && git -c user.name=t -c user.email=t@t commit -qm init

expect() {  # $1 label, $2 file, $3 regex that must appear in the diff
  if git diff -- "$2" | grep -qE "$3"; then echo "PASS $1"; else echo "FAIL $1"; git diff -- "$2"; exit 1; fi
}
reject() {  # $1 label, $2 file, $3 regex that must NOT appear
  if git diff -- "$2" | grep -qE "$3"; then echo "FAIL $1"; git diff -- "$2"; exit 1; else echo "PASS $1"; fi
}
reset() { git checkout -q -- .; }
edit() { ff -i cue.wav -af "$1" tmp.wav && mv tmp.wav cue.wav; }

ff -i cue.wav -c copy tmp.wav && mv tmp.wav cue.wav   # re-save, same samples
[ -z "$(git diff -- cue.wav)" ] && echo "PASS re-save gives no diff" || { echo "FAIL re-save"; git diff; exit 1; }
reset

edit "asetnsamples=64,volume=volume=8:enable='between(t,3.2,3.25)'"
expect "click found at 0:03.0" cue.wav '^\+@00:03\.000 '
reject "nothing else in time moved" cue.wav '^\+@00:0[0-2]\.'
expect "clipping reported" cue.wav '^\+warnings .*clipped samples'
reset

ff -i cue.wav -metadata title="Main Theme" -metadata artist="Studio" -c copy tmp.wav && mv tmp.wav cue.wav
expect "tag change shown" cue.wav '^\+tag +title=Main Theme'
reject "tags only: sound unchanged" cue.wav '^[-+]audio '
reset

ff -i cue.wav -c:a flac tmp.flac && mv tmp.flac cue.wav
expect "lossless re-encode: format changes" cue.wav '^\+format +flac'
reject "lossless re-encode: same sound" cue.wav '^[-+](audio|bands|@)'
reset

edit "volume=3dB"
expect "gain change in loudness" cue.wav '^\+loudness -13\.0 LUFS'
reset

edit "treble=g=12"
expect "EQ change shows in bands" cue.wav '^\+bands '
reject "EQ leaves the edges alone" cue.wav '^[-+]edges '
reset

edit "atrim=start=0.3,asetpts=PTS-STARTPTS"
expect "trimmed silence at start" cue.wav '^\+edges +silence at start 0\.00 s'
reset

edit "afade=t=out:st=4:d=2"
expect "fade-out visible from 0:04" cue.wav '^\+@00:04\.500 '
reject "fade-out leaves the start alone" cue.wav '^\+@00:0[0-3]\.'
reset

ff -i cue.wav -af "asetnsamples=64,volume=volume=8:enable='between(t,3.2,3.25)'" cue.ogg
expect "works on ogg" cue.ogg '^\+@00:03\.000 '
reset

edit "pan=stereo|c0=c0|c1=0*c1"
expect "dead right channel warned" cue.wav '^\+warnings .*silent channel 2'
expect "channel balance shown" cue.wav '^\+channels L .* R +-inf'
reset

ff -i cue.wav -ac 1 tmp.wav && mv tmp.wav cue.wav
expect "mono files" cue.wav '^\+format .* 1 ch'
reject "mono has no channel line" cue.wav '^\+channels '
reset

echo "not audio" > broken.wav
if "$PY" "$HERE/soundiff.py" broken.wav >/dev/null 2>err.txt; then echo "FAIL broken file accepted"; exit 1; fi
grep -q "can't read" err.txt && echo "PASS broken file gives a clear error"
rm broken.wav

# Long file: 10 minutes must stay quick and produce a bounded number of lines.
ff -f lavfi -i "sine=frequency=220:duration=600" -ac 2 long.wav
start=$(date +%s); "$PY" "$HERE/soundiff.py" long.wav > long.txt; secs=$(( $(date +%s) - start ))
lines=$(grep -c '^@' long.txt)
[ "$secs" -lt 30 ] && [ "$lines" -le 400 ] && echo "PASS 10-minute file (${secs}s, $lines slices)" \
  || { echo "FAIL 10-minute file (${secs}s, $lines slices)"; exit 1; }
rm long.wav long.txt

# Git LFS: committed versions must be converted from the real audio, not the pointer file.
if git lfs version >/dev/null 2>&1; then
  L="$(mktemp -d)"; cp cue.wav "$L/"; cd "$L"; git init -q; git lfs install --local >/dev/null
  git lfs track '*.wav' >/dev/null; "$PY" "$HERE/soundiff.py" --install >/dev/null
  git add . && git -c user.name=t -c user.email=t@t commit -qm a
  ff -i cue.wav -af "asetnsamples=64,volume=volume=8:enable='between(t,3.2,3.25)'" tmp.wav && mv tmp.wav cue.wav
  git -c user.name=t -c user.email=t@t commit -qam b
  git show HEAD | grep -qE '^\+@00:03\.000 ' && echo "PASS git LFS" || { echo "FAIL git LFS"; git show HEAD; exit 1; }
  cd "$T"
else
  echo "SKIP git LFS (not installed)"
fi

# PR summary: a changed file gets a diff block; a broken one fails loudly.
git checkout -q -b pr
edit "volume=3dB"; cp cue.wav "my cue.wav"
git add . && git -c user.name=t -c user.email=t@t commit -qm pr
sh "$HERE/pr-summary.sh" HEAD~1 > sum.md
grep -q '### `cue.wav`' sum.md && grep -q '### `my cue.wav`' sum.md && grep -q '^+loudness' sum.md \
  && echo "PASS PR summary" || { echo "FAIL PR summary"; cat sum.md; exit 1; }
echo "not audio" > bad.wav && git add bad.wav && git -c user.name=t -c user.email=t@t commit -qm bad
if sh "$HERE/pr-summary.sh" HEAD~1 > sum.md 2>/dev/null; then echo "FAIL PR summary hid a broken file"; exit 1; fi
grep -q 'WARNING' sum.md && echo "PASS PR summary fails loudly"
rm -f sum.md

# --install --global must land where git itself looks, never in the real profile.
H="$(mktemp -d)"; G="$(mktemp -d)"
HOME="$H" "$PY" "$HERE/soundiff.py" --install --global >/dev/null
cd "$G" && git init -q
HOME="$H" git check-attr diff x.mp3 | grep -q 'diff: audio' && echo "PASS global install" \
  || { echo "FAIL global install"; exit 1; }
echo "all passed"
