"""Runs inside GitHub Actions: publish the posts listed in publish/<batch>.json to the
马上知 Facebook Page and Instagram account through Meta's Graph API (our own Meta app).

The only secret is META_PAGE_TOKEN (a never-expiring Page access token). The Page id and
the linked Instagram account id are read from the token itself.

Job file publish/<batch>.json:
    {"items": [
      {"name": "nanbei-fb-post", "target": "fb", "type": "post",  "file": "posts/.../card.jpg",  "text": "全文"},
      {"name": "nanbei-fb-story","target": "fb", "type": "story", "file": "posts/.../story.jpg"},  # or reel.mp4
      {"name": "nanbei-fb-reel", "target": "fb", "type": "reel",  "file": "posts/.../reel.mp4", "text": "文案"},
      {"name": "nanbei-ig-post", "target": "ig", "type": "post",  "file": "posts/.../card.jpg",  "text": "全文"},
      {"name": "nanbei-ig-story","target": "ig", "type": "story", "file": "posts/.../story.jpg"},  # or reel.mp4
      {"name": "nanbei-ig-reel", "target": "ig", "type": "reel",  "file": "posts/.../reel.mp4", "text": "文案",
       "thumb_offset_ms": 4800}
    ], "ai": true}
or {"check": true} to only test the token,
or {"top": {"days": 7, "limit": 10, "recent_days": 1}} to only READ the Page's most-viewed posts of the last N days
(post_media_view = "views", the metric the Professional Dashboard sorts by). Nothing is posted.

Result published/<batch>.json, written after every item so a crash never causes a re-post:
    {"<name>": {"ok": true, "id": "...", "url": "..."} | {"ok": false, "error": "..."}}
Items already ok in an earlier result are skipped. The job file is deleted once processed.
IG feed posts and IG Reels are always published first in a batch, before the FB twins (see ig_first).
A story whose file is .mp4/.mov is sent as a video story (IG video_url, FB video_stories); otherwise as a photo story.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

API = os.environ.get("META_API_VERSION", "v26.0")
GRAPH = f"https://graph.facebook.com/{API}"
NAME = re.compile(r"^[A-Za-z0-9_-]{1,60}$")
TOKEN = os.environ.get("META_PAGE_TOKEN", "")
CONFIRM_TRIES, CONFIRM_WAIT_S = 6, 30  # after a media_publish error, check for 3 min whether it went live


def scrub(s: str) -> str:
    return s.replace(TOKEN, "***") if TOKEN else s


class MetaError(Exception):
    pass


def call(method: str, path: str, *, data=None, params=None, files=None, headers=None, url=None) -> dict:
    params = dict(params or {})
    if headers is None:  # Graph call: token in the body (POST) or query (GET)
        data = dict(data or {})
        (data if method == "POST" else params)["access_token"] = TOKEN
    try:
        r = requests.request(method, url or f"{GRAPH}/{path}", data=data, params=params,
                             files=files, headers=headers, timeout=180)
    except requests.RequestException as e:
        raise MetaError(scrub(f"network error: {type(e).__name__}")) from None
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:300]}
    if r.status_code >= 400 or "error" in body:
        err = body.get("error", body)
        if isinstance(err, dict):
            msg = err.get("error_user_msg") or err.get("message") or json.dumps(err, ensure_ascii=False)
            code = err.get("code"), err.get("error_subcode")
            raise MetaError(scrub(f"{msg} (HTTP {r.status_code}, code {code[0]}/{code[1]})"))
        raise MetaError(scrub(f"HTTP {r.status_code}: {err}"))
    return body


def ids() -> tuple[str, str | None, str]:
    me = call("GET", "me", params={"fields": "id,name,instagram_business_account"})
    ig = (me.get("instagram_business_account") or {}).get("id")
    return me["id"], ig, me.get("name", "")


def raw_url(file: str) -> str:
    return f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/{file}"


# ---------- Facebook Page ----------

def fb_post(page: str, path: Path, text: str, ai: bool) -> dict:
    with path.open("rb") as f:
        r = call("POST", f"{page}/photos", data={"message": text, "published": "true"},
                 files={"source": (path.name, f, "image/jpeg")})
    pid = r.get("post_id") or r["id"]
    try:  # which app Meta records as the post's source (shown as "via ..." where FB shows it)
        info = call("GET", pid, params={"fields": "permalink_url,application"})
    except MetaError:
        info = {}
    return {"id": pid, "url": info.get("permalink_url") or f"https://www.facebook.com/{pid}",
            "app": (info.get("application") or {}).get("name", ""),
            "note": "FB 图文的 AI 标签 API 不支持，需要时在网页上补开" if ai else ""}


def is_video(file: str) -> bool:
    return file.lower().endswith((".mp4", ".mov"))


def _rupload(start: dict, path: Path) -> str:
    """Upload a video's bytes to the upload_url a video_reels / video_stories start call returned."""
    vid = start["video_id"]
    call("POST", "", url=start.get("upload_url") or f"https://rupload.facebook.com/video-upload/{API}/{vid}",
         headers={"Authorization": f"OAuth {TOKEN}", "offset": "0", "file_size": str(path.stat().st_size)},
         data=path.read_bytes())
    return vid


def fb_story(page: str, path: Path) -> dict:
    if is_video(path.name):
        return fb_video_story(page, path)
    with path.open("rb") as f:
        photo = call("POST", f"{page}/photos", data={"published": "false"},
                     files={"source": (path.name, f, "image/jpeg")})
    r = call("POST", f"{page}/photo_stories", data={"photo_id": photo["id"]})
    return {"id": r.get("post_id", photo["id"])}


def fb_video_story(page: str, path: Path) -> dict:
    """Page video story: start -> upload the bytes -> finish (photo_stories cannot take a video:
    Meta answers 1366046). Then wait until Meta has processed it, so a broken video is reported."""
    vid = _rupload(call("POST", f"{page}/video_stories", data={"upload_phase": "start"}), path)
    r = call("POST", f"{page}/video_stories", data={"video_id": vid, "upload_phase": "finish"})
    st = {}
    for _ in range(18):  # up to 3 min
        time.sleep(10)
        st = call("GET", vid, params={"fields": "status"}).get("status", {})
        if st.get("video_status") == "error" or (st.get("processing_phase") or {}).get("status") == "error":
            raise MetaError(f"video story processing failed: {json.dumps(st, ensure_ascii=False)[:300]}")
        if st.get("video_status") == "ready" or (st.get("publishing_phase") or {}).get("status") == "complete":
            break
    out = {"id": r.get("post_id") or vid, "video_id": vid}
    if st.get("video_status") != "ready" and (st.get("publishing_phase") or {}).get("status") != "complete":
        out["note"] = f"still processing after 3 min: {json.dumps(st, ensure_ascii=False)[:200]}"
    return out


def fb_reel(page: str, path: Path, text: str, ai: bool) -> dict:
    vid = _rupload(call("POST", f"{page}/video_reels", data={"upload_phase": "start"}), path)
    call("POST", f"{page}/video_reels", data={
        "video_id": vid, "upload_phase": "finish", "video_state": "PUBLISHED",
        "description": text, "is_ai_generated": "true" if ai else "false"})
    status = {}
    for _ in range(36):  # up to 6 min
        time.sleep(10)
        status = call("GET", vid, params={"fields": "status,permalink_url"})
        st = status.get("status", {})
        if st.get("video_status") == "error" or (st.get("processing_phase") or {}).get("status") == "error":
            raise MetaError(f"Reels processing failed: {json.dumps(st, ensure_ascii=False)[:300]}")
        if (st.get("publishing_phase") or {}).get("status") == "complete":
            break
    link = status.get("permalink_url") or f"/reel/{vid}"
    return {"id": vid, "url": link if link.startswith("http") else f"https://www.facebook.com{link}"}


# ---------- Instagram ----------

def _first_line(text: str) -> str:
    return (text or "").strip().split("\n")[0].strip()


def _ts(value: str) -> float:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return 0.0


def ig_confirm(ig: str, container: str, caption: str, started: float) -> dict | None:
    """After media_publish answered with an error, look for up to CONFIRM_TRIES x CONFIRM_WAIT_S
    seconds whether the post went live anyway (IG often does this with 2207051).
    Live = the container reads PUBLISHED, or a post published since `started` carries the same first caption line."""
    first = _first_line(caption)
    for _ in range(CONFIRM_TRIES):
        time.sleep(CONFIRM_WAIT_S)
        try:
            status = call("GET", container, params={"fields": "status_code"}).get("status_code", "")
        except MetaError:
            status = ""
        try:
            recent = call("GET", f"{ig}/media", params={"fields": "id,permalink,timestamp,caption",
                                                       "limit": "10"}).get("data", [])
        except MetaError:
            recent = []
        for m in recent:
            new_enough = _ts(m.get("timestamp", "")) >= started - 120
            if new_enough and first and _first_line(m.get("caption", "")) == first:
                return {"id": m["id"], "url": m.get("permalink", "")}
        if status == "PUBLISHED":
            fresh = [m for m in recent if _ts(m.get("timestamp", "")) >= started - 120]
            m = fresh[0] if fresh else {}
            return {"id": m.get("id", container), "url": m.get("permalink", "")}
    return None


def ig_publish(ig: str, params: dict, wait_s: int) -> dict:
    c = call("POST", f"{ig}/media", data=params)["id"]
    status = ""
    for _ in range(wait_s // 10):
        status = call("GET", c, params={"fields": "status_code,status"}).get("status_code", "")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            detail = call("GET", c, params={"fields": "status"}).get("status", "")
            raise MetaError(f"IG container {status}: {detail}")
        time.sleep(10)
    if status != "FINISHED":
        raise MetaError(f"IG container still {status or 'unknown'} after {wait_s}s, not published")
    started = time.time()
    try:
        mid = call("POST", f"{ig}/media_publish", data={"creation_id": c})["id"]
    except MetaError as err:
        # IG often answers media_publish with an error (e.g. 2207051) yet publishes anyway, sometimes
        # only a minute or two later. Never report such a post as failed, or a re-run would post it twice.
        found = ig_confirm(ig, c, params.get("caption", ""), started)
        if not found:
            raise MetaError(f"{err}; not live after {CONFIRM_TRIES * CONFIRM_WAIT_S}s of checking") from None
        return {**found, "note": f"published although media_publish answered: {err}"}
    try:
        url = call("GET", mid, params={"fields": "permalink"}).get("permalink", "")
    except MetaError:
        url = ""
    return {"id": mid, "url": url}


def ig_item(ig: str, it: dict, ai: bool) -> dict:
    url = raw_url(it["file"])
    flag = "true" if ai else "false"
    if it["type"] == "post":
        return ig_publish(ig, {"image_url": url, "caption": it.get("text", ""), "is_ai_generated": flag}, 120)
    if it["type"] == "story":
        if is_video(it["file"]):  # a video story plays; image_url would only show a still frame
            return ig_publish(ig, {"media_type": "STORIES", "video_url": url, "is_ai_generated": flag}, 600)
        return ig_publish(ig, {"media_type": "STORIES", "image_url": url, "is_ai_generated": flag}, 120)
    if it["type"] == "reel":
        p = {"media_type": "REELS", "video_url": url, "caption": it.get("text", ""),
             "share_to_feed": "true", "is_ai_generated": flag}
        if it.get("thumb_offset_ms") is not None:
            p["thumb_offset"] = str(int(it["thumb_offset_ms"]))
        return ig_publish(ig, p, 600)
    raise MetaError(f"unknown type {it['type']}")


# ---------- driver ----------

def ig_first(items: list) -> list:
    """IG feed posts and Reels go before everything else in the batch, so IG never gets an image and
    caption the same Page posted to Facebook seconds earlier (every IG feed post sent after its FB twin
    was answered with 2207051; IG Reels, always sent first, never were). Order is otherwise kept."""
    def key(it):
        return 0 if isinstance(it, dict) and it.get("target") == "ig" and it.get("type") in ("post", "reel") else 1
    return sorted(items, key=key)



def check() -> dict:
    page, ig, name = ids()
    out = {"ok": True, "page_id": page, "page_name": name, "ig_id": ig or "",
           "api": API}
    try:
        dbg = call("GET", "debug_token", params={"input_token": TOKEN}).get("data", {})
        out["expires_at"] = dbg.get("expires_at", "")  # 0 = never
        out["scopes"] = dbg.get("scopes", [])
        out["app"] = dbg.get("application", "")
    except MetaError as e:
        out["debug_token"] = str(e)
    if ig:
        try:
            media = call("GET", f"{ig}/media", params={"fields": "id,caption,timestamp,permalink,media_product_type",
                                                       "limit": "6"}).get("data", [])
            out["ig_recent"] = [{"id": m["id"], "time": m.get("timestamp", ""), "type": m.get("media_product_type", ""),
                                 "url": m.get("permalink", ""), "first_line": (m.get("caption") or "").split("\n")[0][:60]}
                                for m in media]
        except MetaError as e:
            out["ig_recent"] = str(e)
        try:
            out["ig_quota"] = call("GET", f"{ig}/content_publishing_limit",
                                   params={"fields": "quota_usage,config"}).get("data", [])
        except MetaError as e:
            out["ig_quota"] = str(e)
    return out


def _views(post: dict) -> dict:
    out = {}
    for m in (post.get("insights") or {}).get("data", []):
        vals = m.get("values") or [{}]
        out[m.get("name", "")] = vals[0].get("value", 0) if isinstance(vals[0], dict) else 0
    return out


def top_posts(days: int = 28, limit: int = 10, recent_days: int = 0, everything: bool = False) -> dict:
    """Read-only: the Page's posts of the last `days` days ranked by views (post_media_view);
    with recent_days, also the top 5 among posts made in the last `recent_days` days ("recent")."""
    page, _, name = ids()
    days, limit = max(1, min(int(days), 90)), max(1, min(int(limit), 50))
    since = int(time.time()) - days * 86400
    metrics = "post_media_view,post_total_media_view_unique"
    fields = f"id,message,created_time,permalink_url,insights.metric({metrics})"
    posts, url, params, metric_error = [], None, {"fields": fields, "since": str(since), "limit": "50"}, ""
    try:
        body = call("GET", f"{page}/published_posts", params=params)
    except MetaError as e:  # insights not readable with this token: list posts without them, report why
        metric_error = str(e)
        params["fields"] = "id,message,created_time,permalink_url"
        body = call("GET", f"{page}/published_posts", params=params)
    while True:
        posts += body.get("data", [])
        url = (body.get("paging") or {}).get("next")
        if not url or len(posts) >= 1500:
            break
        body = call("GET", "", url=url, headers={})  # next already carries every parameter, token included
    rows = []
    for p in posts:
        v = _views(p)
        rows.append({"views": v.get("post_media_view", 0), "viewers": v.get("post_total_media_view_unique", 0),
                     "time": p.get("created_time", ""), "url": p.get("permalink_url", ""),
                     "first_line": (p.get("message") or "").split("\n")[0][:80]})
    rows.sort(key=lambda r: r["views"] or 0, reverse=True)
    out = {"ok": not metric_error, "page_name": name, "days": days, "posts_read": len(rows), "top": rows[:limit]}
    if everything:  # every post of the window, compact, for timing analysis
        out["all"] = [{"views": r["views"], "time": r["time"], "reel": "/reel/" in r["url"] or "/videos/" in r["url"]}
                      for r in rows]
    if recent_days:
        cut = time.time() - int(recent_days) * 86400
        recent = [r for r in rows if r["time"] and _ts(r["time"]) >= cut]
        out["recent_days"], out["recent_posts"], out["recent"] = int(recent_days), len(recent), recent[:5]
    if posts and not any(r["views"] for r in rows):  # every post reads 0: show what Meta actually sent back
        out["sample_insights"] = posts[0].get("insights", "missing")
        probe = {}
        for metric in ("post_media_view", "post_total_media_view_unique", "post_clicks", "post_reactions_by_type_total"):
            try:
                probe[metric] = call("GET", f"{posts[min(30, len(posts) - 1)]['id']}/insights",
                                     params={"metric": metric}).get("data", [])
            except MetaError as e:
                probe[metric] = str(e)
        out["probe"] = probe
    if metric_error:
        out["error"] = metric_error
    return out


def run_job(repo: Path, job: dict, result_path: Path) -> None:
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}

    def save():
        result_path.parent.mkdir(parents=True, exist_ok=True)
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if not TOKEN:
        result["_error"] = "META_PAGE_TOKEN secret is not set in the repo"
        save()
        return
    if job.get("top"):
        t = job["top"] if isinstance(job["top"], dict) else {}
        try:
            result["top"] = top_posts(t.get("days", 28), t.get("limit", 10), t.get("recent_days", 0), bool(t.get("all")))
        except MetaError as e:
            result["top"] = {"ok": False, "error": str(e)}
        save()
        return
    if job.get("check"):
        try:
            result["check"] = check()
        except MetaError as e:
            result["check"] = {"ok": False, "error": str(e)}
        save()
        return
    try:
        page, ig, _ = ids()
    except MetaError as e:
        result["_error"] = f"token check failed: {e}"
        save()
        return
    ai = bool(job.get("ai", True))
    for it in ig_first(job.get("items", [])):
        name = it.get("name", "")
        if not NAME.match(name):
            result[f"bad-name-{len(result)}"] = {"ok": False, "error": f"bad name {name!r}"}
            continue
        if result.get(name, {}).get("ok"):
            continue  # already published earlier — never post twice
        path = (repo / it.get("file", "")).resolve()
        try:
            if repo.resolve() not in path.parents or not path.is_file():
                raise MetaError(f"file not found in repo: {it.get('file')}")
            if it.get("target") == "fb":
                kind = it.get("type")
                if kind == "post":
                    r = fb_post(page, path, it.get("text", ""), ai)
                elif kind == "story":
                    r = fb_story(page, path)
                elif kind == "reel":
                    r = fb_reel(page, path, it.get("text", ""), ai)
                else:
                    raise MetaError(f"unknown type {kind}")
            elif it.get("target") == "ig":
                if not ig:
                    raise MetaError("no Instagram business account is linked to this Page token")
                r = ig_item(ig, it, ai)
            else:
                raise MetaError(f"unknown target {it.get('target')}")
            result[name] = {"ok": True, **{k: v for k, v in r.items() if v}}
        except MetaError as e:
            result[name] = {"ok": False, "error": str(e)}
        except Exception as e:  # noqa: BLE001 — keep going, report it
            result[name] = {"ok": False, "error": scrub(f"{type(e).__name__}: {e}")[:300]}
        save()
        print(f"{name}: {'ok' if result[name]['ok'] else result[name]['error']}")


def main() -> int:
    repo = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    jobs = sorted((repo / "publish").glob("*.json"))
    for job_path in jobs:
        batch = job_path.stem
        result_path = repo / "published" / f"{batch}.json"
        try:
            job = json.loads(job_path.read_text(encoding="utf-8"))
        except ValueError as e:
            result_path.parent.mkdir(parents=True, exist_ok=True)
            result_path.write_text(json.dumps({"_error": f"bad job json: {e}"}) + "\n", encoding="utf-8")
        else:
            run_job(repo, job, result_path)
        job_path.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
