[English](README.md)｜[繁體中文](README.zh-TW.md)

# instagram-agent-skill 台灣繁體中文修改版（zh-tw-support）

> 這是 Raven AI（raven-ai-tw）製作的**台灣繁體中文修改版**，不是官方版本。
> 原專案：[Jakeschincariol/instagram-agent-skill](https://github.com/Jakeschincariol/instagram-agent-skill)，作者 Jake Schincariol，MIT 授權（見 [LICENSE](LICENSE)，原作者著作權聲明保留不變）。
> 英文說明請看原作者的 [README.md](README.md)。

十三個 Claude 技能，用來經營 Instagram 帳號。免費、MIT 授權、不用註冊、不用 API 金鑰。

**沒有你說可以，什麼都不會發出去。** 這些技能只負責寫，發文由你自己來。

這個改版做兩件事：

1. 修好原版工具遇到中文會算錯的地方。
2. 為每個技能加上台灣繁中說明（`SKILL.zh-TW.md`）、繁中開頭模板和口吻範本。

**英文行為完全不變**：同一份英文輸入，原版和改版的輸出逐字相同（用 6 支工具的英文對照測試確認）。唯一新增的是第 27 種開頭公式，它只會讓「Comment KEYWORD and I will send you…」這類英文句子被分到新類別；原有 26 種的英文分類結果不變。

## 安裝

在 Claude Code 裡：

```bash
git clone -b zh-tw-support https://github.com/raven-ai-tw/instagram-agent-skill.git
cp -r instagram-agent-skill/skills/ig-* ~/.claude/skills/
```

只想在單一專案使用，就把同樣的資料夾複製到該專案的 `.claude/skills/`。

接著花十分鐘填口吻檔：把 `templates/voice.zh-TW.md` 複製到 `~/.claude/instagram/voice.md` 並填寫；或丟三支自己的 Reels，請它幫你寫。每個技能都會讀這份檔。

使用繁中帳號時，請讓技能讀各資料夾的 `SKILL.zh-TW.md`。英文的 `SKILL.md` 保留原樣。

## 十三個技能

| 指令 | 用途 |
|---|---|
| `/ig-reel` | 把一個想法寫成 Reel：從 27 種公式挑三個開頭、打分數，再寫講稿、畫面字和計時分鏡。 |
| `/ig-viral` | 找爆款：用「相對該帳號平常表現的倍數」排序，標出開頭公式，做成參考檔。建議一個月跑一次。 |
| `/ig-caption` | 寫文案並檢查：模擬動態牆在「更多」之前看得到的文字。 |
| `/ig-carousel` | 輪播圖：封面、逐頁文字，以及 1080×1350 的檔案。 |
| `/ig-story` | 當天的限動順序、每種貼紙的用途，以及讓對方先開口的私訊流程。 |
| `/ig-profile` | 帳號健檢：12 項、一百分，依失分由大到小改寫。 |
| `/ig-plan` | 一週計畫：發什麼、用什麼形式、什麼時候發，以及每日互動名單。 |
| `/ig-human` | 去 AI 味：清掉套話、機器標點和看不見的字元，再用五項檢查打分數。 |
| `/ig-comment` | 在別人的貼文下留言：九種類型，依貼文內容選。 |
| `/ig-reply` | 回覆自己貼文下的留言：先分類，再依序寫。 |
| `/ig-dm` | 私訊：關鍵字交付、第一則訊息、合作提案，以及最多兩次跟進。 |
| `/ig-repurpose` | 把一支長片、podcast 或電子報拆成一週各自能單獨看懂的 Reels 和輪播。 |
| `/ig-audit` | 檢討已經發過的內容：用倍數和「分享 ÷ 觸及」排序，不只看觀看。附台灣 IG 洞察報告中文欄位對照。 |

## 六支會真正跑的工具

沒有外部套件、不連網、不上傳任何東西，都在你自己的電腦上處理你的文字。工具的報告預設是英文（和原作者版本逐字相同）；加 `--lang zh-TW`，或先設定環境變數 `IG_SKILL_LANG=zh-TW`，報告就會用繁體中文印出。

```bash
python3 skills/ig-reel/hookscore.py --hook "你不用會寫程式，也能做出自己的 Garmin 錶面。"
python3 skills/ig-reel/beats.py script.txt --target 30 --cpm 270
python3 skills/ig-caption/caption.py caption.txt --keywords "Garmin 錶面,潛水錶"
python3 skills/ig-human/humanize.py draft.txt --report
python3 skills/ig-human/detect.py draft.txt
python3 skills/ig-viral/swipe.py captured.tsv --out ~/.claude/instagram/swipe.md

# 繁中報告：每支都可加 --lang zh-TW，或一次設定環境變數
python3 skills/ig-human/detect.py draft.txt --lang zh-TW
export IG_SKILL_LANG=zh-TW
```

繁中報告只翻譯說明文字；你自己的文案、開頭句和清理後的稿子一字不動。`--json` 模式下，欄位名稱和判定代碼（`PASS`、`WARN`、`STRONG` 等）保持英文，方便程式讀取，只有 `detail`、`fix`、`notes`、`flags` 這些說明文字改成中文。測試：`python3 -m unittest discover -s tests/zh-tw -v`。

開頭評分不是觀看預測。它能抓問候語、空話、沒有具體事物和太長的開頭，但無法告訴你兩個不錯的開頭哪一個會紅。請以洞察報告和留存圖為準。

## 原版遇到中文的問題，以及改版做法

| 工具 | 原版問題 | 改版做法 |
|---|---|---|
| `ig-reel/hookscore.py` | 只數英文字，中文開頭被當成 0 到 2 個字；「發了60天」「花了18000元」的數字認不到 | 中文換算成口說長度（每秒約 4.5 字）；加中文的張力詞、開場廢話、你／我判斷；認得緊貼中文的阿拉伯數字、中文數字（三十支、百分之三十、3萬粉）和台幣價格 |
| `ig-reel/beats.py` | 30 秒的中文講稿算成 5.5 秒；中文數字被當成「沒有具體內容」 | 中文以每分鐘 270 字計時（`--cpm` 可調）；用 。！？ 斷句；用兩字詞比對首尾呼應；認得中文數字；長度提示改用中文字數 |
| `ig-caption/caption.py` | `#潛水` 不算標籤、「留言「錶面」」看不懂、預覽框歪掉 | 標籤支援中文，也認得緊貼正文的 `#潛水`；加中文行動呼籲與台灣常見空泛標籤（#必看、#推薦等）；連結認得 `.tw`；預覽框照字寬畫 |
| `ig-human/humanize.py` | 中文套話 0 個抓得到；「——」變成英文逗號；“ ” 變成 "；「……」變成 "......"；句首小寫帳號被改成大寫 | 加台灣常見中文套話和句型；約 4 個中文字以上就用全形標點、保留「……」；句首小寫帳號和 `iPhone` 不再被改大寫；「打造」不再一律改成「做」 |
| `ig-human/detect.py` | 中文多半「太短無法判斷」；數字算不到 | 中文換算字數、。！？ 斷句、語助詞與你／我算口語感；認得緊貼中文的數字 |
| `ig-viral/swipe.py` | 中文開頭全部認不出；句長只算英文 | 用 `hooks.json` 的 `match_zh` 辨認繁中開頭；句長改口說長度 |

## 開頭公式

`skills/ig-reel/hooks.json` 現在有 27 種公式：

- 每一種都有原本的英文欄位，以及繁中寫作欄位：`template_zh`、`example_zh`、`on_screen_zh`、`best_for_zh`、`trap_zh`。
- 26 種有中文辨認規則 `match_zh`。第 22 式「把名言反過來說」刻意不提供，因為中文太容易認錯；寫作模板仍可用。
- **第 27 式 Keyword Drop（留言就傳懶人包）** 是台灣 IG 很常見的句型：留下一個關鍵字，就把資料傳給對方。中文和英文都有辨認規則，英文規則刻意寫得很窄，不會搶走原有 26 種的英文分類。

## 找爆款的 YouTube 中文字幕備案

Instagram 看不到足夠資料時，可以改看 YouTube 短片的公開觀看次數和字幕。抓台灣或華語影片時，字幕語言請用：

```bash
python3 -m yt_dlp --skip-download --write-auto-subs --sub-langs "zh-TW,zh-Hant,zh.*,en.*" \
  --sub-format json3 -o hook "https://www.youtube.com/watch?v=VIDEO_ID"
```

只取前 3 秒的字幕，那就是唸出來的開頭。詳見 `skills/ig-viral/SKILL.zh-TW.md`。

## 還沒驗證或刻意沒做的事

- **文案 125 個字元的截斷點：未在手機實測。** 這是原作者對英文的近似值。公開資料多半說動態牆是看「帳號名稱＋約兩行」收合，而且換行會讓預覽提早結束，所以中文在手機上很可能更早出現「更多」（整理見 `skills/ig-caption/SKILL.zh-TW.md`）。在實測之前，繁中說明建議第一行寫約 40 到 50 個中文字、第一句之後不要馬上換行；程式預設仍是 125。
- `detect.py` 的中文門檻已用作者本人的電子報（人寫）和已發布的機器人文案重新校準（[校準紀錄](tests/zh-tw/CALIBRATION.md)）。它能抓明顯的 AI 套話和符號，但**分不出經過潤飾的機器文案和人寫文字**，分數不要當成「是不是人寫」的證明。
- 台灣 IG 介面用字（洞察報告欄位、貼紙、帳號類別）可能隨 App 改版變動，以實際畫面為準。

## 自己調整詞表

中文詞庫可以自行增刪：

- `skills/ig-human/slop.json` 的 `zh_phrases`、`zh_structures`
- `skills/ig-reel/hooks.json` 的 `match_zh` 和繁中模板欄位
- 口吻範本 `templates/voice.zh-TW.md`
