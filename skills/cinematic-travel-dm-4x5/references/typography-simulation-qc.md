# 4:5 精品旅遊 DM｜繁中排版模擬測試與可執行 QC（2026-12-15）

## 適用範圍與證據邊界
- 適用：有獨立可編輯文字層的新製作 4:5 DM、獲授權的局部文字改版、同一來源版本的日期及價格成組排版。
- 不適用：純底圖；缺乏來源文字、可編輯文字位置／字型的已合成點陣圖片。此工具**不執行 OCR**，不得把測試結果當成真實影像中的文字已通過逐字驗收。
- 模擬測試僅驗證規則與程式行為，不驗證景點真實性、真實 DM 認可定稿、原始 bird.svg 的來源真偽或實際印刷成色。測試用金額、日期皆為虛構資料。

## 執行工具
`python scripts/dm_typography_qc.py --spec layout.json --preview qc-preview.png --report qc-report.json`

- 使用 Pillow 進行實際 CJK 字型的 glyph 量測與點陣渲染；需指向執行環境中**合法可用**的字型檔路徑，不將字型嵌入 Skill 或對外散布。
- JSON 重要欄位：`canvas:[1080,1350]`、`safe_margins:[左,上,右]`、`boxes`（每項包含 `id`、`rect:[x,y,w,h]`、`font`、`font_size`、`lines`、來源 `source` 以及受保護 `atomic_groups`）、`price_date_pairs`（對應 `id`、`box_id`、`date`、`price`）。
- 逐項檢查：4:5 比例、每個文字框是否超出安全區與底部約 55 px bird 保留區、使用實際 glyph 度量的橫向／縱向溢位、行首閉合／句讀標點、行尾開啟標點、價期原子群組未拆行、每組日期與售價配對、不同文字框的 glyph 碰撞、`source` 文案逐字還原。
- `atomic_groups` 須以**整段字串存在於同一行**。日期與價格可分兩行，但各自不拆碎，仍須是同一個標識清楚的價期資訊組；若品牌指定必須同一行，另由版面規格明定。
- 工具是**保守子集規則**，不是 W3C CLReq／Unicode UAX #14 的完整實作；引號的語境、懸掛標點、字距及真實最終排版仍需以目標輸出軟體複查。
- `--preview` 為測試預覽，只含非販售測試文字，輸出 PNG 並嵌入 sRGB ICC；**不是**實際販售 DM。輸入來源 ICC 的必要處理仍依 `scripts/dm_color_qc.py`。

## 與影像鎖定的雙軌驗收
1. 對尚未發生實際景點合成的排字示例，先以 `dm_typography_qc.py` 通過字型、版面和來源語意 QC。
2. 若正式工作是局部修改，使用 `scripts/dm_color_qc.py compare BEFORE AFTER --allow x,y,w,h` 逐像素比對不允許修改的區域；先要求兩圖尺寸、ICC 與像素模式一致，不把整圖轉色域後產生的差異誤當成文字編修錯誤。
3. 如有 bird.svg，先取得**已核准原始 SVG**，保留 path d、viewBox、20 path、19 隻白鳥、透明度及原比例。缺原檔時僅能用合成幾何 SVG 驗證疊圖程式的容錯與流程，**不得**以測試 fixture 取代權威原檔或宣稱已完成原始 bird 驗證。
4. 真實出圖仍以縮圖閱讀、100% 全面檢視及原資料逐字核對作最後關卡。

## 可重現測試
`python -m unittest discover -s tests -v`

2026-12-15 在測試環境採 Noto CJK 等已安裝字型，執行 16 個合成回歸案例，全部通過（既有 ICC／SVG 功能測試 6，新增繁中排字／價期與像素聯合測試 10）。負面測試刻意包含不良標點斷行、價格與日期拆行、來源價期錯配、字形溢位、底部撞區及非允許區 1 像素修改；所有負面案例都被測試器拒絕。這只能證明**這套程式在合成 fixture 的檢測行為**，不是任何真實 DM 完整製作結果。

## 來源（查核日 2026-12-15）
- W3C，《中文排版需求》，行首／行尾禁則、中文排版需求：https://www.w3.org/TR/clreq/
- Unicode，UAX #14，Line Breaking Algorithm，數值與貨幣前後的預設斷行規則：https://www.unicode.org/reports/tr14/
- Adobe，Non-destructive editing in Photoshop，保留原始像素資料的編修方式：https://helpx.adobe.com/photoshop/desktop/create-manage-layers/create-layer-compositions/non-destructive-editing-techniques.html

證據等級：A（原始規範與官方工具文件，支持核心排版／非破壞性概念）；B（特定旅遊 DM 價期成組規則，屬應用層專案 QC，不是 W3C 法定義務）；C（合成測試結果，僅驗證此工具的程式行為）。
