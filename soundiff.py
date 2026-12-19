#!/usr/bin/env python3
"""soundiff: readable `git diff` for audio files.

Usage:
  soundiff FILE                 print the sound as stable, diffable text
  soundiff --install            enable for the current git repo
  soundiff --install --global   enable for every repo on this machine
  soundiff --version

Pull requests: see action.yml and pr-summary.sh.

Needs ffmpeg and ffprobe (set FFMPEG=/path/to/ffmpeg if they're not on PATH).
https://github.com/booyoughurt/soundiff  (MIT)
"""
import json
import os
import re
import shutil
import subprocess
import sys

__version__ = "1.1.0"
EXTENSIONS = ("wav", "mp3", "ogg", "oga", "opus", "flac", "m4a", "aac", "aif", "aiff", "wma")
BARS = " ▁▂▃▄▅▆▇█"


def tool(name):
    base = os.environ.get("FFMPEG")
    if base:
        return os.path.join(os.path.dirname(base), name + (".exe" if base.lower().endswith(".exe") else ""))
    return shutil.which(name) or name


def run(args):
    p = subprocess.run(args, capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def slice_seconds(duration):
    """Time-slice length. Fixed steps, so small edits don't change the grid and shift every line."""
    for limit, step in ((5, 0.1), (60, 0.5), (600, 2.0)):
        if duration <= limit:
            return step
    return 10.0


STEP_DB = 0.5  # set per file in describe(): lossy codecs get a coarser grid


def db(x, step=None):
    """Round levels to a fixed grid, so encoder noise disappears and real changes stay visible."""
    step = step or STEP_DB
    if x is None or x == float("-inf") or x < -120:
        return "-inf"
    return f"{round(x / step) * step:.1f}"


def bar(level_db, floor=-48.0, ceil=-6.0):
    """Level meter glyph. RMS of real material sits between about -48 and -6 dB, so that's the scale."""
    if level_db is None or level_db <= floor:
        return BARS[0]
    return BARS[max(1, min(len(BARS) - 1, round((level_db - floor) / (ceil - floor) * (len(BARS) - 1))))]


def probe(path):
    rc, out, err = run([tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format",
                        "-show_streams", "-select_streams", "a:0", path])
    if rc:
        raise SystemExit(f"soundiff: can't read {path}: {err.strip()[-300:]}")
    info = json.loads(out)
    if not info.get("streams"):
        raise SystemExit(f"soundiff: no audio stream in {path}")
    return info["format"], info["streams"][0]


def audio_hash(path):
    """Hash of the decoded samples: unchanged means only tags or container details changed."""
    rc, out, _ = run([tool("ffmpeg"), "-v", "error", "-i", path, "-map", "0:a:0", "-f", "hash",
                      "-hash", "sha256", "-"])
    m = re.search(r"SHA256=([0-9a-f]+)", out)
    return m.group(1)[:12] if m else "?"


BANDS = (("low", "lowpass=f=250"), ("mid", "highpass=f=250,lowpass=f=4000"), ("high", "highpass=f=4000"))


def astats_logs(err):
    """Summaries of the named astats filters, as {name: {"Overall" or "Channel: N": {key: value}}}."""
    found, section = {}, {}
    for name, text in re.findall(r"^\[astats@(\w+) @ [^\]]+\] (.*?)\s*$", err, re.M):
        if text == "Overall" or text.startswith("Channel: "):
            section[name] = found.setdefault(name, {}).setdefault(text, {})
            continue
        key, _, value = text.partition(": ")
        try:
            section.setdefault(name, {})[key] = float(value)
        except ValueError:
            pass
    return found


def analyse(path, step, rate):
    """One decode at the file's own rate (resampling would overshoot peaks): loudness (EBU R128),
    silence edges, overall stats, frequency bands and per-slice levels."""
    n = max(1, int(round(step * rate)))
    bands = "".join(f"[{name}]{chain},astats@{name}=measure_perchannel=none,anullsink;" for name, chain in BANDS)
    graph = (f"[0:a:0]asplit=6[a][b][c][low][mid][high];"
             f"[a]ebur128=peak=true,anullsink;"
             f"[b]silencedetect=n=-50dB:d=0.05,astats@all=measure_perchannel=RMS_level,anullsink;"
             f"{bands}"
             f"[c]pan=mono|c0=0.5*c0+0.5*c1,asetnsamples=n={n}:p=0,"
             f"astats=metadata=1:reset=1:measure_perchannel=none,"
             f"ametadata=print:file=-[out]")  # one print step: chained prints only keep the last
    cmd = lambda g: [tool("ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-filter_complex", g,
                     "-map", "[out]", "-f", "null", "-"]
    rc, out, err = run(cmd(graph))
    if rc:
        # mono input: the pan filter only needs channel 0
        graph = graph.replace("pan=mono|c0=0.5*c0+0.5*c1", "pan=mono|c0=c0")
        rc, out, err = run(cmd(graph))
        if rc:
            raise SystemExit(f"soundiff: ffmpeg failed on {path}: {err.strip()[-300:]}")

    slices, cur = [], {}
    for line in out.splitlines():
        m = re.match(r"frame:\d+\s+pts:\d+\s+pts_time:([\d.]+)", line)
        if m:
            cur = {"t": float(m.group(1))}
            slices.append(cur)
            continue
        m = re.match(r"lavfi\.astats\.Overall\.(RMS|Peak)_level=(\S+)", line)
        if m and cur is not None:
            v = float(m.group(2)) if m.group(2) not in ("-inf", "inf", "nan") else None
            cur[m.group(1).lower()] = v

    def last(pattern):
        found = re.findall(pattern, err)
        return float(found[-1]) if found else None

    loud = dict(lufs=last(r"I:\s+(-?[\d.]+) LUFS"), lra=last(r"LRA:\s+(-?[\d.]+) LU"),
                true_peak=last(r"Peak:\s+(-?[\d.]+) dBFS"))
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: (-?[\d.]+)", err)]
    logs = astats_logs(err)
    overall = logs.get("all", {}).get("Overall", {})
    stats = dict(peak=overall.get("Peak level dB"), dc=overall.get("DC offset"),
                 clipped=overall.get("Peak count"),
                 bands={name: logs.get(name, {}).get("Overall", {}).get("RMS level dB") for name, _ in BANDS},
                 channels=[logs["all"][k].get("RMS level dB") for k in sorted(
                     (k for k in logs.get("all", {}) if k.startswith("Channel: ")), key=lambda k: int(k[9:]))])
    return slices, loud, starts, ends, stats


def describe(path):
    global STEP_DB
    fmt, st = probe(path)
    # Lossy codecs shift levels by fractions of a dB on every re-encode; 1 dB steps hide that noise.
    STEP_DB = 0.5 if st.get("codec_name", "").startswith(("pcm", "flac", "alac", "wavpack", "ape")) else 1.0
    duration = float(st.get("duration") or fmt.get("duration") or 0)
    step = slice_seconds(duration)
    slices, loud, starts, ends, stats = analyse(path, step, int(st.get("sample_rate") or 44100))
    lines = []
    bits = st.get("bits_per_raw_sample") or st.get("bits_per_sample") or "-"
    rate = int(fmt.get("bit_rate") or 0) // 1000
    lines.append(f"format   {fmt.get('format_name', '?')} {st.get('codec_name', '?')} "
                 f"{st.get('sample_rate', '?')} Hz {st.get('channels', '?')} ch "
                 f"{bits if bits not in ('0', 0) else '-'} bit {rate} kbps")
    lines.append(f"duration {duration:.3f} s")
    tags = {**(fmt.get("tags") or {}), **(st.get("tags") or {})}
    for k in sorted(tags, key=str.lower):
        if k.lower() not in ("encoder", "encoded_by", "creation_time"):  # change on every save
            lines.append(f"tag      {k.lower()}={tags[k]}")
    lines.append(f"audio    sha256:{audio_hash(path)}")
    lines.append(f"loudness {db(loud['lufs'])} LUFS, range {db(loud['lra'])} LU, true peak {db(loud['true_peak'])} dBTP")
    lead = ends[0] if starts and starts[0] <= 0.01 and ends else 0.0
    tail = duration - starts[-1] if starts and (len(ends) < len(starts) or (ends and ends[-1] >= duration - 0.01)) else 0.0
    clipped = int(stats["clipped"] or 0) if stats["peak"] is not None and stats["peak"] >= -0.01 else 0
    lines.append(f"edges    silence at start {lead:.2f} s, at end {max(tail, 0):.2f} s")
    b = stats["bands"]  # RMS per band: an EQ, filter or muffled re-record moves these
    lines.append(f"bands    low {db(b['low']):>6}  mid {db(b['mid']):>6}  high {db(b['high']):>6} dB")
    ch = stats["channels"]
    if len(ch) > 1:  # balance per channel: a hard pan or a dead side shows up here
        names = ("L", "R") if len(ch) == 2 else [str(i + 1) for i in range(len(ch))]
        lines.append("channels " + "  ".join(f"{n} {db(v):>6}" for n, v in zip(names, ch)))
    audible = [v for v in ch if v is not None and v > -90]
    silent = [str(i + 1) for i, v in enumerate(ch) if audible and (v is None or v <= -90)]
    lines.append(f"warnings " + (", ".join(w for w in (
        f"{clipped} clipped sample{'s' if clipped != 1 else ''}" if clipped else "",
        f"DC offset {stats['dc']:.3f}" if stats["dc"] and abs(stats["dc"]) > 0.01 else "",
        f"silent channel {', '.join(silent)}" if silent else "",
    ) if w) or "none"))
    # whole-file envelope at a glance, then one line per time slice
    env = [s.get("rms") for s in slices]
    k = max(1, len(env) // 60 + (len(env) % 60 > 0))
    lines.append("envelope " + "".join(bar(max((x for x in env[i:i + k] if x is not None), default=None))
                                       for i in range(0, len(env), k)))
    for s in slices:
        t = s["t"]
        lines.append(f"@{int(t // 60):02d}:{t % 60:06.3f}  {bar(s.get('rms'))} rms {db(s.get('rms')):>6}  "
                     f"peak {db(s.get('peak')):>6}")
    return "\n".join(lines) + "\n"


def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, capture_output=True, text=True).stdout.strip()


def install(global_):
    fwd = lambda p: p.replace("\\", "/")  # git runs textconv through sh, also on Windows
    cmd = f'"{fwd(sys.executable)}" "{fwd(os.path.abspath(__file__))}"'
    if os.environ.get("FFMPEG"):
        cmd = f'FFMPEG="{fwd(os.environ["FFMPEG"])}" {cmd}'
    if not shutil.which(tool("ffmpeg")) and not os.path.isfile(tool("ffmpeg")):
        sys.exit("soundiff: ffmpeg not found. Install it (ffmpeg.org) or set FFMPEG=/path/to/ffmpeg first.")
    scope = ["--global"] if global_ else []
    git("config", *scope, "diff.audio.textconv", cmd)
    git("config", *scope, "diff.audio.cachetextconv", "true")
    if global_:
        home = os.environ.get("HOME") or os.path.expanduser("~")  # git's idea of home, also on Windows
        path = git("config", "--global", "core.attributesFile", check=False)
        if not path:
            path = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "git", "attributes")
        if path.startswith("~"):
            path = home + path[1:]
        os.makedirs(os.path.dirname(path), exist_ok=True)
    else:
        path = os.path.join(git("rev-parse", "--show-toplevel"), ".gitattributes")
    existing = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    have = set(existing.splitlines())
    add = [f"*.{e} diff=audio" for e in EXTENSIONS if f"*.{e} diff=audio" not in have]
    if add:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(("\n" if existing and not existing.endswith("\n") else "") + "\n".join(add) + "\n")
    print(f"soundiff installed.\n  textconv:   {cmd}\n  attributes: {path}\nTry: git log -p -- '*.wav'")


def main(argv):
    if argv[:1] == ["--version"]:
        print(f"soundiff {__version__}")
    elif argv[:1] == ["--install"]:
        install("--global" in argv)
    elif len(argv) == 1 and not argv[0].startswith("-"):
        sys.stdout.buffer.write(describe(argv[0]).encode("utf-8"))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
