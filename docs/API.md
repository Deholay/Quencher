<center> <a href="API.md">ENG</a> / <a href="API_TW.md">zhTW</a> </center>

# Quencher REST API v1

Base URL `http://127.0.0.1:8765/api/v1`. JSON in, JSON out (UTF-8). Loopback only.

## Request rules

| Rule | Refusal |
|---|---|
| `Host` must be `127.0.0.1:<port>`, `localhost:<port>` or `[::1]:<port>` (DNS-rebinding guard) | 421 |
| POST: `Origin`, if sent, must be one of the hosts above (cross-site guard) | 403 |
| POST: `Content-Type: application/json`, body a JSON object ≤ 64 KiB | 415 / 413 / 400 |
| `Content-Length` must be a non-negative integer; `Transfer-Encoding` (chunked) is not supported | 400 |
| JSON `NaN` / `Infinity`, booleans or non-finite numbers as params | 400 |
| A request body the route does not read closes the connection; a client silent for 30 s mid-request is disconnected | – |
| Unknown body fields, bad values | 400 |
| Engine or build failure | 500 |

Errors: `{"error": {"code": 400, "message": "..."}}`.

## Endpoints

### `GET /info`
`{"name": "quencher", "version": "0.1.0", "sample_rate": 48000}`

### `GET /systems`
What each system offers; the web UI and the CLI are built from this.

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

- `kind`: `device_in` | `device_out` (a device `index` from `/devices`) | `int` | `float`.
- A param without `default` is left to the engine when omitted.
- `metrics.tone`: `good` always green; `warn`/`bad` coloured when the value is > 0. `rate`: show per-second change.

### `GET /devices`
`[{"index": 1, "name": "MacBook Air Microphone", "host_api": "Core Audio", "inputs": 1, "outputs": 0, "rate": 48000.0, "default_input": true, "default_output": false}]`

### `POST /offline`
Request `{"system": "p3", "source": "snr0_sparse_in_gap_t1", "releases": ["passthrough", "kcs-v23-ce6237c12"]}`

Response:
```json
{"system": "p3", "source": "...", "note": "hop 32 frames ...", "marker_s": null,
 "tracks": [{"key": "input", "label": "輸入（含按鍵噪音）", "file": "p3_input.wav",
             "url": "/files/p3_input.wav?v=1765...", "seconds": 6.0,
             "envelope_db": [-62.1, ...], "envelope_ms": 20, "stats": {"triggers": 4}}]}
```
Runs are serialized; each run overwrites the previous WAVs of that system. `url` serves a 16-bit 48 kHz mono WAV.

### `GET /live`
```json
{"running": true, "exit_code": null, "elapsed_s": 3.4,
 "meta": {"system": "p3", "release": "kcs-v23-ce6237c12", "params": {"input": 1, "output": 1}},
 "stats": {"callbacks": 5120, "processed_frames": 163840, "fallback_frames": 0, "fallback_pct": 0.0, "t": 3.25},
 "log": ["engine output lines that are not stats"],
 "levels": {"window_ms": 20, "count": 170, "input": [-31.2, -12.4, ...], "output": [-31.5, -27.9, ...]}}
```

`levels`: the last 10 s of the run, one peak pair per `window_ms` window (dBFS, floor −100): microphone `input` and processed `output`. `count` is the total number of windows this run has produced, so a client can tell which values are new. The engines print them as `level <input> <output>` lines (`--levels`).

### `POST /live/start`
`{"system": "p2", "release": "v7-minphase-c0291dd1e", "params": {"input": 1, "output": 1}}` → same shape as `GET /live`. One live run at a time (500 if one is running). The rt-audio systems only take `input` and `output`; frames (32), device buffer (1 ms), run-until-stopped and, on P2, unity output gain are fixed.

### `POST /live/stop`
Body `{}`. Sends SIGINT; the engine prints final stats and exits. Returns the `GET /live` shape.

## Non-API paths

`/` `/app.js` `/app.css` `/icon.svg` (web UI) and `/files/<name>.wav` (offline output). Every response carries a strict CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store`.
