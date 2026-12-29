# 固定融合規範｜自然環境重構式無縫融合（2026-12-03）

適用所有新製作的多景點旅遊宣傳圖、DM 底圖、合成及獲授權的交界修復。真實景點、指定素材及鎖定區域優先；不得因追求無縫而虛構地理關係。跨地域素材以編輯式視覺敘事、相對獨立景層或淺色留白銜接，不偽造道路、水系、建築共構或單一實景。若使用者要求實景照片而非生成合成，不得以生成替代。

## 執行順序
1. 選材：核對景點及原始素材，先檢視焦段、相機高度、透視收斂、光向、色溫、曝光、尺度與清晰度，差異無法合理修正時改用相容素材或獨立景層。
2. 規劃過渡：逐一指定交界的位置、前後關係與合理媒介。山景採山脊與遠近層次；建築與自然採樹冠、枝葉或前景遮擋；湖岸採可信岸線與紋理；建築與建築採獨立景層、自然遮擋或相容地面；淺底留白採天空、低對比環境紋理或編輯式負空間，不造假地理連續。
3. 重構：優先使用原始像素、非破壞式遮罩、色調調整、自然遮擋與經來源支持的非地標環境紋理延伸。維持有機、不規則的過渡輪廓，保留建築、山脊、水面等實際結構；不得新增未經核實的特定景物或地標。精細羽化可用於抗鋸齒與符合景深的邊緣微調，但不能替代環境銜接。真實雲霧僅限與場景相符且不吞沒細節，不得用人工霧牆遮縫。
4. 統一光色：一致的主光方向、陰影、色溫、曝光、飽和度與對比；維持合理的前中遠景視差、尺度、遮擋和自然大氣透視，主景清楚，遠近虛實符合攝影距離。
5. 局部修復：僅處理經授權的交界，最小遮罩範圍保留原始構圖、尺寸、文字、Logo、地標、其他區域及適用的原版 bird.svg。優先恢復非修改區原始像素；工具不能保障時明說，不宣稱完全鎖定。
6. 雙尺度 QC：縮圖確認主次、景深與整體流暢；100% 檢查所有過渡的接縫、亮暗圈、殘色、鋸齒、疊影、斷裂紋理、光色突變、錯誤透視、建築變形及不合理模糊。與可得清晰母版對位比較，確認未修改區與主體清晰度。發現缺陷先局部重修並復驗；不可修復時揭露限制，不宣稱通過。未實際看圖不得宣稱完成驗收。

## 固定正向 Prompt（每次依素材及過渡位置具體化）
所有交界採自然環境重構式無縫融合（seamless photorealistic environmental integration, organic spatial transitions, detail-preserving blending）。以真實環境紋理的合理延伸、自然遮擋和前中遠景層次完成銜接，統一光源、陰影、曝光、色溫、透視、材質及自然大氣透視；保留主體結構、原始清晰度與微細節。禁止以模糊、透明度疊加或人工霧化掩蓋邊界；跨地域以編輯敘事或分層留白銜接，不製造虛假地理相鄰關係。指定局部修復時，僅修改授權交界，其餘鎖定。

## 固定反向 Prompt（工具不支援獨立負向欄位時整合於主提示）
visible seams, hard edges, abrupt transitions, obvious collage, geometric cut lines, color banding, excessive feathering, artificial gradient masking, double exposure, ghosting, transparent overlapping objects, excessive blur, artificial white haze, white halos, dark halos, inconsistent lighting, conflicting shadows, mismatched color temperature, inconsistent perspective, floating objects, distorted landmarks, broken textures, fake geographic continuity, flat composition, loss of detail, oversmoothing.


## 2026-12-04 新增｜固定色彩規範（強制）
所有新製作（含單景、純底圖及完整 DM）與獲授權的色彩編修，均須先讀並執行 `references/color-grading.md`；套用該文件的正反向 Prompt、非破壞式調色流程及交付前雙尺度色彩 QC。明而不曝、豔而不俗、透而不平、銳而不假、融而不濁、修而不變。使用者鎖定事項、真實景點和自然天候優先，不因調色擅自重繪或修改未授權區域。
