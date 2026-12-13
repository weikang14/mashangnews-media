"""Add Wei Kang's cloned-voice narration to a 马上知 Reel (settings agreed 2026-12-13).

Step 1 - prep: turn the raw VoiceStudio clips into one cleaned clip per scene, stretch the
reel spec so each scene is long enough for its line, and build the narration track.

    python3 tools/voiceover.py prep reel.json reel_voice.json voice.wav \
        --clip c1.wav:2 --clip c2.wav:2 --clip c3.wav:1

  Each --clip is a raw WAV from VoiceStudio and how many scene lines it holds. Lines inside
  one clip must be separated by a blank line (paragraph_gap_ms ~600) so they can be split
  at the gaps. Total lines = number of scenes + 1 (the last line is read on the end card).

Step 2 - render the silent reel from reel_voice.json with reel_v4.py (needs per-scene "dur").

Step 3 - mix: narration on top, background music under it.

    python3 tools/voiceover.py mix silent.mp4 voice.wav out.mp4 --mood warm --seed <batch-name>

Processing (all agreed by ear with Wei Kang): light EQ/de-ess/compress, silence between
words gated, tempo 1.25x and pitch +1 semitone (formant kept), loudness -16 LUFS; music
levelled to -16 LUFS then -6 dB, lightly ducked under the voice.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mix_music import pick_track  # noqa: E402

TEMPO = 1.25
SEMITONES = 1.0
LEAD = 0.25          # voice starts this long after a scene begins
END_LEAD = 0.6       # on the end card, wait for the yellow line to appear
TAIL = 0.30          # room left after each line
DEFAULT_DUR = {"hook": 2.4, "number": 3.2, "facts": 3.6, "impact": 3.4}
END_DUR = 3.4
LIGHT_EQ = ("highpass=f=90,equalizer=f=450:width_type=q:w=1.0:g=-3,"
            "equalizer=f=1000:width_type=q:w=1.4:g=-1.5,equalizer=f=3000:width_type=q:w=1.0:g=4,"
            "equalizer=f=5000:width_type=q:w=1.2:g=2,deesser=i=0.4,"
            "acompressor=threshold=-22dB:ratio=2.5:attack=5:release=60:makeup=1.5")
SR = 48000


def run(*args):
    subprocess.run(list(args), check=True)


def ffmpeg_af(src, dst, af):
    run("ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ar", str(SR), "-ac", "1", str(dst))


def frame_rms(x, sr, ms=10):
    f = int(sr * ms / 1000)
    n = len(x) // f
    return np.array([np.sqrt(np.mean(x[i * f:(i + 1) * f] ** 2)) for i in range(n)]) + 1e-9, f


def gate(x, sr, rel_db=30.0, floor_db=-45.0):
    """Keep speech, push everything 30 dB under the speech level down by 45 dB."""
    r, f = frame_rms(x, sr)
    d = 20 * np.log10(r)
    speech = np.median(d[d > np.percentile(d, 40)])
    on = d > speech - rel_db
    g = np.zeros(len(r))
    for i in np.where(on)[0]:
        g[max(0, i - 2):i + 7] = 1.0
    g = np.maximum(g, 10 ** (floor_db / 20))
    gs = np.repeat(g, f)
    gs = np.concatenate([gs, np.full(len(x) - len(gs), gs[-1] if len(gs) else 1.0)])
    a_att, a_rel = np.exp(-1 / (0.005 * sr)), np.exp(-1 / (0.08 * sr))
    out = np.empty_like(gs)
    prev = gs[0]
    for i, v in enumerate(gs):
        a = a_att if v > prev else a_rel
        prev = a * prev + (1 - a) * v
        out[i] = prev
    return x * out


def trim(x, sr, thr=1e-3):
    r, f = frame_rms(x, sr)
    idx = np.where(r > thr)[0]
    if not len(idx):
        return x
    return x[max(0, idx[0] - 2) * f:min(len(x), (idx[-1] + 4) * f)]


def split(x, sr, parts):
    """Split at the (parts-1) longest quiet runs."""
    if parts == 1:
        return [trim(x, sr)]
    r, f = frame_rms(x, sr)
    quiet = r < 1e-3
    runs, s = [], None
    for i, q in enumerate(list(quiet) + [False]):
        if q and s is None:
            s = i
        if not q and s is not None:
            if 0.05 * len(r) < s and i < 0.95 * len(r):
                runs.append((i - s, (s + i) // 2))
            s = None
    if len(runs) < parts - 1:
        sys.exit(f"found {len(runs)} gaps, need {parts - 1}: regenerate with blank lines between lines")
    cuts = sorted(c for _, c in sorted(runs, reverse=True)[:parts - 1])
    bounds = [0] + [c * f for c in cuts] + [len(x)]
    return [trim(x[bounds[k]:bounds[k + 1]], sr) for k in range(parts)]


def loudnorm_linear(src, dst, target=-16.0):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af",
                          f"loudnorm=I={target}:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    j = json.loads(out[out.rindex("{"):out.rindex("}") + 1])
    af = (f"loudnorm=I={target}:TP=-1.5:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    run("ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ar", "44100", str(dst))


def prep(a):
    tmp = Path(tempfile.mkdtemp(prefix="vo_"))
    segs = []
    for spec in a.clip:
        path, _, n = spec.rpartition(":")
        if not path:
            path, n = n, "1"
        ffmpeg_af(path, tmp / "eq.wav", LIGHT_EQ)
        x, sr = sf.read(tmp / "eq.wav")
        segs += split(gate(x, sr), sr, int(n))
    reel = json.loads(Path(a.spec).read_text())
    if len(segs) != len(reel["scenes"]) + 1:
        sys.exit(f"{len(segs)} lines but {len(reel['scenes'])} scenes + end card")
    fx = f"rubberband=tempo={TEMPO}:pitch={2 ** (SEMITONES / 12):.5f}:formant=preserved:pitchq=quality"
    lines = []
    for k, s in enumerate(segs):
        sf.write(tmp / f"s{k}.wav", s, SR)
        ffmpeg_af(tmp / f"s{k}.wav", tmp / f"t{k}.wav", fx)
        y, _ = sf.read(tmp / f"t{k}.wav")
        lines.append(y)
    t, starts = 0.0, []
    for sc, y in zip(reel["scenes"], lines):
        sc["dur"] = round(max(DEFAULT_DUR[sc["type"]], len(y) / SR + LEAD + TAIL), 2)
        starts.append(t + LEAD)
        t += sc["dur"]
    reel["end_dur"] = round(max(END_DUR, len(lines[-1]) / SR + END_LEAD + TAIL), 2)
    starts.append(t + END_LEAD)
    total = t + reel["end_dur"]
    track = np.zeros(int(total * SR) + SR)
    for st, y in zip(starts, lines):
        i = int(st * SR)
        track[i:i + len(y)] += y
    sf.write(tmp / "voice_raw.wav", track[:int(total * SR)], SR)
    loudnorm_linear(tmp / "voice_raw.wav", a.voice)
    Path(a.out_spec).write_text(json.dumps(reel, ensure_ascii=False))
    print(json.dumps({"scenes": [sc["dur"] for sc in reel["scenes"]], "end": reel["end_dur"],
                      "total": round(total, 2)}, ensure_ascii=False))


def mix(a):
    tmp = Path(tempfile.mkdtemp(prefix="vom_"))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                "default=nw=1:nk=1", a.reel], capture_output=True, text=True).stdout)
    music_dir = Path(__file__).resolve().parent.parent / "music"
    track = pick_track(music_dir, a.mood, a.seed or Path(a.reel).name)
    run("ffmpeg", "-v", "error", "-y", "-stream_loop", "-1", "-i", str(track), "-t", f"{dur:.3f}", "-af",
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={dur - 1.5:.2f}:d=1.5,aresample=44100,"
        "aformat=channel_layouts=stereo", str(tmp / "m.wav"))
    loudnorm_linear(tmp / "m.wav", tmp / "mn.wav")
    fc = ("[1:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[v][sc];"
          "[2:a]volume=-6dB[ml];[ml][sc]sidechaincompress=threshold=0.06:ratio=2.5:attack=40:release=400:makeup=1[m];"
          "[v][m]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89[a]")
    run("ffmpeg", "-v", "error", "-y", "-i", a.reel, "-i", a.voice, "-i", str(tmp / "mn.wav"),
        "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-ar", "44100", "-movflags", "+faststart", a.out)
    print(f"music: {track.name}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("spec")
    p.add_argument("out_spec")
    p.add_argument("voice")
    p.add_argument("--clip", action="append", required=True, help="raw.wav:N lines")
    m = sub.add_parser("mix")
    m.add_argument("reel")
    m.add_argument("voice")
    m.add_argument("out")
    m.add_argument("--mood", default="warm", choices=["warm", "calm"])
    m.add_argument("--seed", default="")
    a = ap.parse_args()
    prep(a) if a.cmd == "prep" else mix(a)


if __name__ == "__main__":
    main()
