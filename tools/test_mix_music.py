"""Run: python3 -m pytest -q tools/test_mix_music.py"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from mix_music import mix, pick_track  # noqa: E402


def _probe(p: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name:format=duration", "-of", "json", str(p)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def _silent_reel(p: Path, secs: float = 6.0) -> Path:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=navy:s=1080x1920:d={secs}",
                    "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-shortest",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(p)], check=True)
    return p


def _track(p: Path, secs: float, freq: int = 440) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency={freq}:duration={secs}", "-ac", "2", str(p)], check=True)
    return p


@pytest.fixture
def music(tmp_path):
    d = tmp_path / "music"
    _track(d / "warm" / "a.mp3", 3.0, 440)      # shorter than the reel -> must loop
    _track(d / "warm" / "b.mp3", 20.0, 550)
    _track(d / "calm" / "c.mp3", 20.0, 330)
    return d


def test_mix_keeps_video_length_and_adds_music(tmp_path, music):
    reel = _silent_reel(tmp_path / "reel.mp4", 6.0)
    out = tmp_path / "out.mp4"
    track = mix(reel, out, music, "warm", seed="20261208-test")
    info = _probe(out)
    kinds = {s["codec_type"]: s["codec_name"] for s in info["streams"]}
    assert kinds == {"video": "h264", "audio": "aac"}
    assert abs(float(info["format"]["duration"]) - 6.0) < 0.15
    assert track.parent.name == "warm"
    # audio is not silent
    vol = subprocess.run(["ffmpeg", "-i", str(out), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    mean = float(vol.split("mean_volume:")[1].split("dB")[0])
    assert mean > -40


def test_pick_is_stable_per_seed_and_respects_mood(music):
    a = pick_track(music, "warm", "key-1")
    assert a == pick_track(music, "warm", "key-1")
    assert pick_track(music, "calm", "key-1").parent.name == "calm"


def test_missing_mood_falls_back_to_any_track(music):
    assert pick_track(music, "sad", "k").suffix == ".mp3"


def test_no_music_raises(tmp_path):
    (tmp_path / "music").mkdir()
    with pytest.raises(FileNotFoundError, match="music"):
        pick_track(tmp_path / "music", "warm", "k")
