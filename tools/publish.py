"""Workspace side: ask the publish GitHub Action to post to the 马上知 FB Page and IG, wait, print the result.

Usage (run inside the repo clone, after the media files are pushed):
    python3 tools/publish.py <batch> job.json      # job format: see tools/publish_worker.py
    python3 tools/publish.py <batch> --check       # only test the token, publish nothing
    python3 tools/publish.py <batch> --top 7       # only read the most-viewed posts of the last 7 days (+ top 5 of the last 1 day)

Prints published/<batch>.json. Exit code 2 if the Action has not answered within --timeout seconds.
Re-running with the same batch name never re-posts items that already succeeded.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, check=True).stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("batch")
    ap.add_argument("job", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--top", type=int, metavar="DAYS")
    ap.add_argument("--all", action="store_true", help="with --top: also list every post (views, time) for timing analysis")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", a.batch):
        sys.exit("batch: letters, digits, - and _ only")
    if a.top:
        job = {"top": {"days": a.top, "limit": 10, "recent_days": 1, "all": a.all}}
    elif a.check:
        job = {"check": True}
    elif a.job:
        job = json.loads(Path(a.job).read_text(encoding="utf-8"))
    else:
        sys.exit("give a job file, --check or --top DAYS")

    req = REPO / "publish" / f"{a.batch}.json"
    req.parent.mkdir(exist_ok=True)
    req.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = REPO / "published" / f"{a.batch}.json"
    before = result.read_text(encoding="utf-8") if result.exists() else None

    git("pull", "--rebase", "--quiet")
    git("add", str(req))
    git("-c", "user.name=Claude", "-c", "user.email=claude@anthropic.com", "commit", "--quiet", "-m",
        f"publish: {a.batch}\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    git("-c", "push.negotiate=true", "push", "--quiet")

    deadline = time.time() + a.timeout
    while time.time() < deadline:
        time.sleep(15)
        try:
            git("pull", "--rebase", "--quiet")
        except subprocess.CalledProcessError:
            continue
        if result.exists() and not req.exists() and result.read_text(encoding="utf-8") != before:
            print(result.read_text(encoding="utf-8"))
            return 0
    print(json.dumps({"error": f"no result after {a.timeout}s — check the Actions tab of the repo"}))
    return 2


if __name__ == "__main__":
    sys.exit(main())
