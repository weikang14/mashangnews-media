"""Workspace side: ask the fetch-photos GitHub Action to download photos, wait, print the result.

Usage (run inside the repo clone):
    python3 tools/fetch_photos.py 20261208-a nanbei=https://.../photo.jpg flood=https://.../x.png
    python3 tools/fetch_photos.py 20261208-a nanbei=https://.../photo.jpg --referer nanbei=https://news.site/article

Prints photos/<batch>/result.json; each ok item is saved as photos/<batch>/<name>.jpg.
Exit code 2 if the Action has not answered within --timeout seconds.
"""
from __future__ import annotations

import argparse
import json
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
    ap.add_argument("items", nargs="+", help="name=url")
    ap.add_argument("--referer", action="append", default=[], help="name=referer-url")
    ap.add_argument("--timeout", type=int, default=240)
    a = ap.parse_args()

    refs = dict(r.split("=", 1) for r in a.referer)
    lines = []
    for item in a.items:
        name, url = item.split("=", 1)
        lines.append(" ".join(x for x in (name, url, refs.get(name)) if x))
    req = REPO / "fetch" / f"{a.batch}.txt"
    req.parent.mkdir(exist_ok=True)
    req.write_text("\n".join(lines) + "\n", encoding="utf-8")

    git("pull", "--rebase", "--quiet")
    git("add", str(req))
    git("-c", "user.name=Claude", "-c", "user.email=claude@anthropic.com", "commit", "--quiet", "-m",
        f"fetch: {a.batch}\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
    git("-c", "push.negotiate=true", "push", "--quiet")

    result = REPO / "photos" / a.batch / "result.json"
    deadline = time.time() + a.timeout
    while time.time() < deadline:
        time.sleep(10)
        try:
            git("pull", "--rebase", "--quiet")
        except subprocess.CalledProcessError:
            continue
        if result.exists():
            print(result.read_text(encoding="utf-8"))
            return 0
    print(json.dumps({"error": f"no result after {a.timeout}s — check the Actions tab of the repo"}))
    return 2


if __name__ == "__main__":
    sys.exit(main())
