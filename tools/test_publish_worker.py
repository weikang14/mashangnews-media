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
        if url.endswith("video_stories"):
            return Resp({"video_id": "VS", "upload_url": "https://rupload.facebook.com/x/VS"} if data.get("upload_phase") == "start" else {"success": True, "post_id": "PAGE_VS"})
        if url.endswith("/VS"):
            return Resp({"status": {"video_status": "ready"}})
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


def ig_fake(calls, live_after=None, caption_first="【标题】"):
    """media_publish always errors with 2207051; the post shows up in the media list from the
    `live_after`-th list call on (None = never)."""
    seen = {"lists": 0}
    base = fake(calls)

    def req(method, url, data=None, params=None, files=None, headers=None, timeout=None):
        if url.endswith("media_publish"):
            calls.append((method, url, dict(data or {}), dict(params or {}), headers))
            return Resp({"error": {"message": "我们对特定活动进行限制", "code": 4, "error_subcode": 2207051}}, 403)
        if method == "GET" and url.endswith("IG/media"):
            calls.append((method, url, None, dict(params or {}), headers))
            seen["lists"] += 1
            data_ = []
            if live_after is not None and seen["lists"] >= live_after:
                data_ = [{"id": "LIVE", "permalink": "https://instagram.com/p/live",
                          "timestamp": pw.datetime.now(pw.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000"),
                          "caption": caption_first + "\n正文"}]
            data_.append({"id": "OLD", "permalink": "https://instagram.com/p/old",
                          "timestamp": "2026-01-01T00:00:00+0000", "caption": caption_first + "\n旧帖"})
            return Resp({"data": data_})
        return base(method, url, data=data, params=params, files=files, headers=headers, timeout=timeout)
    return req


IG_POST = {"name": "p", "target": "ig", "type": "post", "file": "posts/card.jpg", "text": "【标题】\n正文"}


def test_ig_error_but_live_later_counts_as_published(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [IG_POST])
    calls = []
    monkeypatch.setattr(pw.requests, "request", ig_fake(calls, live_after=3))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    res = json.loads((tmp_path / "published" / "b1.json").read_text())
    assert res["p"]["ok"] and res["p"]["id"] == "LIVE", res
    assert "2207051" in res["p"]["note"]
    assert len([c for c in calls if c[1].endswith("media_publish")]) == 1  # never re-published


def test_ig_error_never_live_is_failed_after_checking(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [IG_POST])
    calls = []
    monkeypatch.setattr(pw.requests, "request", ig_fake(calls, live_after=None))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    res = json.loads((tmp_path / "published" / "b1.json").read_text())
    assert not res["p"]["ok"] and "not live after 180s" in res["p"]["error"], res
    assert len([c for c in calls if c[0] == "GET" and c[1].endswith("IG/media")]) == pw.CONFIRM_TRIES


def test_ig_feed_and_reels_go_before_fb(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, ALL)
    calls = []
    monkeypatch.setattr(pw.requests, "request", fake(calls))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    posts = [c for c in calls if c[0] == "POST"]
    first_fb = next(i for i, c in enumerate(posts) if "PAGE/" in c[1])
    ig_feed = [i for i, c in enumerate(posts) if c[1].endswith("IG/media") and c[2].get("media_type") in (None, "REELS")]
    assert ig_feed and max(ig_feed) < first_fb


def test_video_stories(tmp_path, monkeypatch):
    items = [{"name": "fs", "target": "fb", "type": "story", "file": "posts/reel.mp4"},
             {"name": "is", "target": "ig", "type": "story", "file": "posts/reel.mp4"}]
    setup(tmp_path, monkeypatch, items)
    calls = []
    monkeypatch.setattr(pw.requests, "request", fake(calls))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    res = json.loads((tmp_path / "published" / "b1.json").read_text())
    assert res["fs"]["ok"] and res["fs"]["id"] == "PAGE_VS", res
    assert res["is"]["ok"], res
    posts = [c for c in calls if c[0] == "POST"]
    assert not any("photo" in c[1] for c in posts)  # FB video story never goes through photos/photo_stories
    vs = [c for c in posts if c[1].endswith("video_stories")]
    assert [c[2]["upload_phase"] for c in vs] == ["start", "finish"] and vs[1][2]["video_id"] == "VS"
    assert any("rupload.facebook.com/x/VS" in c[1] for c in posts)
    ig_story = [c for c in posts if c[1].endswith("IG/media")][0]
    assert ig_story[2]["media_type"] == "STORIES" and "image_url" not in ig_story[2]
    assert ig_story[2]["video_url"] == "https://raw.githubusercontent.com/o/r/abc/posts/reel.mp4"


def test_photo_stories_unchanged(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch, [ALL[1], ALL[4]])
    calls = []
    monkeypatch.setattr(pw.requests, "request", fake(calls))
    pw.sys.argv = ["x", str(tmp_path)]
    pw.main()
    posts = [c for c in calls if c[0] == "POST"]
    assert any(c[1].endswith("photo_stories") for c in posts)
    assert not any(c[1].endswith("video_stories") for c in posts)
    ig_story = [c for c in posts if c[1].endswith("IG/media")][0]
    assert "image_url" in ig_story[2] and "video_url" not in ig_story[2]


def test_top_posts_reads_only_and_ranks_by_views(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
    OLD = (datetime.now(timezone.utc) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%S+0000")
    calls = []

    def req(method, url, data=None, params=None, files=None, headers=None, timeout=None):
        calls.append((method, url))
        if url.endswith("/me"):
            return Resp({"id": "PAGE", "name": "马上知"})
        if url.endswith("PAGE/published_posts"):
            ins = lambda v: {"data": [{"name": "post_media_view", "values": [{"value": v}]}]}
            return Resp({"data": [{"id": "1", "message": "【A】\nx", "insights": ins(5), "created_time": NOW},
                                  {"id": "2", "message": "【B】\ny", "insights": ins(50), "created_time": OLD}],
                         "paging": {"next": "https://graph.facebook.com/next-page"}})
        if url.endswith("next-page"):
            return Resp({"data": [{"id": "3", "message": "【C】", "insights": {"data": []}}]})
        raise AssertionError(url)

    monkeypatch.setattr(pw.requests, "request", req)
    monkeypatch.setattr(pw, "TOKEN", "tok")
    res = tmp_path / "r.json"
    pw.run_job(tmp_path, {"top": {"days": 7, "limit": 2, "recent_days": 1}}, res)
    out = json.loads(res.read_text(encoding="utf-8"))["top"]
    assert out["ok"] and out["posts_read"] == 3
    assert [r["first_line"] for r in out["top"]] == ["【B】", "【A】"]
    assert all(m == "GET" for m, _ in calls)
    assert [r["first_line"] for r in out["recent"]] == ["【A】"]
