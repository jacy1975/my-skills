# 湘戀風華字型與開篇地圖預設

以已確認的《湘戀風華_淺底連續融合完整版》原版為依據。製作淺底連續融合圖組時先套用本樣式，再依當案的正式行程與真實地理關係重建內容。

<a id="typography"></a>

## 字型與層級

| 使用位置 | 原版字型 | 原版字重與特徵 |
| --- | --- | --- |
| 景點圖中文主標 | Noto Serif TC | 主標約860；保留明體筆畫與原版較寬字距 |
| 景點圖中文副標、景點名稱與一般文案 | Noto Serif TC | 一般約780，小型說明約680；按角色維持層級 |
| 景點圖英文大題頭 | Roboto Serif | 約900；`wght 900, wdth 95, opsz 72`，長英文標題可沿用原版窄字寬 `wdth 75` |
| 英文小題頭與地圖英文 | Roboto Serif | 景點英文小題頭約900，地圖英文約800；保留原版字距層級 |
| 地圖中文主標、分區標題與區域名 | Noto Serif TC | 約800 |
| 地圖地名、路線資訊、景點清單、圖例及日序 | Noto Sans TC | 地名與資訊約700，點位編號約800；數字可用等寬數字特性 |

原版景點圖以1536×1024邏輯畫布排字，再等比輸出2400×1600。字級與字距依輸出畫布等比調整，維持明體、粗襯線英文題頭與資訊黑體的分工。中文字型仍為明體與黑體兩套。

公開版的 Noto Serif TC 採用無損 WOFF 封裝，Noto Sans TC 與 Roboto Serif 保留原始 TTF。將字型隨輸出HTML放在 `assets/fonts/`，以 `@font-face` 載入，並等待 `document.fonts.ready` 後再擷取成品；檢查實際顯示字形及繁中缺字。原版的 MapSerif、MapLatin、MapSans 是CSS別名，對應下列字型：

```css
@font-face {
  font-family: MapSerif;
  src: url("assets/fonts/NotoSerifTC-variable.woff") format("woff");
  font-weight: 200 900;
  font-display: block;
}
@font-face {
  font-family: MapLatin;
  src: url("assets/fonts/RobotoSerif-variable.ttf") format("truetype");
  font-weight: 100 900;
  font-display: block;
}
@font-face {
  font-family: MapSans;
  src: url("assets/fonts/NotoSansTC-variable.ttf") format("truetype");
  font-weight: 100 900;
  font-display: block;
}
.typeset { font-family: MapSerif, serif; font-weight: 780; }
.typeset.title { font-weight: 860; }
.typeset.caption.small { font-weight: 680; }
.typeset.latin {
  font-family: MapLatin, serif;
  font-weight: 900;
  font-variation-settings: "wght" 900, "wdth" 95, "opsz" 72;
}
.typeset.latin.narrow {
  font-variation-settings: "wght" 900, "wdth" 75, "opsz" 72;
}
svg text { font-family: MapSans, sans-serif; }
svg .serif { font-family: MapSerif, serif; font-weight: 800; }
svg .caps { font-family: MapLatin, serif; font-weight: 800; }
```

中文字與英文的對比描邊按 [文字描邊預設](text-outlines.md) 分級執行：深字淺邊、淺字深邊，先描邊再填色，文字下方無暈染或陰影。粗細隨字級、字型及最終尺寸調整。

字型及授權　[Noto Serif TC](../assets/fonts/NotoSerifTC-variable.woff) · [授權](../assets/fonts/NotoSerifTC-OFL.txt)；[Roboto Serif](../assets/fonts/RobotoSerif-variable.ttf) · [授權](../assets/fonts/RobotoSerif-OFL.txt)；[Noto Sans TC](../assets/fonts/NotoSansTC-variable.ttf) · [授權](../assets/fonts/NotoSansTC-OFL.txt)。

<a id="map-style"></a>

## 開篇地圖版式

- **整體**：2400×1600、3:2橫式為原版參照。採淺米白紙色 `#FBF7EE`，搭配淡暖褐陸地、淺綠區域及青灰水系；細紙紋與淡線維持清晰度。主色為朱紅 `#9B321C`、深青綠 `#286864` 與深墨色。整張圖無最外層框線。
- **題頭**：左上安排英文小題頭、朱紅中文行程名與深墨色路線圖標題，下方以細線建立資訊層級。右上方保留原版留白，行程識別文字依可讀空間安排。
- **左側總路線**：約占版面一半，以真實投影及查核座標繪出跨城路線、區域邊界、河湖、北向及比例尺；用引線避開地名重疊。去程採朱紅實線，回程採深青綠虛線，均有方向箭頭與對應圖例。單向路線依行程實際安排建立清楚圖例。
- **右側分區放大圖**：原版為兩欄分區圖卡，以字母、分區地名及日序辨識，各卡搭配局部地圖、編號點位與景點清單。細框限分區卡使用。依當案點位密度及內容長度調整卡片數，保留所有正式景點、設施及體驗的點位或範圍。
- **下方資訊**：總路線圖下方安排航段示意與逐日路線順序，圖底安排實心、空心與同區體驗等符號圖例。航段、每日順序、點位與圖例均取自本案核定資料。
- **定位語意**：實心表示可定位的地標或設施，空心表示景區、線段或遠觀目標，同區體驗以範圍或從屬符號表示。分區清單編號須與圖上點位一一對應，圖例隨實際使用的符號更新。
- **交付畫面**：查核資訊存於交付資料；必要圖資署名依授權保留。地圖下緣依 [自然環境融合規範](environmental-fusion.md)，由圖資外的淺紙色接入首圖，保護所有點位、文字與線條。

每個新案都重新查核名稱、座標或範圍、去回順序及交通段落。樣張中的八日行程、湖北湖南位置、八個分區與42個點位是《湘戀風華》的個案內容；新案依自己的行程建立地理與文字。比例尺須依當前投影和地圖尺寸計算，地理資訊未確認時先完成查核再輸出。

## 地圖與封面檢查

在 2400 × 1600 畫布上檢查總路線、分區圖與下方航段的對應。用手機寬度查看地名、圖例與標籤是否易讀，放大至原尺寸確認繁體字形及筆畫邊緣。接上第一張景點圖後，檢查紙色、地景與文字是否自然銜接。
