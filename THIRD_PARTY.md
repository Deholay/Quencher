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

## 外部執行檔（不在本 repo 內）

Quencher 會呼叫 rt-audio 建置出的 C++ 程式（`project2_live`、`project3_live`、`ahs_bridge`、`kcs_bridge`）。這些程式及其相依（PortAudio、SpeexDSP 等）的授權列在 rt-audio 的授權文件中。

## 合約檢查

- 沒有使用中國大陸廠牌的套件、服務、元件或 CDN。
- 程式中沒有寫死的密碼、金鑰或權杖（Quencher 不需要任何憑證）。
