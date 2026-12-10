<center> <a href="API.md">ENG</a> / <a href="API_TW.md">zhTW</a> </center>

# Quencher REST API v1

Base URL：`http://127.0.0.1:8765/api/v1`。請求與回應皆為 JSON（UTF-8），只接受本機連線。

## 請求規則

| 規則 | 拒絕時回應 |
|---|---|
| `Host` 必須是 `127.0.0.1:<port>`、`localhost:<port>` 或 `[::1]:<port>`（防 DNS rebinding） | 421 |
| POST：若帶 `Origin`，必須是上列主機之一（防跨站請求） | 403 |
| POST：`Content-Type: application/json`，body 為 JSON 物件且 ≤ 64 KiB | 415／413／400 |
| `Content-Length` 必須是非負整數；不支援 `Transfer-Encoding`（chunked） | 400 |
| JSON 的 `NaN`／`Infinity`、布林值或非有限數值作為參數 | 400 |
| 路由未讀取的請求主體會使連線關閉；請求中途沉默 30 秒的用戶端會被斷線 | – |
| body 有未知欄位或數值不合法 | 400 |
| 引擎或建置失敗 | 500 |

錯誤格式：`{"error": {"code": 400, "message": "..."}}`。

## Endpoints

### `GET /info`
`{"name": "quencher", "version": "0.1.0", "sample_rate": 48000}`

### `GET /systems`
每個系統提供的內容；網頁與 CLI 都依此產生。

```json
[{
  "id": "p3", "title": "P3 按鍵噪音", "description": "...",
  "releases": ["passthrough", "kcs-v23-ce6237c12"],
  "sources": ["snr0_sparse_in_gap_t1", "..."],
  "live_ready": true,
  "live_params": {
    "kcs-v23-ce6237c12": [
      {"key": "input", "label": "輸入裝置", "kind": "device_in", "lo": 0, "hi": 255},
      {"key": "output", "label": "輸出裝置", "kind": "device_out", "lo": 0, "hi": 255}
    ]
  },
  "metrics": [{"key": "fallback_pct", "label": "備援比例", "tone": "warn", "unit": "%", "rate": false}]
}]
```

- `kind`：`device_in`｜`device_out`（填 `/devices` 的裝置 `index`）｜`int`｜`float`。
- 沒有 `default` 的參數，省略時交由引擎使用自己的預設值。
- `metrics.tone`：`good` 一律綠色；`warn`／`bad` 在數值 > 0 時上色。`rate`：是否顯示每秒變化量。

### `GET /devices`
`[{"index": 1, "name": "MacBook Air Microphone", "host_api": "Core Audio", "inputs": 1, "outputs": 0, "rate": 48000.0, "default_input": true, "default_output": false}]`

### `POST /offline`
請求：`{"system": "p3", "source": "snr0_sparse_in_gap_t1", "releases": ["passthrough", "kcs-v23-ce6237c12"]}`

回應：
```json
{"system": "p3", "source": "...", "note": "hop 32 frames ...", "marker_s": null,
 "tracks": [{"key": "input", "label": "輸入（含按鍵噪音）", "file": "p3_input.wav",
             "url": "/files/p3_input.wav?v=1765...", "seconds": 6.0,
             "envelope_db": [-62.1, ...], "envelope_ms": 20, "stats": {"triggers": 4}}]}
```
離線執行依序進行；每次執行會覆蓋該系統上一次的 WAV。`url` 提供 16-bit、48 kHz、mono 的 WAV。

### `GET /live`
```json
{"running": true, "exit_code": null, "elapsed_s": 3.4,
 "meta": {"system": "p3", "release": "kcs-v23-ce6237c12", "params": {"input": 1, "output": 1}},
 "stats": {"callbacks": 5120, "processed_frames": 163840, "fallback_frames": 0, "fallback_pct": 0.0, "t": 3.25},
 "log": ["引擎輸出中不是統計行的內容"],
 "levels": {"window_ms": 20, "count": 170, "input": [-31.2, -12.4, ...], "output": [-31.5, -27.9, ...]}}
```

`levels`：這次執行最近 10 秒，每 `window_ms` 一組峰值（dBFS，下限 −100）：麥克風 `input` 與處理後 `output`。`count` 是這次執行累計的窗數，用來判斷哪些是新值。引擎以 `level <input> <output>` 行輸出（`--levels`）。

### `POST /live/start`
`{"system": "p2", "release": "v7-minphase-c0291dd1e", "params": {"input": 1, "output": 1}}` → 回應格式同 `GET /live`。同一時間只能有一個即時執行（已在執行時回 500）。rt-audio 的系統只接受 `input`、`output`；frames（32）、裝置緩衝（1 ms）、執行到停止、P2 的輸出增益 1 都是固定的。

### `POST /live/stop`
Body 為 `{}`。送出 SIGINT，引擎印出最終統計後結束。回應格式同 `GET /live`。

## 非 API 路徑

`/`、`/app.js`、`/app.css`、`/icon.svg`（網頁）與 `/files/<name>.wav`（離線輸出）。所有回應都帶嚴格的 CSP、`X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer` 與 `Cache-Control: no-store`。
