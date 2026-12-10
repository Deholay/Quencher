<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Quencher

即時音訊處理系統（rt-audio，C++）與它的本機控制台（網頁、REST API、CLI）。
目前接上兩個系統：**P2 嘯叫抑制**（AHS）與 **P3 按鍵噪音抑制**（KCS）。

## 目錄與負責範圍

| 路徑 | 內容 | 負責 |
|---|---|---|
| `rt-audio/components/`、`rt-audio/apps/`、`rt-audio/notebook/*_bridge.cpp` | 即時系統：engine、worker、SPSC、裝置、優先權、bridge | 系統 |
| `quencher/`、`web/`、`tests/` | 服務層、REST API、網頁、CLI | 系統 |
| `docs/` | 接入規範、API、接口文件 | 系統 |
| `rt-audio/release/ahs/`、`rt-audio/release/kcs/` | 演算法 release（各自的 `upstream/` 原樣保留） | 演算法提供者 |
| `data/` | 測試音檔（不進 git，見 `data/README_TW.md`） | — |

**演算法怎麼接進系統：[docs/INTEGRATION_SPEC_TW.md](docs/INTEGRATION_SPEC_TW.md)**（執行緒分工、callback／worker 規則、優先權、運算預算、驗收清單）。

`rt-audio/` 以 git subtree 併入，保留原 repo 歷史。

## 控制台架構

```
web/ (HTML/CSS/JS)     quencher/cli.py
        │ HTTP /api/v1        │
        ▼                     ▼
  quencher/api.py  ──►  quencher/service.py      驗證、離線執行、即時程序管理
                              │  System 接口（quencher/systems/base.py）
                              ▼
                     quencher/systems/rtaudio.py  P2 / P3 轉接：路徑、建置、C++ 命令列
                              │
                              ▼
                 rt-audio（C++ 引擎 + release/ahs、release/kcs 演算法）
```

- 前端只認 `/api/v1`，系統清單、版本、裝置選單全部由 `GET /api/v1/systems` 決定，前端程式裡沒有寫死任何 P2/P3 細節。
- 新增系統或演算法的方式見 [docs/ALGORITHM_INTERFACE_TW.md](docs/ALGORITHM_INTERFACE_TW.md)。
- API 規格見 [docs/API_TW.md](docs/API_TW.md)。

## 安裝

需求：macOS 或 Linux、C++20 編譯器、make、Python ≥ 3.10。

```bash
python3 -m pip install -r requirements.txt
bash rt-audio/scripts/bootstrap_portaudio.sh    # 下載並建置 PortAudio 19.7.0（驗 SHA-256）
make -C rt-audio component live                 # C++ 函式庫與即時程式
make -C rt-audio test                           # C++ 測試（不開裝置）
```

離線 bridge 會在第一次使用時自動編譯。

或安裝成指令 `quencher`：

```bash
python3 -m pip install -e .
```

### 設定（環境變數，皆可省略）

| 變數 | 預設 | 用途 |
|---|---|---|
| `QUENCHER_RT_AUDIO` | `rt-audio/` | rt-audio 位置 |
| `QUENCHER_P2_SOURCES` | `data/p2` | P2 離線輸入 WAV |
| `QUENCHER_P3_SOURCES` | `data/p3` | P3 demo 案例 |
| `QUENCHER_OUT` | `var/out` | 輸出音檔與暫存檔 |

## 啟動網頁

```bash
python3 -m quencher serve --open
```

開啟 `http://127.0.0.1:8765`。伺服器只綁定本機 127.0.0.1，不對外開放。

### 畫面操作

整個頁面就是即時畫面：最近約 8 秒的捲動波形，灰色是麥克風輸入，實色是輸出，橘色是被演算法壓掉的部分。大數字是現在壓下多少（輸入減輸出的峰值，dB）。

- **上方**：P2 嘯叫抑制／P3 按鍵噪音；「離線 A/B」打開側邊抽屜；圓鈕切換深淺色。
- **▶／■**：開始、停止。會一直跑到按停止。
- **原音／抑制**：passthrough 或演算法。執行中切換會用同樣的裝置重開引擎，可以直接用耳朵和波形比較。
- **麥克風／喇叭**：唯一的設定，會依裝置名稱記住。
- **離線 A/B 抽屜**：選來源與版本 → 執行。每個版本一條波形；點波形跳轉，`1`–`9` 切換版本並保留播放位置，`空白` 播放／暫停。P2 的紅線為迴路增益跳升的時間點。「引擎紀錄」是即時引擎的原始訊息。
- **用喇叭會真的嘯叫**：音量先轉小再慢慢加。P3 原音模式會把輸入以原音量直接送到輸出。

## 命令列

```bash
python3 -m quencher systems                 # 系統、版本、輸入案例、即時參數
python3 -m quencher devices                 # 音訊裝置
python3 -m quencher offline p3 snr0_sparse_in_gap_t1 passthrough kcs-v23-ce6237c12 --out ./ab
python3 -m quencher live p2 v7-minphase-c0291dd1e --input 1 --output 1   # 執行到 Ctrl-C
python3 -m quencher live p3 kcs-v23-ce6237c12 --input 1 --output 1
```

每個指令都有 `--json` 輸出，方便腳本串接；`quencher <指令> --help` 看完整參數。

裝置一插拔，編號就會改變：即時執行前先用 `devices` 確認。

### 即時設定（固定）

只有裝置可以選，其他都固定成實機測過的設定：

| 設定 | 值 | 原因 |
|---|---|---|
| 執行時間 | 直到停止 | 抑制器本來就是一直開著；Ctrl-C／■ 停止 |
| 每次 callback 的 frames | 32（P3：KCS hop 32） | 延遲最低；引擎本身預設 128 |
| 向裝置要求的緩衝 | 1 ms | 系統會調到裝置的最小值。PortAudio 自己的預設大很多（ZOOM H4essential：往返 26.4 ms，改後 13.0 ms） |
| 輸出增益（P2） | 1（原音量） | 跟 passthrough 同音量，比較才公平；音量用喇叭調 |

要試其他數值，直接執行引擎（`rt-audio/build/project2_live --help`）。

裝置往返延遲用 `rt-audio/build/loopback_latency` 量（輸出 → 線材或空氣 → 輸入），見 [rt-audio/README_TW.md](rt-audio/README_TW.md)。

## 測試

```bash
python3 -m unittest discover -s tests
```

測試使用假系統，不需要 rt-audio 或音訊裝置。

沒有真實錄音時，`python3 scripts/make_synthetic_data.py` 會在 `data/p2` 與 `data/p3` 產生合成輸入，讓離線 A/B 可以運作。瀏覽器相容性測試見 [tests/browser/](tests/browser/README_TW.md)；rt-audio 自身的測試以 `make -C rt-audio test` 執行。

## 第三方套件

見 [THIRD_PARTY_TW.md](THIRD_PARTY_TW.md)。

## 報告

| 報告 | 內容 |
|---|---|
| [瀏覽器相容性測試](docs/reports/BROWSER_TEST_TW.md) | Chrome、Firefox、Safari 引擎（WebKit）、Edge，於 1280×800、768×1024、375×812；附截圖。重跑方式：[tests/browser/README_TW.md](tests/browser/README_TW.md) |
| [安全掃描](docs/reports/SECURITY_SCAN_TW.md) | Bandit、Semgrep、pip-audit、Gitleaks、Cppcheck、OWASP ZAP；發現項目、修正與理由；原始輸出 |
