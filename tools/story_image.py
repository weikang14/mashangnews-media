"""Make a 1080x1920 story image: the 1080x1350 card on a blurred, darkened copy of the photo.

Usage: python3 tools/story_image.py card.jpg photo.jpg story.jpg
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

W, H = 1080, 1920


def make_story(card_path: Path, photo_path: Path, out: Path) -> None:
    card = Image.open(card_path).convert("RGB")
    photo = Image.open(photo_path).convert("RGB")
    scale = max(W / photo.width, H / photo.height)
    bg = photo.resize((int(photo.width * scale) + 1, int(photo.height * scale) + 1), Image.LANCZOS)
    left, top = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(30))
    bg = ImageEnhance.Brightness(bg).enhance(0.35)
    small = card.resize((960, round(card.height * 960 / card.width)), Image.LANCZOS)
    bg.paste(small, (60, (H - small.height) // 2))
    bg.save(out, "JPEG", quality=95, subsampling=0)


if __name__ == "__main__":
    make_story(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
