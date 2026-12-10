<center> <a href="ALGORITHM_INTERFACE.md">ENG</a> / <a href="ALGORITHM_INTERFACE_TW.md">zhTW</a> </center>

# 接上演算法

> 執行緒、優先權與運算預算等即時規則見 [INTEGRATION_SPEC_TW.md](INTEGRATION_SPEC_TW.md)，接 C++ 演算法前必讀。

演算法可以從兩個層級接進 Quencher：

| 情況 | 接在哪裡 | 要改的地方 |
|---|---|---|
| 現有系統（P2 / P3）的新版本 | rt-audio 的 C++ release | 只改 rt-audio；Quencher 自動列出 |
| 全新的處理系統（新產品、新引擎、非 rt-audio） | Quencher 的 `System` 接口 | 新增一個 Python 類別並登錄 |

## 1. 新版本（C++，rt-audio）

P2 與 P3 的演算法都實作 rt-audio 的處理器介面，依 rt-audio 的 release 規格發布：

- P2（AHS）：`rt-audio/release/ahs/SPEC_TW.md`，資料夾 `release/ahs/ahs-<version>-<commit>/`，登錄在 `release/ahs/registry.cpp`。
- P3（KCS）：`rt-audio/release/kcs/SPEC_TW.md`，實作 `rt_audio::project3::AudioProcessor`（48 kHz、mono、float32、block ≤ 128 frames、宣告 `lookahead_frames`），資料夾 `release/kcs/kcs-<version>-<commit>/`，登錄在 `release/kcs/registry.cpp`。

建置 rt-audio 後，新版本就會出現在 `GET /api/v1/systems` 的 `releases`、網頁與 CLI，Quencher 這邊不用改。Quencher 依資料夾名稱列出版本，名稱必須與 `project2_live --processor` / `project3_live --processor` 接受的名稱一致（P2 去掉 `ahs-` 前綴）。

## 2. 新系統（Python，`quencher/systems/base.py`）

繼承 `System`，實作下列方法，再加進 `quencher/systems/__init__.py` 的 `load()`：

| 方法 | 必要 | 說明 |
|---|---|---|
| `id`, `title`, `description` | ✓ | 系統代號（API 用）、顯示名稱、一句說明 |
| `releases()` | ✓ | 版本名稱，`passthrough` 排第一 |
| `sources()` | ✓ | 離線輸入案例名稱 |
| `offline(source, releases, workdir)` | ✓ | 回傳 `OfflineResult(tracks=[Track(key, label, audio, stats)], note, marker_s)`；`audio` 為 48 kHz mono float32 |
| `live_ready()` |  | 即時引擎是否可用 |
| `devices()` |  | 音訊裝置清單 |
| `live_params(release)` |  | `Param` 清單：網頁表單、CLI 參數與驗證都由它產生；上下限可依版本不同 |
| `live_command(release, values)` |  | 回傳要執行的 argv。程序須把統計行印到 stdout，收到 SIGINT 時乾淨結束 |
| `parse_stats(line)` |  | 預設解析 `callbacks=1 frames=2 ...` 格式 |
| `parse_level(line)` |  | 預設解析 `level <輸入 dBFS> <輸出 dBFS>`（每 20 ms 一行），給即時波形用 |
| `metrics()` / `derive(stats)` |  | 即時計數器與衍生數值（例如比例）；網頁只在 `bad` 類大於 0 時顯示 |

服務層負責：輸入驗證（版本、案例、參數範圍）、同時只允許一個即時程序、寫出 WAV 與波形包絡、HTTP 安全檢查。系統實作只需要處理自己的引擎。

`tests/test_core.py` 的 `Fake` 類別是最小的完整範例。
