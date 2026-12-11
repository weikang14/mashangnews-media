import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import publish_worker as pw  # noqa: E402


class Resp:
    def __init__(self, body, code=200):
        self.status_code, self._b, self.text = code, body, json.dumps(body)

    def json(self):
        return self._b


def fake(calls, fail_on=None):
    def req(method, url, data=None, params=None, files=None, headers=None, timeout=None):
        calls.append((method, url, dict(data) if isinstance(data, dict) else "<bytes>", dict(params or {}), headers))
        if fail_on and fail_on in url:
            return Resp({"error": {"message": "boom", "code": 100}}, 400)
        if url.endswith("/me"):
            return Resp({"id": "PAGE", "name": "马上知", "instagram_business_account": {"id": "IG"}})
        if url.endswith("PAGE/photos"):
            return Resp({"id": "PH", "post_id": "PAGE_1"})
        if url.endswith("photo_stories"):
            return Resp({"success": True, "post_id": "PAGE_S"})
        if url.endswith("video_reels"):
            return Resp({"video_id": "V", "upload_url": "https://rupload.facebook.com/x/V"} if data.get("upload_phase") == "start" else {"success": True})
        if "rupload" in url:
            return Resp({"success": True})
        if url.endswith("/V"):
            return Resp({"status": {"video_status": "ready", "publishing_phase": {"status": "complete"}}, "permalink_url": "/reel/V"})
        if url.endswith("IG/media"):
            return Resp({"id": "C"})
        if url.endswith("/C"):
            return Resp({"status_code": "FINISHED"})
        if url.endswith("media_publish"):
            return Resp({"id": "M"})
        if url.endswith("/M"):
            return Resp({"permalink": "https://instagram.com/p/x"})
        return Resp({})
    return req


def setup(tmp_path, monkeypatch, items):
    (tmp_path / "posts").mkdir()
    (tmp_path / "posts" / "card.jpg").write_bytes(b"jpg")
    (tmp_path / "posts" / "reel.mp4").write_bytes(b"mp4")
    (tmp_path / "publish").mkdir()
    (tmp_path / "publish" / "b1.json").write_text(json.dumps({"items": items}))
    monkeypatch.setattr(pw, "TOKEN", "SECRET")
    monkeypatch.setattr(pw.time, "sleep", lambda s: None)
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_SHA", "abc")


ALL = [
    {"name": "a", "target": "fb", "type": "post", "file": "posts/card.jpg", "text": "t"},
    {"name": "b", "target": "fb", "type": "story", "file": "posts/card.jpg"},
    {"name": "c", "target": "fb", "type": "reel", "file": "posts/reel.mp4", "text": "t"},
    {"name": "d", "target": "ig", "type": "post", "file": "posts/card.jpg", "text": "t"},
    {"name": "e", "target": "ig", "type": "story", "file": "posts/card.jpg"},
    {"name": "f", "target": "ig", "type": "reel", "file": "posts/reel.mp4", "text": "t", "thumb_offset_ms": 4800},
]


def test_all_types_and_no_repost(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, ALL)
    calls = []
    monkeypatch.setattr(pw.requests, "request", fake(calls))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    res = json.loads((tmp_path / "published" / "b1.json").read_text())
    assert all(res[k]["ok"] for k in "abcdef"), res
    assert res["c"]["url"] == "https://www.facebook.com/reel/V"
    assert not (tmp_path / "publish" / "b1.json").exists()
    ig_reel = [c for c in calls if c[1].endswith("IG/media") and c[2].get("media_type") == "REELS"][0]
    assert ig_reel[2]["video_url"] == "https://raw.githubusercontent.com/o/r/abc/posts/reel.mp4"
    assert ig_reel[2]["thumb_offset"] == "4800" and ig_reel[2]["is_ai_generated"] == "true"
    # re-run same batch: nothing is posted again
    (tmp_path / "publish" / "b1.json").write_text(json.dumps({"items": ALL}))
    calls.clear()
    pw.main()
    assert [c for c in calls if c[0] == "POST"] == []


def test_error_is_scrubbed_and_others_continue(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [ALL[0], {"name": "z", "target": "fb", "type": "post", "file": "../etc/passwd"}, ALL[3]])
    monkeypatch.setattr(pw.requests, "request", fake([], fail_on="PAGE/photos"))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    txt = (tmp_path / "published" / "b1.json").read_text()
    res = json.loads(txt)
    assert not res["a"]["ok"] and "boom" in res["a"]["error"]
    assert not res["z"]["ok"] and "not found" in res["z"]["error"]
    assert res["d"]["ok"]
    assert "SECRET" not in txt
