"""Mix a background track into a (silent) 马上知 Reel.

Usage:
    python3 tools/mix_music.py reel.mp4 out.mp4 --mood warm --seed 20261208-南北大道

Tracks live in music/<mood>/ (mp3, m4a, wav). mood: warm (default, gentle piano/acoustic)
or calm (quiet, low-key — floods, accidents, sad news). The same seed always picks the same
track, so a re-render does not change the music. Short tracks loop; the track fades in and out
and is levelled to about -18 LUFS. The video stream is copied untouched.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

AUDIO_EXT = {".mp3", ".m4a", ".mp4", ".wav", ".aac", ".ogg"}  # .mp4: audio tracks exported as mp4


def _tracks(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() in AUDIO_EXT)


def pick_track(music_dir: Path, mood: str, seed: str) -> Path:
    tracks = _tracks(music_dir / mood) or _tracks(music_dir)
    if not tracks:
        raise FileNotFoundError(f"no music files under {music_dir} — add tracks to music/warm and music/calm")
    h = int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16)
    return tracks[h % len(tracks)]


def _duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                          "default=nw=1:nk=1", str(p)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def mix(reel: Path, out: Path, music_dir: Path, mood: str = "warm", seed: str = "") -> Path:
    track = pick_track(music_dir, mood, seed or reel.name)
    dur = _duration(reel)
    fade_out = min(1.2, dur / 4)
    af = (f"afade=t=in:st=0:d=0.5,afade=t=out:st={dur - fade_out:.2f}:d={fade_out:.2f},"
          "loudnorm=I=-18:TP=-2:LRA=11")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(reel), "-stream_loop", "-1", "-i", str(track),
                    "-t", f"{dur:.3f}", "-map", "0:v", "-map", "1:a", "-af", af, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", "-movflags", "+faststart",
                    str(out)], check=True)
    return track


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("reel", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--mood", default="warm", choices=["warm", "calm"])
    ap.add_argument("--seed", default="")
    ap.add_argument("--music-dir", type=Path, default=Path(__file__).resolve().parent.parent / "music")
    a = ap.parse_args()
    track = mix(a.reel, a.out, a.music_dir, a.mood, a.seed)
    print(f"music: {track.relative_to(a.music_dir)}")


if __name__ == "__main__":
    sys.exit(main())
