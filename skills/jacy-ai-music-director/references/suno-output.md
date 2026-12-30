# Suno 輸出與迭代

## 標準輸出

```text
Title
[歌曲名稱]

Style
[可直接貼入 Style 欄位的英文提示]

Vocal Direction
[全局聲線與唱法]

Lyrics
[Intro - ...]
...

Exclude Styles
[需要排除的風格與缺陷]

Generation Notes
BPM: ...
Key: ...
Target duration: ...
```

只使用平台較可能理解的簡短英文段落標籤，如 `[Verse 1 - Low, Intimate]`。避免把長篇製作說明全部塞入 Lyrics 欄，因為它可能被誤唱。

## Style 原則

- 先寫最重要的聲音身份，再寫人聲、配器、節奏、動態與製作。
- 不使用在世歌手姓名或「完全像某歌手」；改寫為聲線與製作特徵。
- 樂器列表需有主次，例如「guzheng motifs over synth arpeggios」，不要只有逗號清單。
- 對長曲明示 concise structure、short instrumental sections、no extended outro 與目標時長，但仍需靠段落設計共同控制。

## 生成與修改策略

- 首次生成：同一份核心詞曲只調整一至兩個變因，便於比較。
- 保留旋律改詞：優先使用平台的 Cover、Reuse Prompt、Replace Section 或同類功能；保持段落與音節映射，不保證生成模型逐音完全不變。
- 局部失敗：只重做問題段，不因一句咬字錯誤重寫整首。
- 超時截斷：縮短 Intro、Solo、重複副歌與 Outro；必要時先生成主體，再使用 Extend 補完並選擇自然銜接點。
- 中文誤唱：換成常用字、拆句、加空格或提供音近標記；一次只修一組問題詞。

## 參數

若模型提供 Weirdness、Style Influence、Vocal Gender 或 Exclude Styles，依目標給建議區間並說明取捨，不虛構精確保證。需要旋律穩定時降低不必要的隨機性；需要跨界實驗時再提高。
