#!/usr/bin/env python3
"""
caption.py - lint an Instagram caption and show exactly what the feed shows
before the "... more".

Instagram gives a caption about 125 characters in the feed and hides the rest
behind a tap. Almost every caption that fails, fails there: the hook is in
sentence three, or the first line is a greeting, or the whole thing opens on a
hashtag. This prints the visible window as a box so you can read it the way a
scrolling stranger does, then checks the eight things that are worth checking.

The 125-character cut is an approximation. The real number moves with the
device, the font size and where your line breaks fall, which is exactly why
you want a margin rather than a caption engineered to end at 125. Change it
with --truncate if you want to test a tighter one.

Usage
  python3 caption.py caption.txt
  python3 caption.py caption.txt --keywords "proposal software,client contract"
  pbpaste | python3 caption.py -
  python3 caption.py caption.txt --json
"""

import argparse
import json
import os
import re
import sys
import textwrap
import unicodedata

LIMIT = 2200             # Instagram's hard caption limit.
TRUNCATE = 125           # Roughly where the feed cuts to "... more".
# zh-tw fork: Chinese feed fold, checked on desktop web (2026-12-01) and
# mobile web (Raven, 2026-12-02). The preview is the username plus two lines,
# about 40 Chinese characters, and it ends at the first paragraph break.
ZH_TRUNCATE = 40
HASHTAG_LIMIT = 5        # Instagram's cap per post or reel since 18 Dec 2025,
                         # down from 30. Announced by the @Creators account:
                         # "using fewer (up to 5) more targeted hashtags,
                         # rather than many generic ones, can improve both your
                         # content's performance and people's experience".

# zh-tw fork: \w so #潛水 and #自製錶面 count as tags. The original matched
# ASCII only and silently undercounted Chinese hashtags against the cap of 5.
# zh-tw fork: also allow a tag after CJK (開頭#潛水), not only after a space.
# Still require a non-ASCII-letter boundary so "foo#bar" is not a tag.
HASHTAG_RE = re.compile(r"(?:^|(?<![A-Za-z0-9_]))(#\w+)")
MENTION_RE = re.compile(r"(?:^|\s)(@[A-Za-z0-9_.]+)")
LINK_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[a-z0-9-]+\.(?:com|co|io|net|org|ai|app|tw|com\.tw)/\S*",
                     re.IGNORECASE)
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF☀-➿←-⇿️]")
CONCRETE_RE = re.compile(r"\$\s?\d|\b\d[\d,.]*\b|(?<!^)\b[A-Z][a-z]{2,}\b", re.MULTILINE)
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
ZH_CONCRETE_RE = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?"
    r"|(?<![A-Za-z0-9])\d[\d,]*(?:\.\d+)?"
    r"|百分之[一二三四五六七八九十百千萬兩]+"
    r"|[一二三四五六七八九十百千萬兩]+(?:個|次|天|週|年|分鐘|小時|秒鐘?|塊|元|萬|倍|%|則|篇|支|人|粉|成)"
    r"|\b[A-Z][A-Za-z]{1,}\b"
)

ASKS = [
    (re.compile(r"(?i)\bcomment (?:the word |\")?[A-Z0-9]{2,}\b"), "comment a keyword"),
    (re.compile(r"(?i)\b(?:dm|message) me\b"), "DM me"),
    (re.compile(r"(?i)\bsave (?:this|it)\b"), "save this"),
    (re.compile(r"(?i)\bshare (?:this|it)\b"), "share this"),
    (re.compile(r"(?i)\bfollow (?:me|for)\b"), "follow"),
    (re.compile(r"(?i)\blink in (?:my )?bio\b"), "link in bio"),
    (re.compile(r"(?i)\b(?:swipe|tap) (?:through|left|right|for|to)\b"), "swipe or tap"),
    (re.compile(r"(?i)\btell me\b|\bwhat would you\b|\bwhich one\b"), "answer a question"),
    # zh-tw fork: Chinese calls to action.
    (re.compile(r"留言\s*[「『\"“]?\s*[\w]{1,8}\s*[」』\"”]?"), "comment a keyword"),
    (re.compile(r"私訊(?:我|給我)?|傳訊息給我"), "DM me"),
    (re.compile(r"(?:先)?收藏(?:起來|這篇|這則)?|存起來"), "save this"),
    (re.compile(r"分享給"), "share this"),
    (re.compile(r"追蹤(?:我|一下)"), "follow"),
    (re.compile(r"連結在(?:個人)?(?:檔案|主頁|簡介|bio)"), "link in bio"),
    (re.compile(r"往(?:左|右)滑"), "swipe or tap"),
    (re.compile(r"告訴我|你會選哪|你選哪"), "answer a question"),
]

FILLER_TAGS = {"#viral", "#fyp", "#explore", "#explorepage", "#foryou", "#foryoupage",
               "#trending", "#instagood", "#love", "#follow", "#like4like", "#reels",
               "#reelsinstagram", "#viralreels", "#instadaily",
               # zh-tw fork: empty topic labels common on Taiwan Instagram.
               # Intentionally not "#台灣": that can be a real topic label.
               "#推薦", "#必看", "#分享", "#追蹤", "#按讚", "#點讚", "#收藏", "#熱門",
               "#爆款", "#追蹤我"}


def is_cjk(text):
    """True when the opening is Chinese, so a few tags at the end of an
    English caption do not switch the fold rule."""
    head = text.strip().split("\n", 1)[0][:TRUNCATE]
    return len(CJK_RE.findall(head)) >= 4


def visible_window(text, cut, stop_at_break=False):
    """What the feed shows. Instagram cuts mid-word, so this does too.

    zh-tw fork: a Chinese caption also stops at the first line break, which
    is how the feed actually folds. English still uses a plain character cut.
    """
    flat = text.strip()
    if stop_at_break and "\n" in flat:
        flat = flat.split("\n", 1)[0].rstrip()
    return flat if len(flat) <= cut else flat[:cut]


def _w(ch):
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _dwidth(text):
    return sum(_w(c) for c in text)


def _wrap_wide(raw, width):
    """textwrap counts characters; CJK characters take two columns. Wrap by
    display width so the box lines up for Chinese, Japanese and Korean."""
    if all(_w(c) == 1 for c in raw):
        return textwrap.wrap(raw, width) or [""]
    out, cur = [], ""
    # Keep Latin words whole; every CJK character is its own break point.
    for tok in re.findall(r"[A-Za-z0-9$%@#'_.:/-]+|\s+|.", raw):
        if _dwidth(cur) + _dwidth(tok) > width and cur:
            out.append(cur.rstrip())
            cur = tok.lstrip()
        else:
            cur += tok
    out.append(cur)
    return out


def render_box(window, truncated, out=sys.stdout, width=52):
    print("\n  WHAT THE FEED SHOWS", file=out)
    print("  +" + "-" * (width + 2) + "+", file=out)
    lines = []
    for raw in window.split("\n"):
        lines.extend(_wrap_wide(raw, width))
    for line in lines[:8]:
        pad = " " * max(0, width - _dwidth(line))
        print(f"  | {line}{pad} |", file=out)
    tail = "... more" if truncated else "(whole caption fits)"
    print("  +" + "-" * (width + 2 - len(tail) - 2) + f" {tail} " + "+", file=out)


def analyse(text, cut=None, keywords=None):
    text = text.rstrip()
    stripped = text.strip()
    zh = is_cjk(stripped)
    if cut is None:
        cut = ZH_TRUNCATE if zh else TRUNCATE
    chars = len(stripped)
    lines = [l for l in stripped.split("\n")]
    first_line = lines[0].strip() if lines else ""
    tags = HASHTAG_RE.findall(stripped)
    mentions = MENTION_RE.findall(stripped)
    links = LINK_RE.findall(stripped)
    emoji = EMOJI_RE.findall(stripped)
    window = visible_window(stripped, cut, stop_at_break=zh)
    truncated = window != stripped
    asks = [name for pattern, name in ASKS if pattern.search(stripped)]
    filler = [t for t in tags if t.lower() in FILLER_TAGS]
    keywords = [k.strip() for k in (keywords or []) if k.strip()]

    checks = []

    def add(name, status, detail):
        checks.append({"check": name, "status": status, "detail": detail})

    add("LENGTH", "FAIL" if chars > LIMIT else "PASS",
        f"{chars} / {LIMIT} characters" + (f", {chars - LIMIT} over the limit"
                                           if chars > LIMIT else ""))

    if not first_line:
        add("FIRST LINE", "FAIL", "the caption opens on a blank line")
    elif first_line.startswith("#") or first_line.startswith("@"):
        add("FIRST LINE", "FAIL",
            "opens on a hashtag or a mention, which is the one position worth a sentence")
    elif len(first_line) > cut:
        add("FIRST LINE", "WARN",
            f"{len(first_line)} characters, so it gets cut at {cut} mid-thought. "
            "Fine if the cut is a cliffhanger, bad if it is a subordinate clause")
    else:
        add("FIRST LINE", "PASS", f"{len(first_line)} characters, lands whole")

    concrete_rx = ZH_CONCRETE_RE if len(CJK_RE.findall(window)) >= 4 else CONCRETE_RE
    add("HOOK IS CONCRETE", "PASS" if concrete_rx.search(window) else "WARN",
        f"{len(concrete_rx.findall(window))} number(s) or name(s) in the visible window"
        + ("" if concrete_rx.search(window) else " - nothing checkable before the tap"))

    if len(tags) > HASHTAG_LIMIT:
        add("HASHTAGS", "FAIL", f"{len(tags)} tags, over Instagram's cap of {HASHTAG_LIMIT}. "
                                "Tags past the fifth do not count and the block reads as old")
    elif len(tags) == HASHTAG_LIMIT and filler:
        add("HASHTAGS", "WARN", f"{len(tags)} tags, at the cap, and "
                                f"{len(filler)} of them generic. Spend the five on topics")
    elif filler:
        add("HASHTAGS", "WARN", f"{len(tags)} tags, {len(filler)} of them generic "
                                f"({', '.join(filler[:3])}). Those describe nothing")
    else:
        add("HASHTAGS", "PASS", f"{len(tags)} tag(s)" + (f": {' '.join(tags)}" if tags else ""))

    if not tags:
        add("TAG PLACEMENT", "PASS", "no tags to place")
    elif any(re.search(r"(?:^|(?<![A-Za-z0-9_]))" + re.escape(t) + r"(?!\w)", window) for t in tags):
        add("TAG PLACEMENT", "WARN", "a hashtag is inside the visible window, "
                                     "spending feed space on a label")
    else:
        add("TAG PLACEMENT", "PASS", "tags are below the fold")

    add("LINKS", "WARN" if links else "PASS",
        f"{len(links)} link(s) in the caption, and captions are not clickable. "
        f"Move it to the bio or the DM" if links else "no dead links in the body")

    if len(asks) == 1:
        add("ONE ASK", "PASS", f"one call to action: {asks[0]}")
    elif not asks:
        add("ONE ASK", "WARN", "no call to action. Decide what this post is for")
    else:
        add("ONE ASK", "WARN", f"{len(asks)} asks ({', '.join(asks)}). "
                               "Two asks is the same as none")

    density = len(emoji) * 100 / max(chars, 1)
    add("EMOJI", "WARN" if density > 4 else "PASS",
        f"{len(emoji)} emoji, {density:.1f} per 100 characters"
        + (" - reads as decoration" if density > 4 else ""))

    if keywords:
        low = stripped.lower()
        found = [k for k in keywords if k.lower() in low]
        missing = [k for k in keywords if k.lower() not in low]
        in_window = [k for k in found if k.lower() in window.lower()]
        status = "PASS" if not missing else ("WARN" if found else "FAIL")
        add("SEARCH TERMS", status,
            f"{len(found)}/{len(keywords)} present"
            + (f", {len(in_window)} in the visible window" if found else "")
            + (f". Missing: {', '.join(missing)}" if missing else ""))

    fails = sum(1 for c in checks if c["status"] == "FAIL")
    warns = sum(1 for c in checks if c["status"] == "WARN")
    verdict = "FIX" if fails else ("REVIEW" if warns else "READY")

    return {
        "characters": chars, "limit": LIMIT, "truncate_at": cut,
        "visible": window, "truncated": truncated,
        "first_line_chars": len(first_line),
        "hashtags": tags, "mentions": mentions, "links": links,
        "emoji": len(emoji), "asks": asks,
        "checks": checks, "verdict": verdict,
    }


def render(a, out=sys.stdout):
    head = (f"CAPTION LINT  ·  {a['characters']} / {a['limit']} chars  ·  "
            f"{len(a['hashtags'])} hashtags  ·  {len(a['asks'])} ask(s)")
    print("\n" + head, file=out)
    print("=" * max(len(head), 62), file=out)
    render_box(a["visible"], a["truncated"], out=out)
    print("", file=out)
    for c in a["checks"]:
        print(f"  {c['status']:<5} {c['check']:<17} {c['detail']}", file=out)
    print("-" * max(len(head), 62), file=out)
    print(f"  VERDICT  {a['verdict']}\n", file=out)


def main():
    ap = argparse.ArgumentParser(description="Lint an Instagram caption.")
    ap.add_argument("input", nargs="?", default="-", help="caption file, or - for stdin")
    ap.add_argument("--truncate", type=int, default=None,
                    help="characters shown before '... more' "
                         f"(default {TRUNCATE}, or {ZH_TRUNCATE} for Chinese)")
    ap.add_argument("--keywords", default="", help="comma-separated terms you want to be found for")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lang", default=None,
                    help="report language: en (default) or zh-TW; or set IG_SKILL_LANG")
    args = ap.parse_args()

    raw = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
    a = analyse(raw, cut=args.truncate, keywords=args.keywords.split(","))
    if args.json:
        print(json.dumps(a, indent=2, ensure_ascii=False))
    else:
        render(a)
    sys.exit(0 if a["verdict"] == "READY" else 1)


if __name__ == "__main__":
    # zh-tw fork: --lang zh-TW (or IG_SKILL_LANG=zh-TW) prints the report in
    # Traditional Chinese. Without it, main() runs exactly as upstream.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import zh_tw_out
    except ImportError:
        zh_tw_out = None
    if zh_tw_out is not None and zh_tw_out.requested():
        zh_tw_out.run("caption", main)
    else:
        main()
