# Quencher

rt-audio 處理系統的本機控制台：網頁介面、REST API、命令列（CLI）共用同一個服務層。
目前接上兩個系統：**P2 嘯叫抑制**（AHS）與 **P3 按鍵噪音抑制**（KCS）。所有聲音處理都由 rt-audio 的 C++ 引擎完成，本 repo 只負責驗證請求、啟動引擎、讀寫音檔與呈現結果。

## 架構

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

- 前端只認 `/api/v1`，系統清單、版本、可調參數、統計卡片全部由 `GET /api/v1/systems` 決定，前端程式裡沒有寫死任何 P2/P3 細節。
- 新增系統或演算法的方式見 [docs/ALGORITHM_INTERFACE.md](docs/ALGORITHM_INTERFACE.md)。
- API 規格見 [docs/API.md](docs/API.md)。

## 安裝

需求：macOS 或 Linux、Python ≥ 3.10、已建置的 rt-audio（`make component live`）。

```bash
python3 -m pip install -r requirements.txt
```

或安裝成指令 `quencher`：

```bash
python3 -m pip install -e .
```

### 設定（環境變數，皆可省略）

| 變數 | 預設 | 用途 |
|---|---|---|
| `QUENCHER_RT_AUDIO` | 與本 repo 同層的 `rt-audio/` | rt-audio checkout |
| `QUENCHER_P2_SOURCES` | `<rt-audio>/../testdata` | P2 離線輸入 WAV |
| `QUENCHER_P3_SOURCES` | `<rt-audio>/../KCS_demo_20261102_48k` | P3 demo 案例 |
| `QUENCHER_OUT` | `var/out` | 輸出音檔與暫存檔 |

## 啟動網頁

```bash
python3 -m quencher serve --open
```

開啟 `http://127.0.0.1:8765`。伺服器只綁定本機 127.0.0.1，不對外開放。

### 畫面操作

- **上方切換**：P2 嘯叫抑制／P3 按鍵噪音；右上角切換深淺色。
- **離線 A/B**：選來源與版本 → 執行。每個版本一條波形；點波形跳轉，`1`–`9` 切換版本並保留播放位置，`空白` 播放／暫停。P2 的紅線為迴路增益跳升的時間點。
- **即時**：選版本、輸入／輸出裝置與參數 → 開始。卡片每 250 ms 更新引擎計數器；「引擎輸出」可展開看原始訊息。**請戴耳機**，用喇叭可能產生真的嘯叫。

## 命令列

```bash
python3 -m quencher systems                 # 系統、版本、輸入案例、即時參數
python3 -m quencher devices                 # 音訊裝置
python3 -m quencher offline p3 snr0_sparse_in_gap_t1 passthrough kcs-v23-ce6237c12 --out ./ab
python3 -m quencher live p3 kcs-v23-ce6237c12 --input 1 --output 2 --seconds 30
```

每個指令都有 `--json` 輸出，方便腳本串接；`quencher <指令> --help` 看完整參數。

## 測試

```bash
python3 -m unittest discover -s tests
```

測試使用假系統，不需要 rt-audio 或音訊裝置。

## 第三方套件

見 [THIRD_PARTY.md](THIRD_PARTY.md)。
