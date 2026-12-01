#!/usr/bin/env python3
"""zh-tw fork: re-check detect.py's Chinese calibration on your own samples.

  python3 tests/zh-tw/calibrate_detect.py --human my-writing/ --machine bot-captions/ [--raw raw-ai/]

Each folder holds .txt files, one sample per file, caption length (about
200-450 characters). Footer lines (links, 資料來源, hashtag-only lines) are
dropped first so a sign-off does not decide the score. Prints the score
distribution per group, the PASS / REVIEW / FLAGGED counts with the current
ZH_CALIB, AUC (chance that a human sample outscores a machine one; 0.5 is a
coin flip) and the best single cut on the overall score.

It does not change anything. To recalibrate, edit ZH_CALIB in
skills/ig-human/detect.py: put review_overall near the human 10th percentile,
pass_overall near the human median, pass_min near the human 25th percentile of
the weakest check, then re-run this script and the tests.
"""

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
SK = os.path.join(HERE, "..", "..", "skills", "ig-human")
sys.path.insert(0, SK)
import detect  # noqa: E402

LEX = json.load(open(os.path.join(SK, "slop.json"), encoding="utf-8"))


def body(t):
    keep = []
    for line in t.splitlines():
        s = line.strip()
        if re.search(r"https?://|github\.com|\.tw\b|\.com\b", s):
            continue
        if s.startswith(("資料來源", "來源", "#")):
            continue
        keep.append(line)
    return "\n".join(keep).strip() + "\n"


def q(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * (len(v) - 1) + 0.5))]


def auc(h, m):
    return sum((a > b) + 0.5 * (a == b) for a in h for b in m) / (len(h) * len(m))


def score(folder):
    out = []
    for f in sorted(glob.glob(os.path.join(folder, "*.txt"))):
        t = body(open(f, encoding="utf-8").read())
        results, overall, verdict = detect.run(t, LEX)
        out.append((os.path.basename(f), overall, min(r[0] for r in results.values()), verdict))
    return out


def main():
    ap = argparse.ArgumentParser(description="Check detect.py's Chinese calibration.")
    ap.add_argument("--human", required=True)
    ap.add_argument("--machine", required=True)
    ap.add_argument("--raw", help="optional: unedited AI drafts")
    args = ap.parse_args()
    groups = {"human": score(args.human), "machine": score(args.machine)}
    if args.raw:
        groups["raw"] = score(args.raw)
    print("ZH_CALIB", detect.ZH_CALIB)
    for g, rows in groups.items():
        o = [r[1] for r in rows]
        c = Counter(r[3] for r in rows)
        print(f"{g:<8} n={len(o):<3} min={min(o):5.1f} p10={q(o, .1):5.1f} p25={q(o, .25):5.1f} "
              f"median={q(o, .5):5.1f} p90={q(o, .9):5.1f} max={max(o):5.1f}   "
              f"PASS {c['PASS']}  REVIEW {c['REVIEW']}  FLAGGED {c['FLAGGED']}")
    h = [r[1] for r in groups["human"]]
    print(f"human weakest check: p10={q([r[2] for r in groups['human']], .1):.1f} "
          f"p25={q([r[2] for r in groups['human']], .25):.1f}")
    for g in [k for k in groups if k != "human"]:
        m = [r[1] for r in groups[g]]
        best = min((((sum(x < t for x in h) / len(h)) + (sum(x >= t for x in m) / len(m))) / 2, t)
                   for t in sorted(set(h + m)))
        print(f"human vs {g}: AUC {auc(h, m):.2f}; best single cut {best[1]:.1f}, "
              f"balanced error {best[0]:.0%}")


if __name__ == "__main__":
    main()
