#!/usr/bin/env python3
"""zh-tw fork: the structure flags added for the Taiwan writing rules.

Run from the repo root:
  python3 -m unittest discover -s tests/zh-tw -v

What is checked
- Each new structure in slop.json (zh-empty-lead, zh-lets-look, zh-no-matter,
  zh-redefine, zh-consultant, zh-hope-helps) flags a typical AI sentence.
- None of them flags the plain sentences in the human-sounding fixtures.
- The structures only flag; humanize.py never rewrites those sentences.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HUMAN = os.path.join(ROOT, "skills", "ig-human")
FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

CASES = {
    "zh-empty-lead": "答案很簡單：先寫第一句。",
    "zh-lets-look": "接下來讓我們看看第二個功能。",
    "zh-no-matter": "無論你是創業者還是上班族，都用得到。",
    "zh-redefine": "這個工具重新定義了內容創作。",
    "zh-consultant": "這套流程能降低決策成本。",
    "zh-hope-helps": "希望這篇對你有幫助。",
}


def structs():
    d = json.load(open(os.path.join(HUMAN, "slop.json"), encoding="utf-8"))
    return {s["id"]: s for s in d["zh_structures"]}


class WritingRuleStructures(unittest.TestCase):
    def test_each_new_structure_flags_its_sentence(self):
        S = structs()
        for sid, sentence in CASES.items():
            self.assertIn(sid, S)
            self.assertTrue(re.search(S[sid]["regex"], sentence), sid)

    def test_plain_fixtures_are_not_flagged(self):
        S = structs()
        for name in ("caption-zh.txt", "script-zh.txt"):
            text = open(os.path.join(FX, name), encoding="utf-8").read()
            for sid in CASES:
                self.assertFalse(re.search(S[sid]["regex"], text), (name, sid))

    def test_humanize_flags_but_does_not_rewrite(self):
        text = "答案很簡單：先寫第一句。\n希望這篇對你有幫助。\n"
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.txt")
            out = os.path.join(d, "out.txt")
            open(src, "w", encoding="utf-8").write(text)
            r = subprocess.run(
                [sys.executable, os.path.join(HUMAN, "humanize.py"), src, "-o", out, "--report", "--lang", "zh-TW"],
                capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(open(out, encoding="utf-8").read(), text)
            self.assertIn("空導語", r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
