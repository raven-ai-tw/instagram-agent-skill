#!/usr/bin/env python3
"""
zh_tw_out.py - zh-tw fork: print the tools' reports in Traditional Chinese
(Taiwan wording).

Opt in with `--lang zh-TW` on any tool, or set IG_SKILL_LANG=zh-TW. Without
either, this module does nothing and every tool prints exactly what the
original English version prints.

How it works: the tool runs unchanged, its terminal output is captured, and
the English report phrases are rewritten into Chinese. In --json mode only
human-readable fields ("detail", "fix", "notes", "flags", "name") are
translated; keys and verdict codes (PASS, WARN, STRONG ...) stay English so
scripts that read the JSON keep working. The user's own text (captions,
hooks, cleaned drafts) is never touched.

This file is identical in every skill folder that has a tool, so a single
skill folder still works when it is copied on its own.
"""

import json
import os
import re
import sys
import tempfile
import unicodedata

ENV = "IG_SKILL_LANG"
ZH_CODES = {"zh-tw", "zh", "zh-hant", "zh-hant-tw", "tw"}


def requested(argv=None):
    """True when --lang (or IG_SKILL_LANG) asks for Traditional Chinese."""
    argv = sys.argv[1:] if argv is None else argv
    val = None
    for i, a in enumerate(argv):
        if a == "--lang" and i + 1 < len(argv):
            val = argv[i + 1]
        elif a.startswith("--lang="):
            val = a.split("=", 1)[1]
    if val is None:
        val = os.environ.get(ENV, "")
    return val.strip().lower().replace("_", "-") in ZH_CODES


def add_lang_arg(ap):
    """Document the option in --help. Parsing is done by requested()."""
    ap.add_argument("--lang", default=None,
                    help="report language: en (default) or zh-TW; "
                         "or set IG_SKILL_LANG=zh-TW")


def dwidth(s):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def fit(label, width, min_gap=1):
    """Pad a label to a display width (CJK counts 2 columns)."""
    return label + " " * max(min_gap, width - dwidth(label))


# --------------------------------------------------------------------------
# Shared words
VERDICTS = {
    "PASS": "通過", "WARN": "注意", "FAIL": "要改",
    "READY": "可以發", "REVIEW": "再看看", "FIX": "要修改", "FLAGGED": "像機器寫的",
    "STRONG": "強", "OK": "普通", "WEAK": "弱",
}


def _label_rule(indent, labels, width, gap=1):
    """`indent + LABEL + padding` at a line start -> Chinese label, re-padded
    so the columns after it still line up."""
    alt = "|".join(re.escape(k) for k in sorted(labels, key=len, reverse=True))
    rx = re.compile(r"(?m)^(" + re.escape(indent) + r")(" + alt + r")( +)")

    def repl(m):
        total = len(m.group(2)) + len(m.group(3))
        return m.group(1) + fit(labels[m.group(2)], max(total, width), gap)
    return rx, repl


def _heading_rule(titles):
    """A title line underlined with '-' * len(title): re-underline by width."""
    alt = "|".join(re.escape(k) for k in sorted(titles, key=len, reverse=True))
    rx = re.compile(r"(?m)^(" + alt + r")\n-+$")
    return rx, lambda m: titles[m.group(1)] + "\n" + "-" * dwidth(titles[m.group(1)])


def _sub(pattern, repl, flags=0):
    return re.compile(pattern, flags), repl


# --------------------------------------------------------------------------
# detect.py
DETECT_LABELS = {"BURSTINESS": "句長變化", "SPECIFICITY": "具體程度",
                 "SLOP DENSITY": "套話密度", "FINGERPRINT": "機器符號",
                 "VOICE": "口語感", "HUMAN SCORE": "人味總分"}
DETECT_DETAIL = [
    _sub(r"too short to judge", "太短，無法判斷"),
    _sub(r"variation (\S+) across (\d+) sentences \(want 0\.55\+\)",
         r"句長變化係數 \1，共 \2 句（建議 0.55 以上）"),
    _sub(r"(\d+) concrete markers, (\S+) per 100 words \(want 4\+\)",
         r"具體事物 \1 個，每百詞 \2 個（建議 4 個以上）"),
    _sub(r"(\d+) stock terms, (\S+) per 100 words \((.*)\)$",
         lambda m: f"套話 {m.group(1)} 個，每百詞 {m.group(2)} 個（" + m.group(3).replace(", ", "、") + "）", re.M),
    _sub(r"(\d+) stock terms, (\S+) per 100 words", r"套話 \1 個，每百詞 \2 個"),
    _sub(r"(\d+) invisible, (\d+) em dash, (\d+) curly quote, (\d+) ellipsis, (\d+) hard space",
         r"隱形字元 \1、破折號 \2、彎引號 \3、刪節號 \4、不換行空格 \5"),
    _sub(r"(\S+) spoken particles, (\S+) personal pronouns per 100 words, (\d+) structural tell\(s\)",
         r"每百詞語助詞 \1、人稱代名詞 \2，句型破綻 \3 個"),
    _sub(r"(\S+) contractions, (\S+) personal pronouns per 100 words, (\d+) structural tell\(s\)",
         r"每百詞縮寫 \1、人稱代名詞 \2，句型破綻 \3 個"),
    _sub(r"^empty$", "沒有內容", re.M),
]
DETECT_TEXT = [
    _sub(r"(?m)^AI DETECTION PANEL", "AI 痕跡檢測"),
    _label_rule("  ", DETECT_LABELS, 14),
    _sub(r"(?m)(\d\.\d)   (PASS|REVIEW|FLAGGED)$", lambda m: m.group(1) + "   " + VERDICTS[m.group(2)]),
    _sub(r"(?m)^  Weakest signal: (.+?)\. Fix that first\.$",
         lambda m: "  最弱的一項：" + DETECT_LABELS.get(m.group(1), m.group(1)) + "。先修這一項。"),
    _sub(r"(?m)(\d\.\d) (PASS|REVIEW|FLAGGED)(?=  ->|   \()",
         lambda m: m.group(1) + " " + VERDICTS[m.group(2)]),
] + DETECT_DETAIL

# --------------------------------------------------------------------------
# humanize.py (report only; the cleaned draft is never translated)
UNICODE_ZH = {
    "ARABIC LETTER MARK": "阿拉伯文字方向標記", "EM SPACE": "全形寬空格",
    "EN SPACE": "半形寬空格", "FIGURE SPACE": "數字寬空格",
    "INVISIBLE SEPARATOR": "隱形分隔符", "LEFT-TO-RIGHT MARK": "左至右標記",
    "MONGOLIAN VOWEL SEPARATOR": "蒙古文母音分隔符",
    "NARROW NO-BREAK SPACE": "窄不換行空格", "NO-BREAK SPACE": "不換行空格",
    "RIGHT-TO-LEFT MARK": "右至左標記", "SOFT HYPHEN": "隱形連字號",
    "TAG CHARACTERS (invisible ASCII smuggling)": "標籤字元（夾帶隱形英數字）",
    "THIN SPACE": "窄空格", "WORD JOINER": "連字符",
    "ZERO WIDTH JOINER": "零寬連接符", "ZERO WIDTH NO-BREAK SPACE / BOM": "零寬不換行空格／BOM",
    "ZERO WIDTH NON-JOINER": "零寬不連接符", "ZERO WIDTH SPACE": "零寬空格",
    "other invisible format chars": "其他隱形格式字元",
    "EM DASH": "破折號", "EN DASH": "短破折號", "LEFT SINGLE QUOTE": "左單彎引號",
    "RIGHT SINGLE QUOTE": "右單彎引號", "LEFT DOUBLE QUOTE": "左雙彎引號",
    "RIGHT DOUBLE QUOTE": "右雙彎引號", "HORIZONTAL ELLIPSIS": "刪節號",
    "PRIME": "撇號", "MIDDLE DOT": "間隔號", "BULLET": "項目符號",
    "RIGHTWARDS ARROW": "右箭頭",
}
STRUCTURE_ZH = {
    '"It\'s not just X, it\'s Y"': ("「不只是 X，而是 Y」",
        "只說你真正要講的那一件事，刪掉鋪陳的那一半。"),
    '"Not only X but also Y"': ("「不僅 X，也 Y」", "拆成兩句，或刪掉比較弱的那一半。"),
    '"It isn\'t about X. It\'s about Y."': ("「重點不是 X，而是 Y」", "直接講 Y。先否定再翻轉就是破綻。"),
    "One-word rhetorical question line": ("單獨一行的自問句", "直接在句子裡回答，不要故弄玄虛。"),
    '"Here\'s what I learned"': ("「我學到的是」", "直接講學到什麼，不用先預告。"),
    "Rule-of-three triad": ("三件一組的排比", "改成兩項或四項。三項是 AI 預設的節奏。"),
    "Rocket / fire / bulb / sparkle / dart emoji": ("火箭／火／燈泡／閃亮／飛鏢表情符號",
        "最多一個表情符號，而且不要用這五個。"),
    "Hashtag wall (5+)": ("一整排主題標籤（5 個以上）", "用三個標籤就好，堆一整排已經沒有加分。"),
    "Model self-reference": ("AI 自稱", "刪掉這一句。"),
    "Essay-closer opener": ("作文式總結開頭", "貼文不需要結論段。"),
    "Reflex engagement bait": ("反射式討互動", "只問你才問得出來、跟上面內容直接相關的問題。"),
    '"Stop scrolling" opener': ("「別滑走」開頭",
        "讓人停下來的應該是內容本身。開口要注意力，代表你還沒讓人想停。"),
    'Video preamble ("in this video I\'m going to show you")': ("影片開場白（這支影片要跟你分享）",
        "刪掉，直接從重點開始。前兩秒決定整支 Reels。"),
    "Emoji bullet list": ("用表情符號當項目符號", "改用連字號或換行。表情符號清單是文案裡最像模板的寫法。"),
    "Three or more shouted words in a row": ("連續三個以上全大寫的字", "全大寫是音量鈕，不是螢光筆。最多一個字。"),
    "Reflex follow or tag bait": ("反射式求追蹤、求標記",
        "只要求這篇真的值得的那一個動作。每篇都求追蹤，觀眾會學會忽略所有要求。"),
}
FAMILY_ZH = {"adjectives": "形容詞", "closers": "結尾", "connectives": "連接詞",
             "nouns": "名詞", "openers": "開頭", "verbs": "動詞"}


def _hum_name(s):
    for k, (zn, _fx) in STRUCTURE_ZH.items():
        if s == k:
            return zn
    m = re.match(r"^(U\+[0-9A-F]+(?:-[0-9A-F]+)?|\S) (.+)$", s)
    if m and m.group(2) in UNICODE_ZH:
        return m.group(1) + " " + UNICODE_ZH[m.group(2)]
    if s in UNICODE_ZH:
        return UNICODE_ZH[s]
    return s


HUMANIZE_FIX_EN = {
    "Say the one thing you actually mean. Delete the setup half.": '"It\'s not just X, it\'s Y"',
    "Split into two sentences, or drop the weaker half.": '"Not only X but also Y"',
    "Lead with Y. The reversal is the tell.": '"It isn\'t about X. It\'s about Y."',
    "Answer it inline instead of staging a reveal.": "One-word rhetorical question line",
    "State the lesson. Skip the announcement.": '"Here\'s what I learned"',
    "Two items or four. Three is the model's default rhythm.": "Rule-of-three triad",
    "One emoji max, and not one of these five.": "Rocket / fire / bulb / sparkle / dart emoji",
    "Three hashtags. LinkedIn stopped rewarding the wall.": "Hashtag wall (5+)",
    "Delete the sentence.": "Model self-reference",
    "A post does not need a conclusion paragraph.": "Essay-closer opener",
    "Ask a question only you could ask, about the specific thing above it.": "Reflex engagement bait",
    "The scroll-stop has to be the claim itself. Asking for attention is the tell that you have not earned it.": '"Stop scrolling" opener',
    "Delete it and start at the payoff. The first two seconds decide the whole reel.": 'Video preamble ("in this video I\'m going to show you")',
    "Use a hyphen or a line break. Emoji bullets are the single most template-looking thing in a caption.": "Emoji bullet list",
    "Caps are a volume knob, not a highlighter. One word, at most.": "Three or more shouted words in a row",
    "Ask for the one action this post actually earns. The generic ask trains the audience to ignore every ask.": "Reflex follow or tag bait",
}
HUMANIZE_DETAIL = [
    _sub(r"Uniform sentence length \(variation (\S+)\)", r"句長太平均（變化係數 \1）"),
    _sub(r"Break one sentence in half\. Let another run long\. Machines write even\.",
         "把一句拆成兩半，讓另一句拉長。機器寫的句子長度都差不多。"),
] + [_sub(re.escape(fx), STRUCTURE_ZH[name][1]) for fx, name in HUMANIZE_FIX_EN.items()]


def _hum_line(m):
    """`  3x  NAME  -> to` and `  3x  find  -> replace   [family]`."""
    count, name, rest = m.group(1), m.group(2), m.group(3) or ""
    rest = {"delete": "刪除", "space": "換成空格", "(space)": "（空格）",
            "(deleted)": "（刪除）"}.get(rest, rest)
    rest = re.sub(r"^\(deleted\)(?=   \[)", "（刪除）", rest)
    rest = re.sub(r"   \[(\w+)\]$", lambda f: "   [" + FAMILY_ZH.get(f.group(1), f.group(1)) + "]", rest)
    out = f"  {count}x  {_hum_name(name)}"
    return out + (f"  -> {rest}" if m.group(3) is not None else "")


HUMANIZE_TEXT = [
    _heading_rule({"HUMANIZE REPORT": "去機器味報告", "1. INVISIBLE CHARACTERS": "1. 隱形字元",
                   "2. TYPOGRAPHY": "2. 標點符號", "3. SLOP LEXICON": "3. 套話詞庫",
                   "4. STRUCTURAL TELLS  (not auto-fixed - rewrite these yourself)":
                       "4. 句型破綻（不會自動修，請自己改寫）",
                   "CLEAN": "很乾淨"}),
    _sub(r"(?m)^(\d+) machine artefacts removed, (\d+) structural tells flagged for rewrite$",
         r"已移除 \1 個機器痕跡，標出 \2 個要自己改寫的句型"),
    _sub(r"(?m)^  Nothing to strip\.$", "  沒有需要清掉的東西。"),
    _sub(r"(?m)^  ([ \d]{2}\d)x  (.+?)(?:  -> (.*))?$", _hum_line),
    _sub(r"(?m)^wrote (.+)$", r"已寫入 \1"),
] + HUMANIZE_DETAIL

# --------------------------------------------------------------------------
# caption.py
CAPTION_CHECKS = {"LENGTH": "長度", "FIRST LINE": "第一行", "HOOK IS CONCRETE": "開頭有具體事物",
                  "HASHTAGS": "主題標籤", "TAG PLACEMENT": "標籤位置", "LINKS": "連結",
                  "ONE ASK": "單一行動呼籲", "EMOJI": "表情符號", "SEARCH TERMS": "搜尋關鍵字"}
ASK_ZH = {"comment a keyword": "留言關鍵字", "DM me": "私訊我", "save this": "收藏",
          "share this": "分享", "follow": "追蹤", "link in bio": "簡介連結",
          "swipe or tap": "滑動或點擊", "answer a question": "回答問題"}


def _asks(s):
    return "、".join(ASK_ZH.get(x.strip(), x.strip()) for x in s.split(","))


CAPTION_DETAIL = [
    _sub(r"(\d+) / (\d+) characters, (\d+) over the limit", r"\1 / \2 字元，超過上限 \3 字元"),
    _sub(r"(\d+) / (\d+) characters", r"\1 / \2 字元"),
    _sub(r"the caption opens on a blank line", "文案第一行是空白"),
    _sub(r"opens on a hashtag or a mention, which is the one position worth a sentence",
         "第一行就放主題標籤或標記帳號，浪費了最值得寫一句話的位置"),
    _sub(r"(\d+) characters, so it gets cut at (\d+) mid-thought\. Fine if the cut is a cliffhanger, "
         r"bad if it is a subordinate clause",
         r"第一行有 \1 字元，會在第 \2 字元被切斷。切在懸念上沒關係，切在半句話就不好"),
    _sub(r"(\d+) characters, lands whole", r"第一行 \1 字元，完整顯示"),
    _sub(r"(\d+) number\(s\) or name\(s\) in the visible window - nothing checkable before the tap",
         r"看得到的範圍內有 \1 個數字或名稱，點開前沒有任何可查證的東西"),
    _sub(r"(\d+) number\(s\) or name\(s\) in the visible window", r"看得到的範圍內有 \1 個數字或名稱"),
    _sub(r"(\d+) tags, over Instagram's cap of (\d+)\. Tags past the fifth do not count and the block reads as old",
         r"標籤 \1 個，超過 IG 上限 \2 個。第五個之後不算數，一整排標籤也顯得過時"),
    _sub(r"(\d+) tags, at the cap, and (\d+) of them generic\. Spend the five on topics",
         r"標籤 \1 個，已到上限，其中 \2 個太空泛。五個名額請用在主題上"),
    _sub(r"(\d+) tags, (\d+) of them generic \((.*?)\)\. Those describe nothing",
         r"標籤 \1 個，其中 \2 個太空泛（\3），這些標籤沒有描述任何內容"),
    _sub(r"(\d+) tag\(s\): ", r"標籤 \1 個："),
    _sub(r"(\d+) tag\(s\)", r"標籤 \1 個"),
    _sub(r"no tags to place", "沒有標籤"),
    _sub(r"a hashtag is inside the visible window, spending feed space on a label",
         "有標籤落在看得到的範圍內，佔掉動態的顯示空間"),
    _sub(r"tags are below the fold", "標籤都在「更多」之後"),
    _sub(r"(\d+) link\(s\) in the caption, and captions are not clickable\. Move it to the bio or the DM",
         r"文案裡有 \1 個連結，但文案的連結不能點。請改放簡介或私訊"),
    _sub(r"no dead links in the body", "內文沒有點不了的連結"),
    _sub(r"one call to action: (.*)", lambda m: "只有一個行動呼籲：" + _asks(m.group(1))),
    _sub(r"no call to action\. Decide what this post is for", "沒有行動呼籲。先想清楚這篇要觀眾做什麼"),
    _sub(r"(\d+) asks \((.*?)\)\. Two asks is the same as none",
         lambda m: f"行動呼籲 {m.group(1)} 個（{_asks(m.group(2))}）。要求兩件事，等於沒要求"),
    _sub(r"(\d+) emoji, (\S+) per 100 characters - reads as decoration",
         r"表情符號 \1 個，每 100 字元 \2 個，看起來像裝飾"),
    _sub(r"(\d+) emoji, (\S+) per 100 characters", r"表情符號 \1 個，每 100 字元 \2 個"),
    _sub(r"(\d+)/(\d+) present, (\d+) in the visible window", r"\1/\2 個有出現，其中 \3 個在看得到的範圍內"),
    _sub(r"(\d+)/(\d+) present", r"\1/\2 個有出現"),
    _sub(r"\. Missing: (.*)", r"。缺少：\1"),
]


def _cap_row(m):
    st, chk = m.group(1), m.group(3)
    return "  " + fit(VERDICTS[st], 5) + " " + fit(CAPTION_CHECKS[chk], 17)


def _cap_tail(m):
    total = len(m.group(2)) + 1 + len(m.group(3)) + 1
    zh = {"... more": "...更多", "(whole caption fits)": "（整篇都看得到）"}[m.group(3)]
    return m.group(1) + "-" * max(1, total - dwidth(zh) - 2) + " " + zh + " +"


CAPTION_TEXT = [
    _sub(r"(?m)^CAPTION LINT  ·  (\d+) / (\d+) chars  ·  (\d+) hashtags  ·  (\d+) ask\(s\)$",
         r"文案檢查  ·  \1 / \2 字元  ·  主題標籤 \3 個  ·  行動呼籲 \4 個"),
    _sub(r"(?m)^  WHAT THE FEED SHOWS$", "  動態裡看得到的部分"),
    _sub(r"(?m)^(  \+)(-+) (\.\.\. more|\(whole caption fits\)) \+$", _cap_tail),
    _sub(r"(?m)^  (PASS|WARN|FAIL)( +)(" + "|".join(re.escape(k) for k in
         sorted(CAPTION_CHECKS, key=len, reverse=True)) + r") +", _cap_row),
    _sub(r"(?m)^  VERDICT  (READY|REVIEW|FIX)$", lambda m: "  結論  " + VERDICTS[m.group(1)]),
] + CAPTION_DETAIL

# --------------------------------------------------------------------------
# hookscore.py
HOOK_LABELS = {"LENGTH": "長度", "SPECIFICITY": "具體程度", "STAKES": "利害關係",
               "FRONTLOAD": "重點前置", "ADDRESS": "對觀眾說話", "HOOK SCORE": "開頭總分"}
HOOK_DETAIL = [
    _sub(r"(\d+) CJK chars \+ (\d+) Latin words \(~(\d+) word-equivalents\), ~(\S+)s spoken \(want ~2-4s\)",
         r"中文 \1 字＋英文 \2 詞（約等於 \3 個英文詞），講完約 \4 秒（建議 2～4 秒）"),
    _sub(r"(\d+) words, (\d+) chars, ~(\S+)s spoken \(want 5-12 words\)",
         r"\1 個詞、\2 字元，講完約 \3 秒（建議 5～12 個詞）"),
    _sub(r"(\d+) concrete marker\(s\) - no number, no name, nothing checkable",
         r"具體事物 \1 個，沒有數字、沒有名稱，沒有可查證的東西"),
    _sub(r"(\d+) concrete marker\(s\): ", r"具體事物 \1 個："),
    _sub(r"(\d+) tension marker\(s\) - nothing is at stake in this line",
         r"張力詞 \1 個，這句話沒有任何利害關係"),
    _sub(r"(\d+) tension marker\(s\): (.*)",
         lambda m: f"張力詞 {m.group(1)} 個：" + re.sub(r"(^|, )a price(?=,|$)", r"\1價格", m.group(2))),
    _sub(r"no payload word anywhere in the line", "整句都沒有重點詞"),
    _sub(r"payload at character (\d+), could move forward", r"重點在第 \1 個字，可以再往前"),
    _sub(r"payload at character (\d+), too late", r"重點在第 \1 個字，太晚了"),
    _sub(r"payload at character (\d+)", r"重點在第 \1 個字"),
    _sub(r"payload at word (\d+), could move forward", r"重點在第 \1 個詞，可以再往前"),
    _sub(r"payload at word (\d+), too late", r"重點在第 \1 個詞，太晚了"),
    _sub(r"payload at word (\d+)", r"重點在第 \1 個詞"),
    _sub(r'; weak opener "(.*?)"', r"；用了弱開場「\1」"),
    _sub(r"speaks to the viewer \(你\)", "直接對觀眾說話（你）"),
    _sub(r"speaks to the viewer", "直接對觀眾說話"),
    _sub(r'imperative opener \("(.*?)"\)', r"命令句開頭（「\1」）"),
    _sub(r"imperative opener", "命令句開頭"),
    _sub(r"first person \(我\), no viewer named", "第一人稱（我），沒有對著觀眾"),
    _sub(r"first person, no viewer named", "第一人稱，沒有對著觀眾"),
    _sub(r"third person, nobody in the room", "第三人稱，沒有對著任何人"),
    _sub(r"^empty$", "沒有內容", re.M),
    _sub(r'Opens with "別滑走"\. Asking for attention proves you have not earned it\.',
         "用「別滑走」開頭。開口要注意力，代表你還沒讓人想停。"),
    _sub(r"Video preamble \(這支影片／今天要分享\)\. Delete it and open on the payoff\.",
         "影片開場白（這支影片／今天要分享）。刪掉，直接從重點開始。"),
    _sub(r"Greeting \(大家好\)\. Nobody came to the feed to be greeted\.",
         "打招呼（大家好）。沒有人滑動態是為了被打招呼。"),
    _sub(r'Opens with "stop scrolling"\. Asking for attention proves you have not earned it\.',
         "用「stop scrolling」開頭。開口要注意力，代表你還沒讓人想停。"),
    _sub(r"Video preamble\. Delete it and open on the payoff\.", "影片開場白。刪掉，直接從重點開始。"),
    _sub(r"Greeting\. Nobody came to the feed to be greeted\.", "打招呼。沒有人滑動態是為了被打招呼。"),
    _sub(r"Hashtag in the hook\. Hashtags belong at the bottom of the caption, if anywhere\.",
         "開頭放了主題標籤。標籤要放就放在文案最下面。"),
    _sub(r"Emoji in the hook\. On-screen text at hook size has room for words or for an emoji, not both\.",
         "開頭放了表情符號。開頭字卡的大字只放得下文字或表情符號其中一種。"),
]


HOOK_TEXT = [
    _sub(r"(?m)^HOOK SCORE$", "開頭評分"),
    _sub(r"(?m)^HOOK RANKING$", "開頭排名"),
    _label_rule("  ", HOOK_LABELS, 14),
    _sub(r"(?m)(\d\.\d)   (STRONG|OK|WEAK)$", lambda m: m.group(1) + "   " + VERDICTS[m.group(2)]),
    _sub(r"(?m)^  DEALBREAKER  ", "  致命傷  "),
    _sub(r"(?m)^  Weakest property: (.+?)\. Fix that one and re-run\.$",
         lambda m: "  最弱的一項：" + HOOK_LABELS.get(m.group(1), m.group(1)) + "。先修這一項再重跑。"),
    _sub(r"(?m)^(->|  ) ([ \d]{2}\d\.\d) (STRONG|OK|WEAK) *", lambda m: m.group(1) + " " + m.group(2)
         + " " + fit(VERDICTS[m.group(3)], 7)),
    _sub(r"(?m)^        weakest: (\S+) \((\d+)\)$",
         lambda m: "        最弱：" + HOOK_LABELS.get(m.group(1), m.group(1)) + "（" + m.group(2) + "）"),
    _sub(r"(?m)^        dealbreaker: ", "        致命傷："),
    _sub(r"(?m)^Shoot the top one\. If the top one is under 50, none of these are the hook\.$",
         "拍第一名。如果第一名不到 50 分，這幾句都不適合當開頭。"),
    _sub(r"(?m)^nothing to score$", "沒有可以評分的內容"),
] + HOOK_DETAIL

# --------------------------------------------------------------------------
# beats.py
BEAT_LABELS = {"HOOK/CTA": "頭尾", "HOOK": "開頭", "CTA": "收尾", "MID": "中段"}
BEATS_DETAIL = [
    _sub(r"hook runs (\S+)s, past the (\d+)s mark", r"開頭要講 \1 秒，超過 \2 秒"),
    _sub(r"(\S+)s on one beat", r"同一拍停了 \1 秒"),
    _sub(r"Beat 1 takes (\S+)s to say\. Cut it to (\d+) words \(about (\d+) Chinese characters\) or fewer, "
         r"or the hook lands after the decision has been made\.",
         r"第 1 拍要講 \1 秒。請縮到 \2 個英文詞（約 \3 個中文字）以內，不然開頭還沒講完，觀眾已經決定要不要滑走。"),
    _sub(r"Beat 1 has no number and no name in it\. Hooks without something checkable are the ones that get scrolled\.",
         "第 1 拍沒有數字也沒有名稱。開頭沒有可查證的東西，最容易被滑走。"),
    _sub(r"Beat\(s\) (.*?) run past (\d+)s\. Either split the line or change what is on screen inside it\. "
         r"A static frame is where people leave\.",
         lambda m: "第 " + m.group(1).replace(", ", "、") + f" 拍超過 {m.group(2)} 秒。把這句拆開，或在這段裡換畫面。畫面停住不動，觀眾就會離開。"),
    _sub(r"Beats (\d+)-(\d+) have nothing concrete in them\. Put a number, a name or a price in one of them\.",
         r"第 \1～\2 拍都沒有具體事物。在其中一拍放進數字、名稱或價格。"),
    _sub(r'Loops: the last beat repeats "(.*?)" from the hook\. Second watches are free reach\.',
         lambda m: "有首尾呼應：最後一拍重複了開頭的「" + m.group(1).replace(", ", "、") + "」。觀眾重看一次，就是免費的觸及。"),
    _sub(r"No loop\. The last beat shares no word with the hook, so the video ends flat\. "
         r"Echoing one word from beat 1 is the cheapest replay you get\.",
         "沒有首尾呼應。最後一拍和開頭沒有共同的詞，影片結束得很平淡。結尾呼應第 1 拍的一個詞，是最省力的重看設計。"),
    _sub(r"Length is on target \((\S+)s against (\S+)s\)\.", r"長度符合目標（\1 秒，目標 \2 秒）。"),
    _sub(r"(\S+)s over target\. Cut about (\d+) Chinese characters\.", r"比目標多 \1 秒。大約刪掉 \2 個中文字。"),
    _sub(r"(\S+)s over target\. Cut about (\d+) words\.", r"比目標多 \1 秒。大約刪掉 \2 個詞。"),
    _sub(r"(\S+)s under target\. Either add (\d+) Chinese characters or shoot it short\. Short is usually right\.",
         r"比目標少 \1 秒。可以補大約 \2 個中文字，或就拍短一點。通常短一點比較好。"),
    _sub(r"(\S+)s under target\. Either add (\d+) words or shoot it short\. Short is usually right\.",
         r"比目標少 \1 秒。可以補大約 \2 個詞，或就拍短一點。通常短一點比較好。"),
]
BEATS_TEXT = [
    _sub(r"(?m)^BEAT SHEET  ·  (\d+) words  ·  ~(\S+)s at (\S+) wpm(?:  ·  target (\S+)s)?$",
         lambda m: f"節拍表  ·  {m.group(1)} 詞  ·  約 {m.group(2)} 秒（每分鐘 {m.group(3)} 詞）"
         + (f"  ·  目標 {m.group(4)} 秒" if m.group(4) else "")),
    _sub(r"(?m)^(  \d+:\d\d\.\d  [ \d]\d\.\ds  )(HOOK/CTA|HOOK|CTA|MID) *",
         lambda m: m.group(1) + fit(BEAT_LABELS[m.group(2)], 8, 0)),
    _sub(r"(?m)^empty script$", "講稿是空的"),
] + BEATS_DETAIL

# --------------------------------------------------------------------------
# swipe.py
BASELINE_ZH = {"account median": "帳號觀看中位數", "follower count": "粉絲數"}
SWIPE_TEXT = [
    _sub(r"(?m)^SWIPE FILE  ·  (\d+) reels  ·  (\d+) accounts  ·  baseline: (account median|follower count)$",
         lambda m: f"爆款清單  ·  {m.group(1)} 支 Reels  ·  {m.group(2)} 個帳號  ·  基準：{BASELINE_ZH[m.group(3)]}"),
    _sub(r"(?m)^(  [ \d.x?]{7})  hook ", r"\1  開頭 "),
    _sub(r"(?m)^WHAT IS WORKING IN THIS BATCH$", "這一批裡有效的做法"),
    _sub(r"(?m)^  top third by outlier:  ", "  倍數前三分之一：    "),
    _sub(r"(?m)^  median hook score:     top (\S+)  vs bottom (\S+)$",
         r"  開頭分數中位數：    前段 \1，後段 \2"),
    _sub(r"(?m)^  median hook length:    top (\S+) words  vs bottom (\S+) words$",
         r"  開頭長度中位數：    前段 \1 詞，後段 \2 詞"),
    _sub(r"(?m)^  unclassified:          (\d+) of (\d+)\. Read those by hand, they are where a formula "
         r"you do not have yet is hiding\.$",
         r"  未分類：            \2 支裡有 \1 支。請自己看過，還沒收錄的開頭公式就藏在這裡。"),
    _sub(r"  A hand-collected batch is evidence, not proof\. Twelve reels shows you nothing;\n"
         r"  forty across six accounts shows you something\. Collect more before you believe it\.",
         "  自己收集的一批資料只是線索，不是證明。12 支 Reels 看不出什麼；\n"
         "  6 個帳號、40 支才看得出端倪。多收集一些再相信結果。"),
    _sub(r"(?m)^no usable rows\. Need a tab-separated file with at least views and hook\.$",
         "沒有可用的資料列。需要用 Tab 分隔的檔案，至少要有 views 和 hook 兩欄。"),
    _sub(r"(?m)^note: hooks\.json not found, formulas not named\. Pass --hooks\.$",
         "提醒：找不到 hooks.json，沒辦法標出開頭公式。請用 --hooks 指定。"),
    _sub(r"(?m)^note: hookscore\.py not importable, hook scores skipped\.$",
         "提醒：載入不了 hookscore.py，略過開頭評分。"),
    _sub(r"(?m)^wrote (.+)$", r"已寫入 \1"),
]
SWIPE_MD = [
    _sub(r"(?m)^# Swipe file$", "# 爆款清單"),
    _sub(r"(?m)^(\d+) reels across (\d+) accounts\. Ranked by multiple over (account median|follower count)\.$",
         lambda m: f"{m.group(2)} 個帳號共 {m.group(1)} 支 Reels，依觀看數除以{BASELINE_ZH[m.group(3)]}的倍數排序。"),
    _sub(r"(?m)^- views: (\S+)  baseline: (\S+)$", r"- 觀看數：\1  基準：\2"),
    _sub(r"(?m)^- hook score: (\S+)  words: (\S+)$", r"- 開頭分數：\1  詞數：\2"),
    _sub(r'(?m)^- hook: "(.*)"$', r"- 開頭：「\1」"),
]

# --------------------------------------------------------------------------
# script name -> (rules for terminal text, rules for JSON fields, translate stdout?)
CATALOG = {
    "detect": (DETECT_TEXT, DETECT_DETAIL, True),
    "humanize": (HUMANIZE_TEXT, HUMANIZE_DETAIL, False),
    "caption": (CAPTION_TEXT, CAPTION_DETAIL, True),
    "hookscore": (HOOK_TEXT, HOOK_DETAIL, True),
    "beats": (BEATS_TEXT, BEATS_DETAIL, True),
    "swipe": (SWIPE_TEXT, [], True),
}
JSON_KEYS = {"detail", "fix", "notes", "flags"}


def apply(rules, text):
    for rx, repl in rules:
        text = rx.sub(repl, text)
    return text


def localize_json(obj, rules, script):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in JSON_KEYS:
                v = _strings(v, rules)
            elif k == "name" and script == "humanize" and isinstance(v, str):
                v = apply(rules, _hum_name(v))
            else:
                v = localize_json(v, rules, script)
            out[k] = v
        return out
    if isinstance(obj, list):
        return [localize_json(v, rules, script) for v in obj]
    return obj


def _strings(v, rules):
    if isinstance(v, str):
        return apply(rules, v)
    if isinstance(v, list):
        return [_strings(x, rules) for x in v]
    return v


def _read(f, enc):
    f.seek(0)
    return f.read().decode(enc, errors="replace")


def run(script, main):
    """Run a tool's main(). English unless --lang zh-TW / IG_SKILL_LANG=zh-TW."""
    if not requested():
        return main()
    text_rules, json_rules, do_stdout = CATALOG[script]
    as_json = "--json" in sys.argv[1:]
    enc_o = sys.stdout.encoding or "utf-8"
    enc_e = sys.stderr.encoding or "utf-8"
    sys.stdout.flush()
    sys.stderr.flush()
    saved = os.dup(1), os.dup(2)
    fo, fe = tempfile.TemporaryFile(), tempfile.TemporaryFile()
    os.dup2(fo.fileno(), 1)
    os.dup2(fe.fileno(), 2)
    code, error = None, None
    try:
        main()
    except SystemExit as e:
        code = e.code
    except BaseException as e:  # restore the terminal first, then re-raise
        error = e
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        os.close(saved[0])
        os.close(saved[1])
    out, err = _read(fo, enc_o), _read(fe, enc_e)
    if do_stdout:
        if as_json and out.strip():
            try:
                out = json.dumps(localize_json(json.loads(out), json_rules, script),
                                 indent=2, ensure_ascii=False) + "\n"
            except ValueError:
                out = apply(text_rules, out)
        else:
            out = apply(text_rules, out)
    elif as_json and out.strip():
        # humanize --json: {text, report}; translate the report, never the text.
        try:
            out = json.dumps(localize_json(json.loads(out), json_rules, script),
                             indent=2, ensure_ascii=False) + "\n"
        except ValueError:
            pass
    sys.stdout.write(out)
    sys.stdout.flush()
    sys.stderr.write(apply(text_rules, err))
    sys.stderr.flush()
    if script == "swipe":
        _localize_md_out()
    if error is not None:
        raise error
    if code is not None:
        sys.exit(code)


def _localize_md_out():
    argv = sys.argv[1:]
    path = None
    for i, a in enumerate(argv):
        if a == "--out" and i + 1 < len(argv):
            path = argv[i + 1]
        elif a.startswith("--out="):
            path = a.split("=", 1)[1]
    if not path:
        return
    path = os.path.expanduser(path)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            md = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(apply(SWIPE_MD, md))
