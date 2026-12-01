#!/usr/bin/env python3
"""
detect.py - a five-check panel that scores how machine-written a draft looks.

What this is:  five local heuristics modelled on the signals public AI
detectors actually measure - sentence-length variation, concreteness, stock
vocabulary, typographic fingerprint, and voice. Every score is computed on
your machine from the text alone. Nothing is uploaded.

What this is NOT:  GPTZero, Originality, Copyleaks, Winston or Turnitin.
It does not call their APIs and it cannot promise their verdict. It catches
the things they all key on, which is why fixing them tends to move their
numbers too - but the only honest claim is the one on this line.

Each check returns a HUMAN score from 0 to 100. Higher is better.

Usage
  python3 detect.py draft.txt
  pbpaste | python3 detect.py -
  python3 detect.py draft.txt --json
  python3 detect.py before.txt after.txt      # compare two drafts
"""

import argparse
import json
import os
import re
import statistics
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
LEX = os.path.join(HERE, "slop.json")

SENT_RE = re.compile(r"[^.!?\n]+[.!?]*")
WORD_RE = re.compile(r"[A-Za-z']+")
CONTRACTIONS = re.compile(r"\b\w+'(?:s|t|re|ve|ll|d|m)\b", re.IGNORECASE)
PRONOUNS = re.compile(r"\b(i|me|my|mine|we|us|our|you|your)\b", re.IGNORECASE)
NUMBERS = re.compile(r"\b\d[\d,.]*%?\b|\$\d")
PROPER = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b", re.MULTILINE)
# zh-tw fork: digits sitting next to CJK have no Latin word boundary.
ZH_NUMBERS = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?"
    r"|(?<![A-Za-z0-9])\d[\d,]*(?:\.\d+)?"
    r"|百分之[一二三四五六七八九十百千萬兩]+"
    r"|[一二三四五六七八九十百千萬兩]+(?:個|次|天|週|年|分鐘|小時|秒鐘?|塊|元|萬|倍|%|則|篇|支|人|粉|成)"
)
# zh-tw fork ---------------------------------------------------------------
# Chinese text has no spaces, so the original saw a Chinese draft as a handful
# of "words": every check came back "too short to judge" (50) or scored the
# wrong thing. In Chinese mode one CJK character counts as 0.6 of a word
# (about 1.6 characters per English word, a common rough conversion),
# sentences split on 。！？, and VOICE looks for spoken particles and 我／你
# instead of English contractions.
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
ZH_SENT_RE = re.compile(r"[^。！？!?\n]+[。！？!?]*")
ZH_PARTICLES = re.compile(r"吧|啦|喔|哦|欸|嘛|啊|呢|耶|囉|齁|其實|超|蠻|真的|有夠")
ZH_PRONOUNS = re.compile(r"我|你|妳|您|咱")
ZH_WORD = 0.6
# Chinese calibration (zh-tw fork, 2026-12-01). The English anchors were tuned
# on English drafts. These were located on 51 caption-length passages from the
# author's own newsletters (human) and checked against 20 published,
# bot-written captions. See tests/zh-tw/CALIBRATION.md for the numbers.
# Only text that is_cjk() uses these; English keeps the upstream values.
ZH_CALIB = {
    "burst_human": 0.50, "burst_machine": 0.22, "burst_want": 0.40,
    "particles_human": 1.0, "pronouns_human": 5.0,
    "pass_overall": 60.0, "pass_min": 25.0, "review_overall": 47.0,
}


def is_cjk(text):
    return len(CJK_RE.findall(text)) >= 10


def n_words(text):
    return len(WORD_RE.findall(text)) + len(CJK_RE.findall(text)) * ZH_WORD
# ---------------------------------------------------------------------------


def clamp(n):
    return max(0.0, min(100.0, n))


def scale(value, human, machine):
    """Map value onto 0-100 where `human` -> 100 and `machine` -> 0."""
    if human == machine:
        return 50.0
    return clamp((value - machine) / (human - machine) * 100)


def sentences(text):
    if is_cjk(text):
        return [s.strip() for s in ZH_SENT_RE.findall(text) if len(CJK_RE.findall(s)) > 5]
    return [s.strip() for s in SENT_RE.findall(text) if len(s.split()) > 2]


def sent_len(s):
    return len(CJK_RE.findall(s)) if CJK_RE.search(s) else len(s.split())


def words(text):
    return WORD_RE.findall(text)


def check_burstiness(text):
    """Humans vary sentence length hard. Models write even."""
    lens = [sent_len(s) for s in sentences(text)]
    if len(lens) < 4:
        return 50.0, "too short to judge"
    mean = statistics.mean(lens)
    cv = statistics.pstdev(lens) / mean if mean else 0
    if is_cjk(text):
        score = scale(cv, human=ZH_CALIB["burst_human"], machine=ZH_CALIB["burst_machine"])
        return score, f"variation {cv:.2f} across {len(lens)} sentences (want {ZH_CALIB['burst_want']:.2f}+)"
    score = scale(cv, human=0.70, machine=0.22)
    return score, f"variation {cv:.2f} across {len(lens)} sentences (want 0.55+)"


def check_specificity(text):
    """Numbers, names and concrete nouns. Slop is abstract."""
    nw = n_words(text)
    if nw < 25:
        return 50.0, "too short to judge"
    per100 = 100 / nw
    if is_cjk(text):
        hits = len(ZH_NUMBERS.findall(text)) + len(set(re.findall(r"\b[A-Z][A-Za-z]{1,}\b", text)))
    else:
        hits = len(NUMBERS.findall(text)) + len(set(PROPER.findall(text)))
    density = hits * per100
    score = scale(density, human=6.0, machine=0.5)
    return score, f"{hits} concrete markers, {density:.1f} per 100 words (want 4+)"


def check_slop(text, lex):
    """Stock vocabulary density against the lexicon."""
    nw = n_words(text)
    if not nw:
        return 50.0, "empty"
    hits, found = 0, []
    for entry in lex.get("zh_phrases", []):
        n = text.count(entry["find"])
        if n:
            hits += n
            found.append(entry["find"])
    for entry in lex["words"] + lex["phrases"]:
        pattern = re.compile(r"\b" + re.escape(entry["find"]).replace(r"\ ", r"\s+") + r"\b",
                             re.IGNORECASE)
        n = len(pattern.findall(text))
        if n:
            hits += n
            found.append(entry["find"])
    density = hits * 100 / nw
    score = scale(density, human=0.0, machine=4.0)
    detail = f"{hits} stock terms, {density:.1f} per 100 words"
    if found:
        detail += " (" + ", ".join(sorted(found)[:4]) + (", ..." if len(found) > 4 else "") + ")"
    return score, detail


def check_fingerprint(text):
    """Characters a phone keyboard does not produce."""
    invisible = sum(1 for c in text if unicodedata.category(c) == "Cf")
    em = text.count("—")
    curly = sum(text.count(c) for c in "‘’“”")
    # 「……」 is correct Chinese punctuation, so it is not a tell in Chinese.
    ellip = 0 if is_cjk(text) else text.count("…")
    nbsp = sum(text.count(c) for c in "   ")
    total = invisible * 4 + em * 2 + curly + ellip + nbsp
    per1k = total * 1000 / max(len(text), 1)
    score = scale(per1k, human=0.0, machine=12.0)
    detail = (f"{invisible} invisible, {em} em dash, {curly} curly quote, "
              f"{ellip} ellipsis, {nbsp} hard space")
    return score, detail


def check_voice(text, lex):
    """Contractions, person, and the shapes models default to."""
    nw = n_words(text)
    if nw < 25:
        return 50.0, "too short to judge"
    per100 = 100 / nw
    contractions = len(CONTRACTIONS.findall(text)) * per100
    person = len(PRONOUNS.findall(text)) * per100
    zh = is_cjk(text)
    if zh:
        contractions += len(ZH_PARTICLES.findall(text)) * per100
        person += len(ZH_PRONOUNS.findall(text)) * per100
    tells = 0
    names = []
    for s in lex["structures"] + lex.get("zh_structures", []):
        try:
            n = len(re.compile(s["regex"], re.MULTILINE).findall(text))
        except re.error:
            continue
        if n:
            tells += n
            names.append(s["id"])
    bullets = [len(b.split()) for b in re.findall(r"(?m)^\s*[-*•]\s+(.+)$", text)]
    uniform = (len(bullets) >= 3 and statistics.pstdev(bullets) < 1.6)
    if zh:
        score = (scale(contractions, human=ZH_CALIB["particles_human"], machine=0.0) * 0.35
                 + scale(person, human=ZH_CALIB["pronouns_human"], machine=1.0) * 0.35
                 + clamp(100 - tells * 22) * 0.30)
    else:
        score = (scale(contractions, human=3.0, machine=0.0) * 0.35
                 + scale(person, human=8.0, machine=1.0) * 0.35
                 + clamp(100 - tells * 22) * 0.30)
    if uniform:
        score -= 12
        names.append("uniform-bullets")
    detail = (f"{contractions:.1f} {'spoken particles' if zh else 'contractions'}, "
              f"{person:.1f} personal pronouns "
              f"per 100 words, {tells} structural tell(s)")
    if names:
        detail += " [" + ", ".join(names[:4]) + "]"
    return clamp(score), detail


CHECKS = ["BURSTINESS", "SPECIFICITY", "SLOP DENSITY", "FINGERPRINT", "VOICE"]


def run(text, lex):
    results = {}
    results["BURSTINESS"] = check_burstiness(text)
    results["SPECIFICITY"] = check_specificity(text)
    results["SLOP DENSITY"] = check_slop(text, lex)
    results["FINGERPRINT"] = check_fingerprint(text)
    results["VOICE"] = check_voice(text, lex)
    scores = [results[c][0] for c in CHECKS]
    # The weakest check drags the verdict: a detector only needs one signal.
    overall = statistics.mean(scores) * 0.6 + min(scores) * 0.4
    if is_cjk(text):
        verdict = "PASS" if overall >= ZH_CALIB["pass_overall"] and min(scores) >= ZH_CALIB["pass_min"] else (
            "REVIEW" if overall >= ZH_CALIB["review_overall"] else "FLAGGED")
    else:
        verdict = "PASS" if overall >= 70 and min(scores) >= 55 else (
            "REVIEW" if overall >= 50 else "FLAGGED")
    return results, overall, verdict


def bar(score, width=24):
    filled = round(score / 100 * width)
    return "#" * filled + "." * (width - filled)


def render(results, overall, verdict, label=None, out=sys.stdout):
    title = "AI DETECTION PANEL" + (f"  -  {label}" if label else "")
    print("\n" + title, file=out)
    print("=" * max(len(title), 62), file=out)
    for name in CHECKS:
        score, detail = results[name]
        print(f"  {name:<13} {bar(score)} {score:5.1f}", file=out)
        print(f"  {'':<13} {detail}", file=out)
    print("-" * 62, file=out)
    print(f"  {'HUMAN SCORE':<13} {bar(overall)} {overall:5.1f}   {verdict}", file=out)
    if verdict != "PASS":
        weakest = min(CHECKS, key=lambda c: results[c][0])
        print(f"\n  Weakest signal: {weakest}. Fix that first.", file=out)
    print("", file=out)


def main():
    ap = argparse.ArgumentParser(description="Score how machine-written a draft looks.")
    ap.add_argument("input", nargs="?", default="-", help="file, or - for stdin")
    ap.add_argument("compare", nargs="?", help="second file, to show before/after")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lang", default=None,
                    help="report language: en (default) or zh-TW; or set IG_SKILL_LANG")
    ap.add_argument("--lexicon", default=LEX)
    args = ap.parse_args()

    lex = json.load(open(args.lexicon, encoding="utf-8"))
    read = lambda p: sys.stdin.read() if p == "-" else open(p, encoding="utf-8").read()

    targets = [(args.input, read(args.input))]
    if args.compare:
        targets.append((args.compare, read(args.compare)))

    payload = []
    for name, text in targets:
        results, overall, verdict = run(text, lex)
        payload.append({
            "source": name,
            "checks": {k: {"score": round(v[0], 1), "detail": v[1]} for k, v in results.items()},
            "human_score": round(overall, 1),
            "verdict": verdict,
        })

    if args.json:
        print(json.dumps(payload if args.compare else payload[0], indent=2, ensure_ascii=False))
        return

    for (name, text), p in zip(targets, payload):
        results, overall, verdict = run(text, lex)
        render(results, overall, verdict, label=os.path.basename(name) if args.compare else None)
    if args.compare:
        a, b = payload
        delta = b["human_score"] - a["human_score"]
        print(f"  {a['human_score']:.1f} {a['verdict']}  ->  "
              f"{b['human_score']:.1f} {b['verdict']}   ({delta:+.1f})\n")

    sys.exit(0 if payload[-1]["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    # zh-tw fork: --lang zh-TW (or IG_SKILL_LANG=zh-TW) prints the report in
    # Traditional Chinese. Without it, main() runs exactly as upstream.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import zh_tw_out
    except ImportError:
        zh_tw_out = None
    if zh_tw_out is not None and zh_tw_out.requested():
        zh_tw_out.run("detect", main)
    else:
        main()
