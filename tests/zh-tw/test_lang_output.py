#!/usr/bin/env python3
"""zh-tw fork: tests for `--lang zh-TW` / IG_SKILL_LANG report output.

Run from the repo root:
  python3 -m unittest discover -s tests/zh-tw -v

What is checked
- No option, `--lang en`, and an unrelated IG_SKILL_LANG value all print the
  same English bytes and exit with the same code.
- `--lang zh-TW` and IG_SKILL_LANG=zh-TW give the same Chinese report.
- Chinese reports keep the exit code, carry the Chinese titles, and leave no
  English report sentences behind.
- --json keeps every key and verdict code; only human-readable text changes.
- The user's own text (cleaned draft, caption preview, hooks) is untouched.
- zh_tw_out.py is byte-identical in every skill folder that has a tool.
"""

import filecmp
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SK = os.path.join(ROOT, "skills")
FX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

TOOLS = {
    "detect": "ig-human/detect.py",
    "humanize": "ig-human/humanize.py",
    "caption": "ig-caption/caption.py",
    "hookscore": "ig-reel/hookscore.py",
    "beats": "ig-reel/beats.py",
    "swipe": "ig-viral/swipe.py",
}

CASES = [
    ("detect", ["ai-draft-en.txt"]),
    ("detect", ["ai-draft-zh.txt"]),
    ("detect", ["ai-draft-en.txt", "ai-draft-zh.txt"]),
    ("humanize", ["ai-draft-en.txt", "--report"]),
    ("humanize", ["ai-draft-zh.txt", "--report"]),
    ("caption", ["caption-en.txt", "--keywords", "client contracts,freelance pricing"]),
    ("caption", ["caption-zh.txt"]),
    ("hookscore", ["hooks-en.txt"]),
    ("hookscore", ["hooks-zh.txt"]),
    ("hookscore", ["--hook", "大家好，今天要跟大家分享 #AI 工具"]),
    ("hookscore", ["--hook", "Stop scrolling, in this video I'll show you"]),
    ("beats", ["script-en.txt", "--target", "30"]),
    ("beats", ["script-zh.txt", "--target", "30"]),
    ("swipe", ["captured-en.tsv"]),
    ("swipe", ["captured-zh.tsv"]),
]

# English report sentences that must not survive in a zh-TW report.
LEFTOVER = re.compile(
    r"AI DETECTION PANEL|HUMAN SCORE|Weakest|HUMANIZE REPORT|machine artefacts|"
    r"STRUCTURAL TELLS|CAPTION LINT|WHAT THE FEED SHOWS|VERDICT|lands whole|"
    r"visible window|HOOK SCORE|HOOK RANKING|DEALBREAKER|dealbreaker|weakest:|"
    r"Shoot the top one|payload at|tension marker|concrete marker|BEAT SHEET|"
    r"over target|under target|Loops:|No loop|SWIPE FILE|WHAT IS WORKING|"
    r"median hook|unclassified:|hand-collected|too short to judge|per 100 words|"
    r"per 100 characters|speaks to the viewer|first person|third person|"
    r"\b(?:PASS|WARN|FAIL|READY|REVIEW|FLAGGED|STRONG|WEAK)\b"
)

TITLES = {
    "detect": "AI 痕跡檢測", "humanize": "去機器味報告", "caption": "文案檢查",
    "hookscore": "開頭", "beats": "節拍表", "swipe": "爆款清單",
}


def fx(args):
    return [os.path.join(FX, a) if os.path.exists(os.path.join(FX, a)) else a for a in args]


def run(tool, args, lang=None, env_lang=None):
    env = dict(os.environ)
    env.pop("IG_SKILL_LANG", None)
    if env_lang is not None:
        env["IG_SKILL_LANG"] = env_lang
    cmd = [sys.executable, os.path.join(SK, TOOLS[tool])] + fx(args)
    if lang is not None:
        cmd += ["--lang", lang]
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, encoding="utf-8")
    return p.stdout, p.stderr, p.returncode


class DefaultStaysEnglish(unittest.TestCase):
    def test_no_option_equals_lang_en(self):
        for tool, args in CASES:
            for extra in ([], ["--json"]):
                with self.subTest(tool=tool, args=args + extra):
                    base = run(tool, args + extra)
                    self.assertEqual(base, run(tool, args + extra, lang="en"))
                    self.assertEqual(base, run(tool, args + extra, env_lang="fr"))

    def test_default_has_no_chinese_labels(self):
        out, err, _ = run("detect", ["ai-draft-en.txt"])
        self.assertIn("AI DETECTION PANEL", out)
        self.assertNotIn("痕跡", out + err)


class ChineseReports(unittest.TestCase):
    def test_flag_equals_env(self):
        for tool, args in CASES:
            with self.subTest(tool=tool, args=args):
                self.assertEqual(run(tool, args, lang="zh-TW"), run(tool, args, env_lang="zh-TW"))

    def test_text_reports(self):
        for tool, args in CASES:
            with self.subTest(tool=tool, args=args):
                en_out, en_err, en_code = run(tool, args)
                out, err, code = run(tool, args, lang="zh-TW")
                self.assertEqual(code, en_code, "exit code must not change")
                report = err if tool == "humanize" else out
                self.assertIn(TITLES[tool], report)
                # Remove the user's own text before looking for English leftovers.
                body = re.sub(r'(?m)^\s*\|.*\|$|^.*"[^"\n]*".*$', "", report)
                if tool == "beats":
                    body = re.sub(r"(?m)^  \d+:\d\d\.\d.*$", "", body)
                if tool == "humanize":
                    body = re.sub(r"(?m)^ +\d+x  .*$", "", body)
                left = LEFTOVER.findall(body)
                self.assertEqual(left, [], f"English left in {tool}: {left}")

    def test_leftover_check_catches_english(self):
        out, _, _ = run("detect", ["ai-draft-en.txt"])
        self.assertTrue(LEFTOVER.findall(out))

    def test_humanize_draft_untouched(self):
        for name in ("ai-draft-en.txt", "ai-draft-zh.txt"):
            en_out, _, _ = run("humanize", [name, "--report"])
            zh_out, _, _ = run("humanize", [name, "--report"], lang="zh-TW")
            self.assertEqual(en_out, zh_out)

    def test_caption_preview_untouched(self):
        en_out, _, _ = run("caption", ["caption-zh.txt"])
        zh_out, _, _ = run("caption", ["caption-zh.txt"], lang="zh-TW")
        box = lambda s: [l for l in s.splitlines() if l.startswith("  | ")]
        self.assertEqual(box(en_out), box(zh_out))
        self.assertIn("...更多 +", zh_out)

    def test_columns_line_up(self):
        from unicodedata import east_asian_width as eaw
        width = lambda s: sum(2 if eaw(c) in "WF" else 1 for c in s)
        for tool, args, n in (("detect", ["ai-draft-zh.txt"], 6),
                              ("hookscore", ["--hook", "大家好，今天要跟大家分享 #AI 工具"], 6)):
            out, _, _ = run(tool, args, lang="zh-TW")
            starts = [width(m.group(1)) for m in
                      (re.match(r"^(.*?)[#.]{24} +\d+\.\d", l) for l in out.splitlines()) if m]
            self.assertEqual(len(starts), n)
            self.assertEqual(set(starts), {16}, tool)   # same column as English

    def test_swipe_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "swipe.md")
            run("swipe", ["captured-zh.tsv", "--out", path], lang="zh-TW")
            with open(path, encoding="utf-8") as f:
                md = f.read()
            self.assertTrue(md.startswith("# 爆款清單"))
            self.assertIn("- 觀看數：", md)
            self.assertNotIn("Ranked by", md)


class JsonContract(unittest.TestCase):
    def keys(self, obj):
        if isinstance(obj, dict):
            return {k: self.keys(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.keys(v) for v in obj]
        return type(obj).__name__

    def test_json_shape_and_codes(self):
        for tool, args in CASES:
            with self.subTest(tool=tool, args=args):
                en, _, en_code = run(tool, args + ["--json"])
                zh, _, zh_code = run(tool, args + ["--json"], lang="zh-TW")
                self.assertEqual(en_code, zh_code)
                a, b = json.loads(en), json.loads(zh)
                self.assertEqual(self.keys(a), self.keys(b))
                for k in ("verdict", "score", "human_score", "status", "text", "hook",
                          "visible", "baseline", "formula"):
                    self.assertEqual(re.findall(rf'"{k}": ("[^"]*"|[\d.]+)', en),
                                     re.findall(rf'"{k}": ("[^"]*"|[\d.]+)', zh), k)

    def test_json_details_translated(self):
        zh = json.loads(run("detect", ["ai-draft-zh.txt", "--json"], lang="zh-TW")[0])
        self.assertTrue(zh["checks"]["BURSTINESS"]["detail"].startswith("句長變化係數"))
        hz = json.loads(run("hookscore", ["--hook", "大家好，今天要跟大家分享 #AI 工具", "--json"],
                            lang="zh-TW")[0])
        self.assertTrue(all(re.search(r"[\u4e00-\u9fff]", f) for f in hz["flags"]))


class ChineseCalibration(unittest.TestCase):
    def detect(self, name):
        out, _, code = run("detect", [name, "--json"])
        return json.loads(out), code

    def test_raw_ai_draft_still_flagged(self):
        d, code = self.detect("ai-draft-zh.txt")
        self.assertEqual(d["verdict"], "FLAGGED")
        self.assertEqual(run("detect", ["ai-draft-zh.txt"])[2], 1)   # text mode exits 1

    def test_english_draft_unchanged(self):
        d, _ = self.detect("ai-draft-en.txt")
        self.assertIn("(want 0.55+)", d["checks"]["BURSTINESS"]["detail"])

    def test_zh_uses_zh_calibration(self):
        sys.path.insert(0, os.path.join(SK, "ig-human"))
        import detect
        self.assertEqual(detect.ZH_CALIB["pass_overall"], 60.0)
        with open(os.path.join(SK, "ig-human", "slop.json"), encoding="utf-8") as f:
            lex = json.load(f)
        text = ("我上週把錶面檔案從 140 KiB 壓到 96 KiB，花了兩個晚上。"
                "其實最麻煩的不是程式。是圖示，每一張都要重畫。"
                "你如果也想做，先從一張圖開始就好，不要一次做完全部，真的會累死。"
                "我後來發現模擬器跟實機差很多，最後還是要戴在手上看。")
        _, overall, verdict = detect.run(text, lex)
        self.assertGreaterEqual(overall, detect.ZH_CALIB["review_overall"])
        self.assertNotEqual(verdict, "FLAGGED")


class SharedModule(unittest.TestCase):
    def test_copies_identical(self):
        copies = [os.path.join(SK, d, "zh_tw_out.py")
                  for d in ("ig-human", "ig-caption", "ig-reel", "ig-viral")]
        for c in copies[1:]:
            self.assertTrue(filecmp.cmp(copies[0], c, shallow=False), c)


if __name__ == "__main__":
    unittest.main()
