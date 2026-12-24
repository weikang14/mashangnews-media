#!/usr/bin/env python3
"""人物照工具（2026-12-24 用户要求）。输出 1080x1000，直接给 v4_card 当照片用。

  预留位置：python3 tools/person_photo.py placeholder 阿斯拉夫 out.jpg
  合成照片：python3 tools/person_photo.py fit 照片.jpg out.jpg --chin 0.64 [--x 0.3]
    --chin：下巴在原图高度的比例；会缩放到下巴不低于 y=680，脸不会被导语条（约 y=760）挡住。
"""
import argparse
import glob
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, CHIN = 1080, 1000, 680


def font(size):
    for pat in ("*CJK*Bold*", "*CJK*", "*wqy*", "*Noto*SC*"):
        hits = sorted(glob.glob(f"/usr/share/fonts/**/{pat}", recursive=True))
        if hits:
            return ImageFont.truetype(hits[0], size)
    raise SystemExit("找不到中文字体")


def placeholder(name):
    im = Image.new("RGB", (W, H), (58, 64, 74))
    d = ImageDraw.Draw(im)
    d.ellipse((410, 150, 670, 440), fill=(104, 112, 124))
    d.rounded_rectangle((290, 480, 790, 1000), 190, fill=(104, 112, 124))
    for y, text, size in ((520, "人物照预留位置", 50), (592, name, 74)):
        f = font(size)
        d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill="white")
    return im


def fit(im, chin, x=0.3):
    im = ImageOps.exif_transpose(im).convert("RGB")
    s = min(CHIN / (im.height * chin), max(W / im.width, H / im.height))
    im = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
    left = round((W - im.width) * (x if im.width < W else 0.5))
    if im.width >= W and im.height >= H:
        return im.crop((-left, 0, -left + W, H))
    # 空位用照片边缘颜色补，模糊后再盖上照片
    base = Image.new("RGB", (W, H))
    base.paste(im.crop((0, 0, 6, im.height)).resize((W, im.height)), (0, 0))
    r = max(0, left + im.width)
    if r < W:
        base.paste(im.crop((im.width - 6, 0, im.width, im.height)).resize((W - r, im.height)), (r, 0))
    if im.height < H:
        base.paste(base.crop((0, im.height - 4, W, im.height)).resize((W, H - im.height)), (0, im.height))
    base = base.filter(ImageFilter.GaussianBlur(24))
    mask = Image.new("L", im.size, 255)
    if im.width < W:  # 左右边缘渐变，看不出接缝
        md = ImageDraw.Draw(mask)
        for i in range(70):
            v = round(255 * i / 70)
            md.line((i, 0, i, im.height), fill=v)
            md.line((im.width - 1 - i, 0, im.width - 1 - i, im.height), fill=v)
    base.paste(im, (left, 0), mask)
    return base


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("placeholder"); a.add_argument("name"); a.add_argument("out")
    b = sub.add_parser("fit"); b.add_argument("photo"); b.add_argument("out")
    b.add_argument("--chin", type=float, required=True); b.add_argument("--x", type=float, default=0.3)
    o = p.parse_args(argv)
    im = placeholder(o.name) if o.cmd == "placeholder" else fit(Image.open(o.photo), o.chin, o.x)
    im.save(o.out, quality=95, subsampling=0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
