"""Runs inside GitHub Actions: download the photos listed in fetch/<batch>.txt into photos/<batch>/.

Request file, one photo per line (blank lines and # comments ignored):
    <name> <image-url> [referer-url]
name: letters, digits, - and _ (max 40). The photo is saved as photos/<batch>/<name>.jpg
(RGB JPEG, long side at most 2400 px; a name ending in "_full" keeps up to 6000 px, for photos
that must be cropped to one person) and photos/<batch>/result.json reports each item:
    {"<name>": {"ok": true, "width": .., "height": .., "source": url}
     "<name>": {"ok": false, "error": "..."}}
Photos given as a Wikimedia Commons Special:FilePath url also report "commons": licence, author, date and
original size from the file page, so the licence can be checked before the photo is used.
The request file is deleted once processed.
"""
from __future__ import annotations

import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, UnidentifiedImageError

NAME = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
MAX_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2400
FULL_MAX_SIDE = 6000  # names ending in _full: keep detail for cropping one person out
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")
# Wikimedia answers a browser-like UA from GitHub runners with HTTP 429; its policy asks
# automated clients for a descriptive UA with a contact URL.
WIKI_UA = "MashangNewsPhotoFetcher/1.0 (https://github.com/weikang14/mashangnews-media)"


def parse_request(text: str) -> list[tuple[str | None, str | None, str | None]]:
    items = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        name, url = parts[0], parts[1] if len(parts) > 1 else ""
        referer = parts[2] if len(parts) > 2 else None
        items.append((name if NAME.match(name) else None,
                      url if url.startswith(("http://", "https://")) else None, referer))
    return items


def download(url: str, referer: str | None) -> bytes:
    ua = WIKI_UA if re.search(r"(^|\.)(wikimedia|wikipedia)\.org$", urllib.parse.urlsplit(url).hostname or "") else UA
    headers = {"User-Agent": ua, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ctype = r.headers.get("Content-Type", "")
            if not ctype.startswith("image/"):
                raise ValueError(f"not an image ({ctype or 'no content-type'}) — give the direct image url")
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise ValueError(f"HTTP {e.code} (site may block hotlinking — try a referer or another source)") from e
    except urllib.error.URLError as e:
        raise ValueError(f"download failed: {e.reason}") from e
    if len(data) > MAX_BYTES:
        raise ValueError("larger than 15 MB")
    return data


def to_jpeg(data: bytes, max_side: int = MAX_SIDE) -> tuple[bytes, int, int]:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError("not a readable image") from e
    img = img.convert("RGB")
    if max(img.size) > max_side:
        img.thumbnail((max_side, max_side), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue(), img.width, img.height


def commons_info(url: str) -> dict | None:
    """Licence, author, date and original size of a Commons Special:FilePath url; None for other urls."""
    parts = urllib.parse.urlsplit(url)
    prefix = "/wiki/Special:FilePath/"
    if parts.hostname != "commons.wikimedia.org" or not parts.path.startswith(prefix):
        return None
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "prop": "imageinfo", "iiprop": "extmetadata|size", "redirects": 1,
        "titles": "File:" + urllib.parse.unquote(parts.path[len(prefix):])})
    req = urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + query, headers={"User-Agent": WIKI_UA})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            page = next(iter(json.load(r)["query"]["pages"].values()))
        info = page["imageinfo"][0]
        meta = {k: re.sub(r"<[^>]+>", "", str(v.get("value", ""))).strip()[:300]
                for k, v in info.get("extmetadata", {}).items()}
    except (OSError, ValueError, KeyError, IndexError, StopIteration) as e:
        return {"error": f"licence lookup failed: {e}"}
    return {"license": meta.get("LicenseShortName", ""), "author": meta.get("Artist", ""),
            "date": meta.get("DateTimeOriginal", ""), "description": meta.get("ImageDescription", ""),
            "width": info.get("width"), "height": info.get("height")}


def process_batch(repo: Path, req: Path) -> None:
    batch = req.stem
    out = repo / "photos" / batch
    out.mkdir(parents=True, exist_ok=True)
    result: dict[str, dict] = {}
    for name, url, referer in parse_request(req.read_text(encoding="utf-8")):
        if not name:
            continue
        if not url:
            result[name] = {"ok": False, "error": "url must start with http:// or https://"}
            continue
        try:
            jpg, w, h = to_jpeg(download(url, referer), FULL_MAX_SIDE if name.endswith("_full") else MAX_SIDE)
            (out / f"{name}.jpg").write_bytes(jpg)
            result[name] = {"ok": True, "width": w, "height": h, "source": url}
            commons = commons_info(url)
            if commons:
                result[name]["commons"] = commons
        except ValueError as e:
            result[name] = {"ok": False, "error": str(e), "source": url}
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    req.unlink()


def process_all(repo: Path) -> None:
    for req in sorted((repo / "fetch").glob("*.txt")):
        if NAME.match(req.stem):
            process_batch(repo, req)


if __name__ == "__main__":
    process_all(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("."))
