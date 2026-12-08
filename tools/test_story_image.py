"""Run: python3 -m pytest -q tools/test_story_image.py"""
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from story_image import make_story  # noqa: E402


def test_story_is_9_16_with_card_centered(tmp_path):
    Image.new("RGB", (1080, 1350), (255, 210, 0)).save(tmp_path / "card.jpg")
    Image.new("RGB", (1600, 1000), (30, 60, 120)).save(tmp_path / "photo.jpg")
    make_story(tmp_path / "card.jpg", tmp_path / "photo.jpg", tmp_path / "story.jpg")
    s = Image.open(tmp_path / "story.jpg")
    assert s.size == (1080, 1920) and s.format == "JPEG"
    r, g, b = s.getpixel((540, 960))          # card in the middle
    assert r > 200 and g > 170 and b < 80
    r, g, b = s.getpixel((540, 100))          # dark blurred background above it
    assert max(r, g, b) < 80
