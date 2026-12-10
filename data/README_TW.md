<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# 測試資料

音檔不放進 git。放在這裡（或用環境變數指定其他位置）：

| 資料夾 | 內容 | 環境變數 |
|---|---|---|
| `data/p2/` | P2 離線輸入 WAV（任意取樣率，自動轉 48 kHz mono），例如 `speech_female.wav` | `QUENCHER_P2_SOURCES` |
| `data/p3/` | KCS demo 案例：每個子資料夾含 `01_input_mix_48k.wav`，可選 `03_clean_reference_48k.wav` | `QUENCHER_P3_SOURCES` |

可以是實體資料夾或符號連結。

沒有真實錄音時，`python3 scripts/make_synthetic_data.py` 會在此產生合成測試訊號（P2 為類語音的音調片段，P3 為帶有類鍵盤敲擊聲的音調底）。它們只用來驗證處理流程，不代表實際音質表現。
