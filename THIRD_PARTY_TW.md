<center> <a href="THIRD_PARTY.md">ENG</a> / <a href="THIRD_PARTY_TW.md">zhTW</a> </center>

# 第三方套件與來源

## 執行期相依

| 套件 | 測試版本 | 授權 | 用途 | 來源 |
|---|---|---|---|---|
| NumPy | 2.4.3、2.5.3 | BSD-3-Clause | 陣列運算、float32 檔案讀寫 | NumPy 專案（美國，NumFOCUS） |
| SciPy | 1.17.1、1.18.1 | BSD-3-Clause | WAV 讀寫、重取樣 | SciPy 專案（美國，NumFOCUS） |
| Python 標準函式庫 | ≥ 3.10 | PSF-2.0 | HTTP 伺服器、CLI、程序管理 | Python Software Foundation |

## 前端

- 沒有任何第三方 JavaScript／CSS 函式庫、沒有 CDN、沒有網頁字型、沒有外部請求。字型使用作業系統內建字型。
- `web/icon.svg` 為本專案自繪。
- 前端與後端程式碼皆為本專案自行撰寫，未引用外部範本或程式片段。

## rt-audio（C++，本 repo `rt-audio/`）

| 元件 | 授權 | 來源 | 說明 |
|---|---|---|---|
| PortAudio 19.7.0 | MIT（SPDX `MIT`；「PortAudio License」即 MIT 條文，另附不具約束力的回饋修改請求）。Copyright (c) 1999-2006 Ross Bencina and Phil Burk | portaudio.com | 建置時由 `scripts/bootstrap_portaudio.sh` 下載並驗 SHA-256；靜態連結進 `project2_live`／`project3_live`；不進 git。授權全文：壓縮檔中的 `LICENSE.txt` |
| ALSA `libasound`（僅 Linux） | LGPL-2.1-or-later | alsa-project.org | PortAudio 在 Linux 上使用的作業系統函式庫；動態連結，不隨附散布。macOS 使用系統的 Core Audio framework |
| SpeexDSP（resampler：`resample.c`、`speex_resampler.h`、`arch.h`） | BSD-3-Clause。Copyright Xiph.Org Foundation、Jean-Marc Valin、Thorvald Natvig 等（`COPYING`） | Xiph.Org（github.com/xiph/speexdsp，commit `7a15878`） | 隨 AHS release 的 `upstream/third_party/speexdsp/` 原樣保留，附 `COPYING`，並於 `provenance.json` 記錄各檔 SHA-256；未修改 |
| AHS、KCS 演算法原始碼 | 依各 release 的 `PROVENANCE.md` | 專案內 AHS／KCS repo | `upstream/` 原樣複製 |
| SPSC ring buffer | 專案內 | 源自 quant-architect，註記於 `detail/spsc_ring.hpp` | |

## 測試與掃描工具（僅開發使用，不屬於交付內容）

| 工具 | 授權 | 用途 |
|---|---|---|
| Playwright 1.63.0（含 Chromium、Firefox、WebKit 版本） | Apache-2.0（Microsoft） | 瀏覽器相容性測試，`tests/browser/` |
| Bandit | Apache-2.0（PyCQA） | Python 靜態分析 |
| Semgrep Community Edition | LGPL-2.1（Semgrep Inc.） | 靜態分析 |
| pip-audit | Apache-2.0（PyPA） | 相依套件漏洞檢查 |
| Gitleaks | MIT | 機密資訊掃描 |
| Cppcheck | GPL-3.0-or-later | C/C++ 靜態分析 |
| OWASP ZAP | Apache-2.0（OWASP／Checkmarx） | 網頁弱點掃描 |

以上工具只在開發或 CI 機器上執行，不隨交付內容散布。見 [docs/reports/SECURITY_SCAN_TW.md](docs/reports/SECURITY_SCAN_TW.md)。

## 合約檢查

- 沒有使用中國大陸廠牌的套件、服務、元件或 CDN。
- 程式中沒有寫死的密碼、金鑰或權杖（Quencher 不需要任何憑證）；已以 Gitleaks 與 Semgrep `p/secrets` 掃描完整 git 歷史與原始碼確認（[SECURITY_SCAN_TW.md](docs/reports/SECURITY_SCAN_TW.md)）。
- 上列授權已於 2026-12-10 依各元件隨附的授權檔核對（PortAudio `LICENSE.txt`、SpeexDSP `COPYING`）。
