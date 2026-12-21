"""马上知 v5 数字主导图卡（2026-12-19 起一周对比用的「新版」），1080x1350。

Usage: python3 tools/card_v5.py spec.json card.jpg

spec keys:
  tag       左上角斜红标签，例如 "防骗 · 霹雳太平"
  big       超大数字，例如 "86万"、"3县"（建议 2–4 个字）
  big_unit  数字下面一行，例如 "令吉被骗走"
  line1     黄底标题，例如 "78岁老妇 一个月提款12次"
  line2     白字补充，例如 "有人冒充中国公安打电话恐吓"
  bar       底部黄条，跟旧版一样：两项列表用红点隔开，例如 ["接到来电先挂断", "再打给警方查证"]；
            也可以只给一句字串
  color     数字颜色：red（突发、防骗）、yellow（民生、天气）、blue（体育、娱乐），默认 red
  photo     可选：现场照片路径，会调暗后铺满当背景
"""
from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

W, H = 1080, 1350
COLORS = {"red": (215, 38, 30), "yellow": (255, 212, 0), "blue": (30, 136, 229)}
YEL, BLK, WHT, RED = (255, 212, 0), (14, 14, 14), (255, 255, 255), (215, 38, 30)
LOGO = Path(__file__).parent / "assets" / "logo.png"
# 主文字跟斜红标签同一个粗细：用 Bold，不用 Black（2026-12-20 用户要求「字不要太粗，跟标签差不多」）
FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
]


def _font_path() -> str:
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    found = glob.glob("/usr/share/fonts/**/NotoSansCJK*Bold*.tt*", recursive=True) or \
        glob.glob("/usr/share/fonts/**/wqy-zenhei.ttc", recursive=True)
    if not found:
        raise SystemExit("找不到中文字体（Noto Sans CJK 或 WenQuanYi）")
    return found[0]


FONT = _font_path()


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, size)


def fit(draw: ImageDraw.ImageDraw, text: str, size: int, max_w: int, stroke: int = 0) -> int:
    while size > 20 and draw.textlength(text, font=font(size)) + 2 * stroke > max_w:
        size -= 4
    return size


def write(d, xy, text, size, fill, stroke=0, sc=None, anchor="mm"):
    d.text(xy, text, font=font(size), fill=fill, stroke_width=stroke, stroke_fill=sc or fill, anchor=anchor)


RIBBON_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
]


def ribbon(tag: str) -> Image.Image:
    """旧版那种斜红标签：粗体（不用 Black、不加描边）、字距拉开，3 倍大画好再缩小，字边才清楚。"""
    k = 3
    w, h = 600 * k, 72 * k
    rf = next((p for p in RIBBON_FONTS if Path(p).exists()), FONT)
    r = Image.new("RGBA", (w, h), RED + (255,))
    d = ImageDraw.Draw(r)
    size, gap = 40 * k, 6 * k
    f = ImageFont.truetype(rf, size)
    while size > 20 * k and sum(d.textlength(c, font=f) for c in tag) + gap * (len(tag) - 1) > w - 80 * k:
        size -= 2 * k
        f = ImageFont.truetype(rf, size)
    total = sum(d.textlength(c, font=f) for c in tag) + gap * (len(tag) - 1)
    x = (w - total) / 2
    for c in tag:
        # 没有 Noto 粗体时（只有文泉驿常规体），加一点描边补回粗细
        sw = 0 if "Noto" in rf else k
        d.text((x, h / 2), c, font=f, fill=WHT, anchor="lm", stroke_width=sw, stroke_fill=WHT)
        x += d.textlength(c, font=f) + gap
    r = r.rotate(8, expand=True, resample=Image.BICUBIC)
    return r.resize((r.width // k, r.height // k), Image.LANCZOS)


def fade_to_black(im: Image.Image) -> Image.Image:
    """最下面跟旧版一样：从 640px 开始渐暗，下段是一整块实心黑（2026-12-21 用户要求）。
    旧版 CSS：top 640、高 710，0% 透明 → 45% 0.9 → 65% 起全黑。
    FB 电脑版用图里的颜色补大图左右空白，下段实心黑让两边补成黑色，不会变黄。"""
    top, span = 640, 710
    ov = Image.new("L", (1, span))
    for y in range(span):
        t = y / span
        a = 0.9 * t / 0.45 if t < 0.45 else (0.9 + 0.1 * (t - 0.45) / 0.2 if t < 0.65 else 1.0)
        ov.putpixel((0, y), int(255 * min(a, 1.0)))
    mask = Image.new("L", (W, H), 0)
    mask.paste(ov.resize((W, span)), (0, top))
    return Image.composite(Image.new("RGB", (W, H), BLK), im, mask)


BAR_FONTS = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Black.ttc",
]


def bottom_bar(d: ImageDraw.ImageDraw, bar) -> None:
    """跟旧版 v4 一样的底部黄条：高 110、40px 特粗黑字，两项之间一个红点、间距 22。"""
    items = [bar] if isinstance(bar, str) else [x for x in bar if x]
    d.rectangle([0, H - 110, W, H], fill=YEL)
    fp = next((p for p in BAR_FONTS if Path(p).exists()), FONT)
    size, gap, dot = 40, 22, "●"
    while True:
        f = ImageFont.truetype(fp, size)
        parts = []
        for i, t in enumerate(items):
            if i:
                parts.append((dot, RED))
            parts.append((t, BLK))
        total = sum(d.textlength(t, font=f) for t, _ in parts) + gap * (len(parts) - 1)
        if total <= W - 80 or size <= 24:
            break
        size -= 2
    x, y = (W - total) / 2, H - 55
    for t, col in parts:
        d.text((x, y), t, font=f, fill=col, anchor="lm")
        x += d.textlength(t, font=f) + gap


def make_card(spec: dict, out: Path) -> None:
    accent = COLORS.get(spec.get("color", "red"), COLORS["red"])
    im = Image.new("RGB", (W, H), BLK)
    if spec.get("photo"):
        ph = Image.open(spec["photo"]).convert("RGB")
        s = max(W / ph.width, H / ph.height)
        ph = ph.resize((int(ph.width * s) + 1, int(ph.height * s) + 1), Image.LANCZOS)
        l, t = (ph.width - W) // 2, (ph.height - H) // 2
        im = ImageEnhance.Brightness(ph.crop((l, t, l + W, t + H))).enhance(0.35)
    else:
        d = ImageDraw.Draw(im)
        for i in range(-H, W, 60):
            d.line([(i, 0), (i + H, H)], fill=(24, 24, 24), width=18)
    im = fade_to_black(im)
    rb = ribbon(spec["tag"])
    im.paste(rb, (-60, 40), rb)
    if LOGO.exists():
        lg = Image.open(LOGO).convert("RGBA").resize((108, 108))
        m = Image.new("L", (108, 108), 0)
        ImageDraw.Draw(m).ellipse([0, 0, 107, 107], fill=255)
        im.paste(lg, (W - 152, 36), m)
    d = ImageDraw.Draw(im)
    # 只给压在照片上的大数字和下一行留细黑边（为了看得清），不再加同色描边加粗
    write(d, (W // 2, 520), spec["big"], fit(d, spec["big"], 330, 960, 4), accent, stroke=4, sc=BLK)
    write(d, (W // 2, 730), spec["big_unit"], fit(d, spec["big_unit"], 96, 960, 2), WHT, stroke=2, sc=BLK)
    d.rectangle([60, 830, W - 60, 960], fill=YEL)
    write(d, (W // 2, 895), spec["line1"], fit(d, spec["line1"], 72, W - 160), BLK)
    if spec.get("line2"):
        write(d, (W // 2, 1040), spec["line2"], fit(d, spec["line2"], 58, W - 120, 1), WHT, stroke=1, sc=BLK)
    bottom_bar(d, spec["bar"])
    im.save(out, "JPEG", quality=95, subsampling=0)


if __name__ == "__main__":
    make_card(json.load(open(sys.argv[1], encoding="utf-8")), Path(sys.argv[2]))
