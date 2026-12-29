# 2026-12-08｜攝影透視、ICC 色彩管理與局部鎖定像素驗收

本文件補充 `SKILL.md`，僅作用於新生成／允許重新合成的場景，以及獲授權的圖層編修；不擅自修改原圖色調、構圖、bird.svg 或行程販售資料。若與 `layout-qc.md` 的 2026-11-20「廣角導致透視、長焦造成壓縮」簡寫衝突，以本文件的攝影原理解釋優先。

## A. 鏡位優先於焦段（先判空間關係，再選視角）

1. 先比對相機拍攝**位置、方向、高度、距離**和前、中、遠景相對深度，再比對消失點、建築垂直線收斂、地標尺度及遮擋關係。
2. 固定機位和物體位置時，改用不同焦段主要改變視角／取景，裁切到相同取景區後透視關係不會因此改變。實際常見「廣角誇張」「長焦壓縮」是改變拍攝距離以維持相似主體占比造成的結果，不能只依鏡頭毫米數推斷兩張素材是否能合景。
3. 新的主輔景合成：檢視至少三組前後物體尺度衰減和遮擋，優先用真實相容機位素材，避免廣角低機位前景與高機位、遠距離主景接在同一視平線。若無法匹配，應改成明確的「編輯式景點敘事」而非偽造單一實景。
4. 100% 檢視主地標比例、消失點、光向、邊界及近遠焦點；縮圖判斷整張的近中遠空間深度；只用微量景深模糊，不得靠大面積霧化掩蓋視角衝突。

來源：
- Cambridge in Colour, **Using Wide Angle Lenses**, 查核日 2026-12-08，https://www.cambridgeincolour.com/tutorials/wide-angle-lenses.htm （攝影教學，支持機位／距離與透視的區別）
- Cambridge in Colour, **Using Telephoto Lenses**, 查核日 2026-12-08，https://www.cambridgeincolour.com/tutorials/telephoto-lenses.htm （攝影教學，支持距離影響透視；非每張照片的實拍焦距認證）
- Nikon, **Understanding Focal Length**, 查核日 2026-12-08，https://www.nikonusa.com/learn-and-explore/c/products-and-innovation/understanding-focal-length （原廠攝影教育資料，支持焦段改變視角和影像大小）

## B. ICC 色彩描述檔處理（先辨識、再合成）

1. 首先執行 `python scripts/dm_color_qc.py inspect input.png`，記下像素模式、大小、是否嵌入 ICC、描述文字與 SHA-256。缺 ICC 只能標記為**未識別色域**，不得自動視為標準 sRGB、亦不可宣稱色彩已驗收。
2. 社群輸出建議 sRGB；若原圖具可信有效 RGB ICC 且不是 sRGB，先用 `python scripts/dm_color_qc.py to-srgb input.png prepared.png` 做實際 ICC 轉換，非直接把 profile 名稱改成 sRGB。`--assume-srgb` 僅適用於使用者或可靠來源已確認未標記影像實際是 sRGB 的情況，此模式只是掛標、不改 RGB 數值，**不可當作色彩轉換**。
3. 原始 `bird.svg` 以 sRGB 渲染的顏色，不應直接數值合成到帶有其他色域標籤的圖像；新版 `apply_bird_footer.py` 對非 sRGB RGB 描述檔拒絕疊圖並提示先轉換。對標記為 sRGB 的圖像疊圖後，保持 ICC 原始位元組；無 ICC 則不暗中加標，明確警告色域未知。
4. 「保留原色調」和「全圖轉色域」是不同操作：全圖色域轉換需要獲授權，且像素值可能變動，不能繼續要求每一 RGB 數字保持不變。已鎖定全圖色調時，維持原圖不變並報告缺少必要來源資訊。

來源：
- Adobe Photoshop, **Change a document's color profile**, 查核日 2026-12-08，https://helpx.adobe.com/photoshop/desktop/adjust-color/color-profiles/change-a-documents-color-profile.html （明確區分 Assign 與 Convert）
- Pillow 12.3.0, **ImageCms**, 查核日 2026-12-08，https://pillow.readthedocs.io/en/stable/reference/ImageCms.html （`profileToProfile` 真正執行 ICC 轉換）
- Pillow 12.3.0, **Image file formats / PNG Saving**, 查核日 2026-12-08，https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html （`icc_profile` 明確保存嵌入資訊）

## C. 圖層改字或疊 bird.svg 後的像素鎖定測試

先要求同一解析度、RGB/RGBA 可比較、相同嵌入 ICC 的無損 PNG；若不同，先報告衝突，不假設能做準確逐像素 QC。JPEG 有壓縮誤差，重採樣／全圖調色後亦不能假設 bit-exact。

例如修改的授權矩形 `x=100,y=180,w=250,h=80`：

```
python scripts/dm_color_qc.py compare before.png after.png --allow 100,180,250,80
```

輸出 `protected_changed_pixels=0` 才表示未授權區域位元組像素保持；若為正則顯示差異數量、最大通道差值及差異 bounding box。對鳥帶疊圖可把精準換算的底部高度換算成整數像素（例如 1080px 畫布底帶高度約 55px），只允許底部矩形變化。這不是地標真實性或視覺質感的自動認證，仍需 100% 與縮圖目視驗收。

可比對 sRGB ICC 標籤是否與來源一致，不能以相同 RGB 數字推論不同 profile 下的**感知色彩**相同；若 ICC 不同，程序以 `icc_profile_mismatch` 停止逐像素合格宣稱。

來源：Adobe Photoshop, **Blending mode descriptions—Difference**, 查核日 2026-12-08，https://helpx.adobe.com/in/photoshop/desktop/repair-retouch/adjust-light-tone/blending-mode-descriptions.html （差異模式反映各通道數字變化；本工具改用精確數值比對，並不依賴肉眼閱讀差異圖）。

## D. 原始向量驗證界線

- 原始 bird.svg 的 `viewBox=0 0 1122 56.823`、第一條底帶 opacity=0.8、其餘 19 隻白鳥和 20 條 path 是必要結構檢查，但**不能由路徑數量證明原檔真偽**。
- 若已取得使用者核准的原始 SVG SHA-256，於疊圖命令加入 `--expected-svg-sha256 <已核准64位十六進位值>`，比對原檔**改色之前**的原始 bytes。未有權威 hash 時，工具只回報 SHA 供之後歸檔，`provenance=NOT_verified`。
- 本次實驗採用即時生成的幾何測試 SVG，**不是** 19 隻鳥官方素材；通過只表示程式流程與允許區域像素行為可重現，不能宣稱 bird.svg 原檔已驗證。

## E. 2026-12-08 本機測試紀錄

- 環境：Pillow 12.3.0、CairoSVG 2.8.2、Python unittest。
- 合成測試底圖為 300×375px RGB 圖與測試 ICC；人工編輯一處授權底部像素、再編輯一處未授權像素、模擬色彩描述檔遺失，以及合成幾何 SVG 測試圖。
- 測試：sRGB ICC 輸出與保存、未標記圖像拒絕靜默掛色彩檔、授權區內變動 pass／區外變動 fail、ICC 遺失 fail、疊圖後標籤保留與其他像素零變動、錯誤 SVG SHA 被拒絕。6 個單元測試通過；其結果**不等於**實際行程照片或權威 bird.svg 的品質驗收。
- 尚缺：實際真圖/定稿配對測試、非 sRGB 真實 ICC 實圖的色差觀察（工具已可轉換但無用戶實際來源素材）、真實原始 bird.svg 的核准 SHA 比對、不同客戶端顯示一致性實測；不可誤稱完成。
