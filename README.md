# my-skills

這裡收錄 Jacy 的七個獨立 Skill。點選名稱可查看使用方式、工作流程與檢查項目。

| Skill | 適合的工作 | 來源版本 |
| --- | --- | --- |
| [時光破格漫畫導演](skills/morning-comic-director/SKILL.md) | 根據當地時間與天氣設計問候漫畫，檢查跨格動作、鏡位與道具交接。 | 1.7.0 |
| [電影感 4:5 旅遊 DM](skills/cinematic-travel-dm-4x5/SKILL.md) | 將行程資料排成直式宣傳單，核對日期、售價、透視與繁中排版。 | 1.0.14 |
| [行程宣傳圖｜實景融合導演](skills/travel-promo-visual-director/SKILL.md) | 依照景點資料製作旅遊主視覺，調整構圖、光線與留白，輸出無字底圖。 | 1.0.2 |
| [精品旅遊短影音導演](skills/travel-promo-reels/SKILL.md) | 把旅遊行程剪成直式短片，安排鏡頭與旁白，逐團核對日期、報價與字幕。 | — |
| [Bird SVG｜旅遊 DM 底部鎖定規範](skills/bird-svg-footer/SKILL.md) | 將原始向量底帶等比貼齊下緣，保留 19 隻白鳥，按版面配色調整底帶。 | 1.0.2 |
| [DreamShot 分鏡工作流程](skills/dreamshot-storyboard/SKILL.md) | 整理角色設定、參考圖與逐鏡提示詞，維持連續鏡頭的一致性。 | 0.1.0 |
| [LINE 即時與定時傳送](skills/line-chat-send/SKILL.md) | 在 Windows 桌面版 LINE 即時或定時傳送、轉傳訊息與檔案至好友、群組或 Keep 筆記，逐項核對結果。 | — |

## 如何使用

從 [skills](skills/) 選擇需要的資料夾，整個複製到支援 Agent Skills 的工具所使用的技能目錄中。保留 `SKILL.md`、腳本、參考資料與素材的相對位置。

例如，手上有一份行程表，想先看無字底圖，再製作有價格的宣傳單，可以分兩次提出需求。

1. 「用 `travel-promo-visual-director` 製作 4:5 無字底圖。保留山稜線，在上方留出放標題的天空。」
2. 「用 `cinematic-travel-dm-4x5` 將確認過的日期與售價排入底圖，再用 `bird-svg-footer` 加入深藍色飛鳥底帶。」

## 配套工具

- **旅遊 DM 與飛鳥底帶**　[原始 bird.svg](skills/bird-svg-footer/assets/bird.svg) 隨飛鳥技能提供。合成腳本使用 Python、Pillow、CairoSVG 與 Cairo。需要量測繁中文字寬時，請提供支援對應字形的字型。
- **旅遊短影音**　[團費與字幕核對](skills/travel-promo-reels/scripts/offer_check.py) 需要 Python 3.10 以上版本，[成片檢查](skills/travel-promo-reels/scripts/media_check.py) 另需 FFmpeg 和 ffprobe。公開版提供[旁白指引](skills/travel-promo-reels/references/voice.md)，不含私人錄音。
- **漫畫**　分鏡檢查腳本使用 Node.js。像素比對腳本另需 ImageMagick 的 `magick` 指令。
- **DreamShot**　分鏡技能可單獨整理提示詞。實際執行模型另需部署程式與權重，詳見[部署說明](skills/dreamshot-storyboard/references/official-installation.md)。
- **LINE 即時與定時傳送**　需要已登入的 Windows 桌面版 LINE、桌面操作工具與 Python 3.11 以上版本。定時傳送期間，Codex 工作階段須持續執行，桌面須保持可操作。詳見[環境設定與離線測試](skills/line-chat-send/references/receipts.md)。
