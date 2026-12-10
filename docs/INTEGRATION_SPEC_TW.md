<center> <a href="INTEGRATION_SPEC.md">ENG</a> / <a href="INTEGRATION_SPEC_TW.md">zhTW</a> </center>

# 算法接入系統規範（rt-audio）

版本 1.0 · 2026-12-10 · 適用 `rt-audio/`（P2 嘯叫抑制、P3 按鍵噪音抑制）

本文件規定演算法如何接進 rt-audio 即時系統：哪些工作放在哪條執行緒、可以做什麼、不可以做什麼、執行緒優先權怎麼設，以及交付時要附什麼證據。用語：**必須**＝違反即不收；**應**＝例外須書面說明；**可**＝選用。

## 1. 責任分界

| 項目 | 系統（rt-audio＋Quencher） | 演算法 |
|---|---|---|
| 音訊裝置開關、callback 觸發、取樣率／block 協商 | ✓ | |
| 執行緒建立、啟停順序、優先權設定 | ✓ | |
| SPSC queue、資料搬運、時間戳、丟棄與備援政策 | ✓ | |
| 統計計數器、網頁／API／CLI | ✓ | |
| 訊號處理正確性與音質指標 | | ✓ |
| 遵守本文件第 3–5 節的執行緒規則與運算預算 | | ✓ |
| 宣告延遲（`lookahead_frames`、群延遲）並提供量測 | | ✓ |
| 依 release 規格打包（版本資料夾、`upstream/` 原樣、`PROVENANCE.md`） | | ✓ |

判定原則：系統保證「callback 準時、資料按規格送達、演算法逾時時有備援」；演算法保證「在分配的執行緒與預算內完成，且只透過規定的介面輸出」。演算法違反第 3 節規則造成的爆音、卡頓或延遲，不屬於系統缺陷。

## 2. 執行緒模型

每個即時執行只有三種執行緒：

| 執行緒 | 建立者 | 優先權 | 用途 |
|---|---|---|---|
| **Audio callback**（裝置 IO thread） | 作業系統音訊 API（Core Audio／ALSA 經 PortAudio） | 由音訊 API 決定，系統不修改 | 搬運音訊、執行 callback 內的 DSP |
| **Worker**（每個 engine 一條） | `Worker<P>`（P2）／`ProcessingWorker`（P3） | 預設即時（第 6 節） | 分析（P2）或整段處理（P3） |
| **Control** | 主程式 | 一般 | `prepare`、啟停、讀統計、與 Quencher 溝通 |

Quencher 的 Python 程序（API、網頁、CLI）只透過子程序與標準輸出跟引擎溝通，不在音訊路徑上，永遠以一般優先權執行。

**演算法不得自行建立執行緒、執行緒池或改變任何執行緒的優先權**。需要平行運算時向系統提出，由系統統一配置。

## 3. 各執行緒可以做什麼

### 3.1 Audio callback（最嚴格）

**必須**：
- 在每次呼叫內處理完並寫滿所有輸出樣本。
- 有界時間：最壞情況運算時間 ≤ callback 週期的 **25%**（48 kHz、128 frames 時為 0.67 ms）。

**禁止**（`noexcept` 不等於即時安全）：
- 配置或釋放記憶體（`new`／`malloc`／`std::vector` 擴容／`std::string`／`std::function` 捕獲）。
- 加鎖或等待：mutex、condition variable、semaphore、`join`、`sleep`、spin-wait 等候其他執行緒。
- 檔案、終端、網路 I/O，log 輸出。
- 系統呼叫（含取得時間以外的大多數 syscall）、例外拋出、無上界迴圈、動態載入。
- 依輸入資料而大幅改變運算量的演算法路徑（例如偵測到事件才跑 FFT），除非該最壞情況仍在預算內。

### 3.2 Worker

**可**：較重的運算（FFT、偵測、推論、修復），可累積上下文。

**必須**：
- 不阻塞 callback：只透過系統提供的 sink／queue 輸出，失敗時自行決定重試或放棄，不得等待。
- 平均處理時間 ≤ hop 週期的 **50%**，最壞情況 ≤ 1 個 hop 週期（與第 6 節排程參數一致）。
- 不配置記憶體、不做 I/O（與 callback 相同理由：worker 是即時排程，被頁面錯誤或 I/O 卡住會造成整串遲到）。所有緩衝在 `prepare()` 配置。

### 3.3 Control（`prepare()`）

在啟動前、非即時執行緒上呼叫一次。所有記憶體、模型、表格、濾波器狀態都**必須**在這裡配置完成。可以做 I/O 與載入檔案。

## 4. 工作要放在哪裡

### 4.1 P2 嘯叫抑制：「callback 做 DSP，worker 做分析」

```
麥克風 → callback：processor.process() → 喇叭
           │ ① tap（音訊副本）         ▲ ② 參數／指令（每 block 最多讀 4 筆，取最新）
           ▼                         │
         Q1 (32) ──► worker：handler.on_audio() ──► Q2 (32)
```

| 工作 | 放在 | 介面 |
|---|---|---|
| 濾波（notch、IIR、AFC 濾波器）、增益、平滑、bypass、輸出限幅 | callback | `RealtimeProcessor::process()` |
| 套用新參數（係數切換、內插） | callback，block 開頭 | `RealtimeProcessor::apply_parameters()` |
| 嘯叫偵測、頻譜分析、峰值追蹤、決策 | worker | `AnalysisHandler::on_audio()` → `ParameterSink::try_submit_parameters()` |
| 自訂指令型別（非 notch 參數） | 自訂 Protocol `P` | `Engine<P>` + `Worker<P>` |

選型：

| 型態 | 條件 | 做法 |
|---|---|---|
| A 全在 callback | 總運算符合 3.1 預算 | `DefaultProtocol` + `RealtimeProcessor`（例：`v7-*` callback releases） |
| B 背景分析＋notch 參數 | 偵測太重，結果可用 notch 參數表達 | A + `AnalysisHandler` |
| C 背景分析＋自訂指令 | 需要自訂結果型別 | 自訂 `P`（例：`v7-split`） |

規則：worker 的結果最快在**下一個** callback 生效；參數為完整快照（非差量），`revision` 嚴格遞增；指令過舊或格式錯誤會被拒收並計數。

### 4.2 P3 按鍵噪音：「全部在 worker，callback 只搬運與備援」

```
麥克風 → callback 輸入階段 → input SPSC (32) → worker：processor.on_audio() → output SPSC (32)
                │                                                          │
                └──── 固定延遲的原音 ────► callback 輸出階段（同位置有結果就播結果，否則播原音）
```

| 工作 | 放在 | 介面 |
|---|---|---|
| 所有演算法運算（STFT、分類、遮罩、AR 修復、ISTFT、重取樣） | worker | `AudioProcessor::on_audio(block, sink)` |
| 初始化模型與 window | control | `AudioProcessor::prepare(config)` |
| 播放時間選擇、原音備援、延遲對齊 | callback（系統） | 演算法不得介入 |

規則（詳見 `rt-audio/components/project3/README_TW.md`）：
- 輸出 `first_sample` 指向原始輸入位置，**不可**加上 lookahead 或延遲。
- 每塊 `frames == block_frames`，起點為 hop 整數倍，遞增不重疊；可跳過沒有結果的區塊。
- 宣告 `lookahead_frames`；系統以 `delay_frames ≥ block_frames + lookahead_frames` 設定固定延遲。
- 結果晚於播放期限即被丟棄並以原音備援（`fallback_frames` 計數），**不是錯誤，但必須在預算內維持低比例**（第 7 節）。

## 5. 資料與時間契約

| 項目 | 規格 |
|---|---|
| 格式 | float32 interleaved；P3 KCS 限 mono |
| 取樣率 | 48000 Hz（合約）；演算法內部可重取樣，延遲須計入宣告 |
| Block | 裝置 callback 1–2048 frames；**KCS 限 ≤ 128**；P3 預設 hop = callback = 32 |
| 時間 | 每個 block 帶 `first_sample`（樣本序號）；裝置斷續以 `status_flags`／`input_missing` 標示，演算法必須自行處理缺口 |
| 緩衝壽命 | 傳入的 block 指標只在該次呼叫有效；要保留必須複製 |
| Queue | 容量 32、單一生產者／單一消費者；滿了丟最新一筆並計數，不會擴容 |

## 6. 優先權設計（系統預設）

| 執行緒 | 預設 | macOS | Linux | 失敗時 |
|---|---|---|---|---|
| Audio callback | 不修改 | Core Audio IO thread（系統即時） | ALSA／JACK 執行緒 | — |
| Worker | `realtime` | `THREAD_TIME_CONSTRAINT_POLICY`：period = P2 callback 週期／P3 hop 週期；computation = max(period × 50%, 50 µs)；constraint = period；preemptible。並加入裝置的 **IO workgroup**，與 IO thread 同步排程 | `SCHED_FIFO`，priority 70（clamp 到系統範圍） | 印出警告，以一般優先權繼續，行為相同 |
| Control／Quencher | 一般 | — | — | — |

- 可用 `--worker-priority normal` 關閉，用於除錯或比較。實際取得的等級會印出：`Worker priority: workgroup | time_constraint | sched_fifo | none`。
- Linux 需要 `CAP_SYS_NICE` 或 `/etc/security/limits.conf` 的 `rtprio`，否則退回 `none`。
- Worker 沒工作時睡 200 µs 輪詢，不由 callback 喚醒（callback 不可做喚醒這類系統呼叫）。
- **為什麼 computation = 50%**：讓排程器保留一半週期給其他即時工作；演算法若需要超過 50%，代表在目前 block 大小下不可行，應增大 hop（換取延遲）或降低運算量，而不是要求提高優先權。

## 7. 驗收（演算法交付時必須附上）

| # | 項目 | 方法 | 標準 |
|---|---|---|---|
| 1 | 即時安全 | 審查 callback／worker 路徑；`make test` | 無配置、鎖、I/O；測試通過 |
| 2 | Callback 運算時間 | 離線 bridge（`ahs_bridge loop`／`kcs_bridge run`）的每次 callback 計時 `_cb_us`；網頁離線 A/B 顯示 P2 `callback p99 µs` | p99 ≤ 週期 25%，最大值 ≤ 50% |
| 3 | Worker 運算時間 | bridge `stages` 模式（各階段每 block 耗時 mean／p99／max） | 平均 ≤ hop 50%，最大 ≤ hop |
| 4 | 即時備援比例（P3） | `project3_live` 統計 `fallback_frames / (processed + fallback)` | 中位數 ≤ 1%（未隔離機器參考值） |
| 5 | 丟棄與拒收 | live 統計 `analysis_dropped`、`commands_rejected`、`input_dropped` | 正常執行為 0 |
| 6 | 延遲宣告 | 脈衝量測（bridge `latency`） | 與宣告值一致 |
| 7 | 離線＝即時 | 同輸入在 bridge（sync）與 live 節拍下輸出 | 逐樣本相同（P3 不同 hop 亦相同） |
| 8 | 打包 | `release/<ahs|kcs>/SPEC.md` §2 | 版本資料夾、`upstream/` 原樣、`PROVENANCE.md` SHA-256、`registry.cpp` 登錄 |

通過後，版本會自動出現在 Quencher 網頁、API（`GET /api/v1/systems`）與 CLI。

## 8. 參考

- P2 介面與失敗處理：`rt-audio/README_TW.md`、`rt-audio/components/project2/GUIDANCE_TW.md`
- P3 介面與時間政策：`rt-audio/components/project3/README_TW.md`
- Release 規格：`rt-audio/release/ahs/SPEC_TW.md`、`rt-audio/release/kcs/SPEC_TW.md`
- 優先權實作：`rt-audio/components/project2/include/rt_audio/project2/realtime.hpp`
- 上層（Quencher）系統接口：[ALGORITHM_INTERFACE_TW.md](ALGORITHM_INTERFACE_TW.md)；REST API：[API_TW.md](API_TW.md)
