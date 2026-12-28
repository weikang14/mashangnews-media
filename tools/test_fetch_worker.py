"""Run: python3 -m pytest -q tools/test_fetch_worker.py"""
import io
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from fetch_worker import commons_info, parse_request, process_all  # noqa: E402


@pytest.fixture
def site(tmp_path):
    root = tmp_path / "site"
    root.mkdir()
    img = Image.new("RGB", (3000, 2000), (200, 50, 50))
    img.save(root / "big.png")
    Image.new("RGB", (800, 600), (0, 90, 0)).save(root / "small.jpg", quality=90)
    (root / "page.html").write_text("<html>not an image</html>")
    handler = partial(SimpleHTTPRequestHandler, directory=str(root))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_parse_request_lines():
    items = parse_request("# comment\nnanbei https://a.com/x.jpg\n\nflood\thttps://b.com/y.png https://b.com/news\n")
    assert items == [("nanbei", "https://a.com/x.jpg", None), ("flood", "https://b.com/y.png", "https://b.com/news")]


def test_parse_rejects_bad_names():
    items = parse_request("../evil https://a.com/x.jpg\nok-1 ftp://a.com/x.jpg\n")
    assert items[0][0] is None and items[1][1] is None


def test_process_downloads_converts_and_reports(tmp_path, site):
    repo = tmp_path / "repo"
    (repo / "fetch").mkdir(parents=True)
    (repo / "fetch" / "20261208-a.txt").write_text(
        f"big {site}/big.png\nsmall {site}/small.jpg\npage {site}/page.html\nmissing {site}/nope.jpg\n")
    process_all(repo)
    out = repo / "photos" / "20261208-a"
    res = json.loads((out / "result.json").read_text())
    assert res["big"]["ok"] and res["small"]["ok"]
    assert not res["page"]["ok"] and "not an image" in res["page"]["error"]
    assert not res["missing"]["ok"] and "404" in res["missing"]["error"]
    big = Image.open(out / "big.jpg")
    assert big.format == "JPEG" and max(big.size) == 2400       # shrunk to 2400 on the long side
    assert res["big"]["width"] == 2400 and res["small"]["width"] == 800
    assert not (repo / "fetch" / "20261208-a.txt").exists()     # request consumed


def test_bad_batch_name_ignored(tmp_path):
    repo = tmp_path / "repo"
    (repo / "fetch").mkdir(parents=True)
    (repo / "fetch" / "bad name!.txt").write_text("x https://a.com/x.jpg\n")
    process_all(repo)
    assert not (repo / "photos").exists()


def test_commons_info_ignores_other_sites():
    assert commons_info("https://a.com/wiki/Special:FilePath/X.jpg") is None
    assert commons_info("https://commons.wikimedia.org/wiki/File:X.jpg") is None


def test_commons_info_reads_licence(monkeypatch):
    seen = []

    def fake(req, timeout):
        seen.append(req.full_url)
        return io.BytesIO(json.dumps({"query": {"pages": {"1": {"imageinfo": [{
            "width": 4000, "height": 3000,
            "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"}, "Artist": {"value": "<a href='x'>Ann</a>"}}}]}}}}
        ).encode())
    monkeypatch.setattr("fetch_worker.urllib.request.urlopen", fake)
    info = commons_info("https://commons.wikimedia.org/wiki/Special:FilePath/A_%28b%29.jpg?width=2400")
    assert info["license"] == "CC BY 4.0" and info["author"] == "Ann" and info["width"] == 4000
    assert "A_%28b%29.jpg" in seen[0] and "2400" not in seen[0]


def test_commons_info_missing_file_reports_error(monkeypatch):
    monkeypatch.setattr("fetch_worker.urllib.request.urlopen",
                        lambda req, timeout: io.BytesIO(b'{"query": {"pages": {"-1": {"missing": ""}}}}'))
    assert "error" in commons_info("https://commons.wikimedia.org/wiki/Special:FilePath/None.jpg")
