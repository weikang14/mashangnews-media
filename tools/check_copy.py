#!/usr/bin/env python3
"""发布前检查马上知文案格式（2026-12-23 用户要求）。

用法：python3 tools/check_copy.py <稿件.py 或 清单.json> [--allow-short 短名,短名]
  稿件.py：含 POSTS 列表，每项有 short 和 text。
  清单.json：发布清单，检查 type 为 post 且有 text 的项目。
有问题就列出来并以 exit 1 结束，改好再做图卡和发布。
"""
import importlib.util
import json
import re
import sys

BULLET_RE = re.compile(r"^\s*(?:[-–—•·●▪◾◽■□*]|▪️|\d+[.、)）])\s*")
LICENCE_RE = re.compile(r"CC BY(?:-SA|-ND|-NC)*(?: \d\.\d)?|CC0")
MIN_BODY = 350  # 正文（标题之后、小编之前）的最少字数，不算空白


def _count(s):
    return len(re.sub(r"\s", "", s))


def check_text(text, allow_short=False):
    errors = []
    lines = text.strip().split("\n")
    if not (lines and lines[0].startswith("【") and lines[0].rstrip().endswith("】")):
        errors.append("第一行要是【标题】")
    for ln in lines:
        if "▪" in ln or BULLET_RE.match(ln):
            errors.append(f"不要用符号分点条列：{ln.strip()[:20]}")
            break
    if "-" in LICENCE_RE.sub("", text):
        errors.append("文案里不要用「-」（授权名称 CC BY-SA 除外）")
    xb = text.find("小编：")
    if xb < 0:
        errors.append("缺「小编：」段")
    else:
        body = "\n".join(lines[1:])
        body = body[: body.find("小编：")]
        if not allow_short and _count(body) < MIN_BODY:
            errors.append(f"正文太短（{_count(body)} 字，至少 {MIN_BODY}）：回原文补细节；新闻本身真的只有这么多才用 --allow-short")
        para = text[xb:].split("\n\n")[0]
        if len(re.findall(r"[。！？]", para)) < 2 or "？" not in para:
            errors.append("「小编：」要写两三句观点，再加一个问题，不能只有一句")
    if not re.search(r"^图片?：", text, re.M):
        errors.append("缺图片署名行（图片：…）")
    if not lines[-1].strip().endswith("#马上知"):
        errors.append("最后一行 hashtag 要以 #马上知 结尾")
    return errors


def load(path):
    if path.endswith(".py"):
        spec = importlib.util.spec_from_file_location("posts", path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return [(p["short"], p["text"]) for p in m.POSTS]
    data = json.load(open(path, encoding="utf-8"))
    return [(i["name"], i["text"]) for i in data["items"] if i.get("type") == "post" and i.get("text")]


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    allow = set()
    if "--allow-short" in argv:
        k = argv.index("--allow-short")
        allow = set(argv[k + 1].split(","))
        argv = argv[:k] + argv[k + 2:]
    bad = 0
    for name, text in load(argv[0]):
        errs = check_text(text, allow_short=name in allow)
        if errs:
            bad += 1
            print(f"✗ {name}")
            for e in errs:
                print(f"   {e}")
        else:
            print(f"✓ {name}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
