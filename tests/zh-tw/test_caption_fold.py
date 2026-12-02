#!/usr/bin/env python3
"""zh-tw fork: Chinese captions fold at the first paragraph break or ~40 chars.

Checked on desktop web (2026-12-01) and mobile web (Raven, 2026-12-02).
English captions stay on the upstream 125-character cut and do not stop
at a line break.
"""

import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FX = os.path.join(HERE, "fixtures")


def load_caption():
    path = os.path.join(ROOT, "skills", "ig-caption", "caption.py")
    spec = importlib.util.spec_from_file_location("caption_fold", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


caption = load_caption()


class ChineseFold(unittest.TestCase):
    def test_stops_at_first_paragraph_break(self):
        first = "想要我的 Garmin 錶面做法，留言「錶面」。"
        a = caption.analyse(first + "\n\n這是第二段，不應該出現在預覽裡。")
        self.assertEqual(a["truncate_at"], 40)
        self.assertEqual(a["visible"], first)
        self.assertTrue(a["truncated"])
        self.assertLessEqual(len(first), 40)

    def test_cuts_at_forty_without_a_break(self):
        text = "這是一段沒有換行的中文文案，後面還有很多字要接到四十個字之後才會被收起來看不見了。"
        self.assertGreater(len(text), 40)
        a = caption.analyse(text)
        self.assertEqual(a["truncate_at"], 40)
        self.assertEqual(a["visible"], text[:40])
        self.assertTrue(a["truncated"])

    def test_short_caption_fits(self):
        text = "想要錶面做法，留言「錶面」。"
        a = caption.analyse(text)
        self.assertEqual(a["visible"], text)
        self.assertFalse(a["truncated"])

    def test_fixture_uses_first_paragraph(self):
        with open(os.path.join(FX, "caption-zh.txt"), encoding="utf-8") as f:
            raw = f.read()
        a = caption.analyse(raw)
        first = raw.strip().split("\n", 1)[0]
        self.assertEqual(a["visible"], first)
        self.assertTrue(a["truncated"])
        self.assertEqual(a["truncate_at"], 40)

    def test_explicit_truncate_still_stops_at_break(self):
        first = "想要我的 Garmin 錶面做法，留言「錶面」。"
        a = caption.analyse(first + "\n\n第二段。", cut=125)
        self.assertEqual(a["truncate_at"], 125)
        self.assertEqual(a["visible"], first)


class EnglishUnchanged(unittest.TestCase):
    def test_still_cuts_at_125_across_line_breaks(self):
        text = ("I lost $18,000 on one missing contract.\n\n"
                "Here is the exact clause I now put in every contract I sign.")
        a = caption.analyse(text)
        self.assertEqual(a["truncate_at"], 125)
        self.assertIn("Here is the exact clause", a["visible"])
        self.assertTrue(len(a["visible"]) <= 125)

    def test_english_fixture_matches_125(self):
        with open(os.path.join(FX, "caption-en.txt"), encoding="utf-8") as f:
            raw = f.read()
        a = caption.analyse(raw)
        stripped = raw.strip()
        self.assertEqual(a["truncate_at"], 125)
        self.assertEqual(a["visible"], stripped[:125])
        self.assertTrue(a["truncated"])

    def test_chinese_tags_at_end_do_not_switch_rule(self):
        text = ("I lost $18,000 because of one missing clause in a contract, "
                "and I had read the thing twice.\n\n#潛水 #自製錶面 #推薦 #必看")
        a = caption.analyse(text)
        self.assertEqual(a["truncate_at"], 125)
        self.assertIn("I had read the thing twice", a["visible"])


if __name__ == "__main__":
    unittest.main()
