from pathlib import Path

from PIL import Image

from card_v5 import make_card

SPEC = {"tag": "防骗 · 霹雳太平", "big": "86万", "big_unit": "令吉被骗走",
        "line1": "78岁老妇 一个月提款12次", "line2": "有人冒充中国公安打电话恐吓",
        "bar": "接到「公安」来电 先挂断再报警", "color": "red"}


def test_card_size(tmp_path: Path):
    out = tmp_path / "card.jpg"
    make_card(SPEC, out)
    assert Image.open(out).size == (1080, 1350)


def test_long_text_and_photo(tmp_path: Path):
    photo = tmp_path / "p.jpg"
    Image.new("RGB", (1600, 900), (90, 120, 150)).save(photo)
    spec = dict(SPEC, line1="很长很长很长很长很长很长很长很长很长很长的标题", photo=str(photo), color="blue")
    out = tmp_path / "card.jpg"
    make_card(spec, out)
    assert Image.open(out).size == (1080, 1350)
