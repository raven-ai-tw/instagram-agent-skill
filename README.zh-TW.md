[English](README.md)｜[繁體中文](README.zh-TW.md)

# instagram-agent-skill 台灣繁體中文修改版（zh-tw-support）

> 這是 Raven AI（raven-ai-tw）製作的**台灣繁體中文修改版**，不是官方版本。
> 原專案：[Jakeschincariol/instagram-agent-skill](https://github.com/Jakeschincariol/instagram-agent-skill)，作者 Jake Schincariol，MIT 授權（見 [LICENSE](LICENSE)，原作者著作權聲明保留不變）。
> 英文說明請看原作者的 [README.md](README.md)。

這個改版只修「中文內容」會出錯的地方，英文行為完全不變（同一份英文輸入，原版和改版的輸出逐字相同）。

## 原版遇到中文的問題

| 工具 | 原版問題 | 改版做法 |
|---|---|---|
| ig-reel/hookscore.py | 只數英文字，中文鉤子被當成 0–2 個字，全部 WEAK | 中文字換算成口說長度（每秒約 4.5 字），加中文的張力詞、開場廢話、你／我判斷 |
| ig-reel/beats.py | 30 秒的中文腳本算成 5.5 秒 | 中文以每分鐘 270 字計時（`--cpm` 可調），用 。！？ 斷句，用兩字詞比對首尾呼應 |
| ig-caption/caption.py | `#潛水` 不算主題標籤、看不懂「留言「錶面」」、預覽框歪掉 | 標籤支援中文、加中文行動呼籲、照實際字寬畫框 |
| ig-human/humanize.py | 中文 AI 套話 0 個抓得到；「——」變成英文逗號；“ ” 變成 "；「……」變成 "......"；句首小寫帳號 `notepad.view` 被改成 `Notepad.view` | 加中文套話和中文句型（詞表可自行增刪）；中文標點改成全形，「……」保留；句首的小寫帳號（`@name`、`notepad.view`）和品牌名（`iPhone`）不再被改成大寫 |
| ig-human/detect.py | 中文多半「太短無法判斷」 | 中文字換算字數、。！？ 斷句、語助詞與你／我算口語感 |
| ig-viral/swipe.py | 公式分類只認英文句型，中文開頭全部 unclassified；句長只數英文字，中文被算成 0–2 個字 | 用 hooks.json 的 `match_zh` 辨認繁中開頭公式（與 hookscore 相同的口說長度計算句長）。第 27 式「Keyword Drop／留言就傳懶人包」已可辨認；#22 Contrarian Flip 仍不提供 `match_zh`（太容易認錯），其他認不出的句型仍標 unclassified，留給人工判讀 |

中文詞庫在 `skills/ig-human/slop.json` 的 `zh_phrases`、`zh_structures`，以及 `skills/ig-reel/hooks.json` 的 `match_zh` 與繁中模板（`template_zh` 等），可以自己增刪。口吻範本見 `templates/voice.zh-TW.md`。

## 安裝

跟原版一樣，把 `skills/ig-*` 複製到 `~/.claude/skills/`。
