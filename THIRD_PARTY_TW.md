<center> <a href="THIRD_PARTY.md">ENG</a> / <a href="THIRD_PARTY_TW.md">zhTW</a> </center>

# 第三方套件與來源

## 執行期相依

| 套件 | 測試版本 | 授權 | 用途 | 來源 |
|---|---|---|---|---|
| NumPy | 2.4.3 | BSD-3-Clause | 陣列運算、float32 檔案讀寫 | NumPy 專案（美國，NumFOCUS） |
| SciPy | 1.17.1 | BSD-3-Clause | WAV 讀寫、重取樣 | SciPy 專案（美國，NumFOCUS） |
| Python 標準函式庫 | ≥ 3.10 | PSF-2.0 | HTTP 伺服器、CLI、程序管理 | Python Software Foundation |

## 前端

- 沒有任何第三方 JavaScript／CSS 函式庫、沒有 CDN、沒有網頁字型、沒有外部請求。字型使用作業系統內建字型。
- `web/icon.svg` 為本專案自繪。
- 前端與後端程式碼皆為本專案自行撰寫，未引用外部範本或程式片段。

## rt-audio（C++，本 repo `rt-audio/`）

| 元件 | 授權 | 來源 | 說明 |
|---|---|---|---|
| PortAudio 19.7.0 | MIT 類（PortAudio License） | portaudio.com | 建置時下載並驗 SHA-256，不進 git |
| SpeexDSP（resampler） | BSD-3-Clause | Xiph.Org | 隨 AHS release 的 `upstream/third_party/` 原樣保留 |
| AHS、KCS 演算法原始碼 | 依各 release 的 `PROVENANCE.md` | 專案內 AHS／KCS repo | `upstream/` 原樣複製 |
| SPSC ring buffer | 專案內 | 源自 quant-architect，註記於 `detail/spsc_ring.hpp` | |

## 合約檢查

- 沒有使用中國大陸廠牌的套件、服務、元件或 CDN。
- 程式中沒有寫死的密碼、金鑰或權杖（Quencher 不需要任何憑證）。
