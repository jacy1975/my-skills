# my-skills

這裡收錄 Jacy 的十四個獨立 Skill。點選名稱可查看使用方式、工作流程與檢查項目。

| Skill | 適合的工作 | 來源版本 |
| --- | --- | --- |
| [時光破格漫畫導演](skills/morning-comic-director/SKILL.md) | 根據當地時間與天氣設計問候漫畫，檢查跨格動作、鏡位與道具交接。 | 1.7.0 |
| [電影感 4:5 旅遊 DM](skills/cinematic-travel-dm-4x5/SKILL.md) | 將行程資料排成直式宣傳單，核對日期、售價、透視與繁中排版。 | 1.0.14 |
| [行程宣傳圖｜實景融合導演](skills/travel-promo-visual-director/SKILL.md) | 依照景點資料製作旅遊主視覺，調整構圖、光線與留白，輸出無字底圖。 | 1.0.2 |
| [旅遊社群爆款文案](skills/travel-social-post/SKILL.md) | 依行程原文整理 Facebook、Instagram、Threads 與 LINE 貼文，核對團費、出發日和連結。 | — |
| [旅遊圖組・淺底連續融合](skills/travel-story-gallery-light-fusion/SKILL.md) | 用路線圖開篇，先檢視三張連續圖，確認地圖、字體與景物銜接後再完成整組。 | 1.5.0 |
| [精品旅遊短影音導演](skills/travel-promo-reels/SKILL.md) | 把旅遊行程剪成直式短片，安排鏡頭與旁白，逐團核對日期、報價與字幕。 | — |
| [Bird SVG｜旅遊 DM 底部鎖定規範](skills/bird-svg-footer/SKILL.md) | 將原始向量底帶等比貼齊下緣，保留 19 隻白鳥，按版面配色調整底帶。 | 1.0.2 |
| [DreamShot 分鏡工作流程](skills/dreamshot-storyboard/SKILL.md) | 整理角色設定、參考圖與逐鏡提示詞，維持連續鏡頭的一致性。 | 0.1.0 |
| [Jacy 短劇電影導演](skills/jacy-short-drama-director/SKILL.md) | 把故事改編為短劇，安排高潮開場、對白與分鏡，檢查估時、站位、視線和動作連戲。 | — |
| [Jacy 寫實詼諧漫畫導演](skills/jacy-comic-director/SKILL.md) | 設計多格漫畫的情緒節奏、氣泡與破格構圖，檢查角色、道具和局部編修範圍。 | — |
| [Jacy AI 音樂創作總監](skills/jacy-ai-music-director/SKILL.md) | 從故事發展原創歌詞、曲風與演唱指引，整理 Suno 提示詞及音樂影像企劃。 | — |
| [Jacy 角色設定圖與五視角校正](skills/jacy-character-sheet-five-view/SKILL.md) | 依既定角色設定校正五個轉面，核對造型、透明邊緣和局部修改範圍。 | — |
| [LINE 貼圖製作與上架](skills/line-sticker-creator/SKILL.md) | 規劃靜態貼圖，確認大綱和合圖後切割透明 PNG、檢查 ZIP，依授權處理上傳及送審。 | — |
| [LINE 即時與定時傳送](skills/line-chat-send/SKILL.md) | 在 Windows 桌面版 LINE 即時或定時傳送、轉傳訊息與檔案至好友、群組或 Keep 筆記，逐項核對結果。 | — |

## 如何使用

從 [skills](skills/) 選擇需要的資料夾，整個複製到支援 Agent Skills 的工具所使用的技能目錄中。保留 `SKILL.md`、腳本、參考資料與素材的相對位置。

例如，手上有一份行程表，想先看無字底圖，再製作有價格的宣傳單，可以分兩次提出需求。

1. 「用 `travel-promo-visual-director` 製作 4:5 無字底圖。保留山稜線，在上方留出放標題的天空。」
2. 「用 `cinematic-travel-dm-4x5` 將確認過的日期與售價排入底圖，再用 `bird-svg-footer` 加入深藍色飛鳥底帶。」

## 配套工具

- **旅遊 DM 與飛鳥底帶**　[原始 bird.svg](skills/bird-svg-footer/assets/bird.svg) 隨飛鳥技能提供。合成腳本使用 Python、Pillow、CairoSVG 與 Cairo。需要量測繁中文字寬時，請提供支援對應字形的字型。
- **旅遊短影音**　[團費與字幕核對](skills/travel-promo-reels/scripts/offer_check.py) 需要 Python 3.10 以上版本，[成片檢查](skills/travel-promo-reels/scripts/media_check.py) 另需 FFmpeg 和 ffprobe。公開版提供[旁白指引](skills/travel-promo-reels/references/voice.md)，不含私人錄音。
- **時光破格漫畫**　分鏡檢查腳本使用 Node.js。像素比對腳本另需 ImageMagick 的 `magick` 指令。
- **DreamShot**　分鏡技能可單獨整理提示詞。實際執行模型另需部署程式與權重，詳見[部署說明](skills/dreamshot-storyboard/references/official-installation.md)。
- **LINE 即時與定時傳送**　需要已登入的 Windows 桌面版 LINE、桌面操作工具與 Python 3.11 以上版本。定時傳送期間，Codex 工作階段須持續執行，桌面須保持可操作。詳見[環境設定與離線測試](skills/line-chat-send/references/receipts.md)。
- **旅遊圖組**　[字型與地圖版式](skills/travel-story-gallery-light-fusion/references/xianglianfenghua-style.md) 附三套可離線載入的字型和各自的 OFL 授權。Noto Serif TC 使用無損 WOFF 封裝。案例以文字說明，實作時請自備已授權的影像與圖資。
- **短劇電影**　[劇本估時工具](skills/jacy-short-drama-director/scripts/duration_estimate.py) 需要 Python 3.9 以上版本。編劇與審稿模組整合自 [drama-skills v0.14.3](https://github.com/zenstory-ai/drama-skills/tree/745075395ed19b2e9ba354851b62876a2eda9e0d)，保留 [MIT 授權](skills/jacy-short-drama-director/LICENSE)。
- **寫實詼諧漫畫與五視角校正**　[漫畫尺寸與像素比對工具](skills/jacy-comic-director/scripts/check_comic.py) 使用 Python 和 Pillow。五視角校正提供文字模板，請另附已授權的角色參考圖。
- **LINE 貼圖**　[切圖與打包工具](skills/line-sticker-creator/scripts/package_sheet.py) 使用 Python 和 Pillow。選用連通區分割時另需 NumPy 與 OpenCV。打包可離線完成，登入、上傳和送審須另依帳號持有人的授權操作。
