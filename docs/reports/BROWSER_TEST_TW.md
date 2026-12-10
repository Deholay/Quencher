<center> <a href="BROWSER_TEST.md">ENG</a> / <a href="BROWSER_TEST_TW.md">zhTW</a> </center>

# 瀏覽器相容性與響應式版面測試紀錄

**結果：四種瀏覽器引擎、三種視窗尺寸，共 172 項檢查全部通過**（4 瀏覽器 × 3 尺寸 × 14 項，另每個瀏覽器各 1 項裝置 API 失敗檢查）。

| | |
|---|---|
| 日期 | 2026-12-10 |
| 測試程式 | [`tests/browser/compat.test.js`](../../tests/browser/compat.test.js)（Playwright 1.63.0，headless） |
| 作業系統 | Ubuntu 24.04.5 LTS，Linux 6.18，x86_64（雲端容器，無音訊硬體） |
| 伺服器 | `python3 -m quencher serve --port 8765`（Quencher 0.1.0），rt-audio 由本 repo 建置，PortAudio 19.7.0 |
| 測試資料 | 合成訊號，由 [`scripts/make_synthetic_data.py`](../../scripts/make_synthetic_data.py) 產生（`data/p2/synthetic_voice.wav`、`data/p3/synthetic_sparse_clicks/`） |
| 原始結果 | [`browser/results.json`](browser/results.json)；截圖在 [`browser/`](browser/) |

## 結果

| 瀏覽器 | 版本 | 引擎 | 作業系統 | 視窗尺寸 | 結果 | 問題 |
|---|---|---|---|---|---|---|
| Google Chrome（Chromium） | 158.0.8127.88 | Blink | Ubuntu 24.04 | 1280×800 | 通過（14/14） | – |
| Google Chrome（Chromium） | 158.0.8127.88 | Blink | Ubuntu 24.04 | 768×1024 | 通過（14/14） | – |
| Google Chrome（Chromium） | 158.0.8127.88 | Blink | Ubuntu 24.04 | 375×812 | 通過（14/14） | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 1280×800 | 通過（14/14） | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 768×1024 | 通過（14/14） | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 375×812 | 通過（14/14） | – |
| Safari 引擎（WebKit） | 26.6 | WebKit | Ubuntu 24.04 | 1280×800 | 通過（14/14） | 見說明 1 |
| Safari 引擎（WebKit） | 26.6 | WebKit | Ubuntu 24.04 | 768×1024 | 通過（14/14） | 見說明 1 |
| Safari 引擎（WebKit） | 26.6 | WebKit | Ubuntu 24.04 | 375×812 | 通過（14/14） | 見說明 1、2 |
| Microsoft Edge（stable） | 158.0.4370.61 | Blink | Ubuntu 24.04 | 1280×800 | 通過（14/14） | – |
| Microsoft Edge（stable） | 158.0.4370.61 | Blink | Ubuntu 24.04 | 768×1024 | 通過（14/14） | – |
| Microsoft Edge（stable） | 158.0.4370.61 | Blink | Ubuntu 24.04 | 375×812 | 通過（14/14） | – |
| 以上四種 | 同上 | | Ubuntu 24.04 | 1280×800，`/api/v1/devices` 強制回 HTTP 500 | 各通過（1/1） | – |

## 每次執行的檢查項目

1. 頁面載入且 API 連線成功（狀態標籤顯示「已連線」）。
2. 首次載入、P3 結果、P2 結果、即時分頁皆無水平溢出（`document.documentElement.scrollWidth <= innerWidth`）。
3. P3 離線 A/B（輸入、passthrough、KCS v23、乾淨參考）產生 4 軌，每軌波形 canvas 皆有繪製像素。
4. 產生的 `/files/*.wav`（16-bit PCM、48 kHz）可在 `<audio>` 元素載入（`loadedmetadata`，長度 6.00 秒），WebKit 亦然。
5. 鍵盤：`2`、`1` 切換作用中軌道；`空白鍵` 播放／暫停並切回。
6. P2 離線 A/B（來源、passthrough、AHS v7）產生 3 軌且 canvas 皆已繪製。兩次執行同時驗證 P2／P3 系統切換。
7. 深淺色切換會改變 `data-theme`、頁面背景與 `localStorage` 儲存值，並可切回。
8. 即時分頁顯示該版本的參數表單（input、output、seconds、frames、gain、latency）與裝置選單。本機沒有音訊裝置，清單為空，選單提供「系統預設」，並顯示找不到裝置的說明。
9. 整個執行過程沒有 console 錯誤或未攔截的頁面錯誤。
10. 另一次執行：強制 `/api/v1/devices` 回傳 HTTP 500，即時表單仍須以系統預設裝置正常顯示，並出現「無法列出裝置（…），將使用系統預設。」

## 發現並修正的缺陷

| # | 位置 | 問題 | 修正 |
|---|---|---|---|
| 1 | `web/app.js` `loadDevices` | `/api/v1/devices` 失敗時 `state.devices` 維持 `null`，裝置選單永遠停在「載入中…」；錯誤訊息寫在 `#liveErr`，切換系統時又會被清掉。 | 失敗或空清單時改為 `[]`（系統預設裝置），原因顯示在新的 `#devNote` 狀態列。由檢查 10 驗證。 |
| 2 | `web/app.js` `select` | 快速切換軌道（第一個 WAV 尚未載入就按 `2` 再按 `1`）時，前一軌等待中的跳轉處理器仍掛著，會在第二個音源載入時以錯誤位置觸發。 | 設定新音源前先移除等待中的處理器。 |

## 說明與限制

1. **Linux 上的 WebKit 不等於 Safari。**WebKit 測試使用 Playwright 在 Linux 上的 WebKit 版本（26.6）：版面、JavaScript 與 CSP 引擎與 Safari 相同，但不含 Apple 的媒體架構、字型與 macOS／iOS 系統整合。交付前應在真正的 macOS 與 iOS Safari 上手動抽測：載入頁面、執行一次 P3 A/B、播放一軌、用 `1`／`2` 切換。
2. 375×812 的 WebKit 截圖中，播放列（`.transport`）蓋在某一軌上方。播放列設計為 `position: sticky; bottom: 0`，WebKit 的全頁截圖會把它畫在 812 px 高視窗中的位置；實際在瀏覽器裡，它固定在畫面底部，清單在其後捲動。
3. Playwright 截圖時會在頁面注入樣式表，WebKit 會記錄一則 CSP 拒絕訊息，這是我們的 `style-src 'self'` 正常運作。測試只在截圖期間忽略 console 輸出；應用程式本身沒有任何 CSP 違規。
4. **未測試即時音訊。**雲端機器沒有麥克風與喇叭，因此無法測試以真實裝置啟動／停止即時處理、即時統計卡片與實際聲音輸出。播放只驗證到「瀏覽器已解碼 WAV 且播放器狀態正確切換」，沒有實際聽到聲音。這些需在有音訊硬體的機器上手動測試。
5. Edge 會自行連線 `www.bing.com` 與 `edge.microsoft.com`（瀏覽器服務）。這些請求來自瀏覽器本身而非網頁；網頁的 CSP 只允許 `connect-src 'self'`。
6. 視窗尺寸以視窗大小模擬（未模擬觸控，讓各引擎條件一致；Firefox 沒有行動裝置模擬模式）。

## 截圖

`browser/<瀏覽器>_<尺寸>_<畫面>.png`。瀏覽器為 `chromium`、`firefox`、`webkit` 或 `msedge`；尺寸為 `1280x800`、`768x1024` 或 `375x812`；畫面為 `p3_offline`、`p2_offline` 或 `live`。例如：[Chrome 1280×800 P3](browser/chromium_1280x800_p3_offline.png)、[Firefox 768×1024 P2](browser/firefox_768x1024_p2_offline.png)、[WebKit 375×812 即時](browser/webkit_375x812_live.png)、[Edge 375×812 P3](browser/msedge_375x812_p3_offline.png)。

## 重跑

見 [`tests/browser/README_TW.md`](../../tests/browser/README_TW.md)。
