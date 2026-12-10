<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# rt-audio

C++20。兩個可獨立使用的元件。

| | 架構 | 文件 |
|---|---|---|
| P2 嘯叫抑制 | callback 做 DSP＋背景分析；SPSC 回傳指令 | [P2](components/project2/README_TW.md) |
| P3 按鍵噪音 | 輸入 SPSC → 背景 DSP → 輸出 SPSC；固定延遲＋原音備援 | [P3](components/project3/README_TW.md) |

- P2：AHS 經由 `release/ahs/` 接入。預設為直通（passthrough）。
- P3：KCS 經由 `release/kcs/` 接入（[SPEC](release/kcs/SPEC_TW.md)）。預設為直通。標頭 `rt_audio/project3.hpp`，namespace／target 為 `rt_audio::project3`。模擬 `./build/project3_sim`；即時 `./build/project3_live --processor kcs-latest`。
- `make test` 同時跑兩個元件；`make live` 建置兩個即時程式。
- 主控台／REST API／CLI：已移到 Quencher repo 根目錄（`python3 -m quencher serve`），見 ../README_TW.md。離線 A/B 透過 `notebook/*_bridge`，即時透過 `*_live --stats-interval-ms`。
- 演算法接入規範（執行緒、優先權、運算預算）：../docs/INTEGRATION_SPEC_TW.md。

以下說明 P2。

## 檔案

| 路徑（`components/project2/…`） | 內容 |
|---|---|
| `types.hpp` | 音訊／參數／時間／統計型別 |
| `processor.hpp` `src/processor.cpp` | `RealtimeProcessor`、直通實作 |
| `analysis.hpp` | `AnalysisHandler`、`CommandSink<C>`、`ParameterSink` |
| `engine.hpp` `detail/engine_impl.hpp` `src/engine.cpp` | `AudioCallback`、`Engine<P>`、`CallbackPort`、`DefaultProtocol` |
| `worker.hpp` `detail/worker_impl.hpp` `src/worker.cpp` | `Worker<P>` |
| `detail/spsc_ring.hpp` | lock-free SPSC |
| `backends/portaudio/portaudio_device.cpp` | 可選的裝置 adapter |
| `release/ahs/` | AHS releases、`rt_audio::ahs`、[SPEC](release/ahs/SPEC_TW.md) |
| `apps/` | CLI、模擬器 |

Targets：`rt_audio::project2`、`rt_audio::project2_portaudio`（可選）、`rt_audio::ahs`。舊名稱 `Project2`、`AnalysisWorker` 保留為別名。

## 模型

```mermaid
flowchart LR
    MIC[麥克風] --> CB
    subgraph A["audio thread"]
        CB[callback] -->|③| P[processor]
    end
    P --> OUT[喇叭]
    CB -->|① tap| Q1[(Q1 分析)]
    Q2[(Q2 指令)] -->|② pop| CB
    subgraph W["worker thread"]
        WK[Worker::run] --> H[handler]
    end
    Q1 -->|try_pop| WK
    H -->|try_submit| Q2
```

- 音訊本身不經過 queue；callback 從不等待。
- Callback：Q1 生產者、Q2 消費者。Worker：Q1 消費者、Q2 生產者。每個游標只有一個寫入者 → lock-free。
- Worker 自行輪詢，閒置時睡 200 µs，不由 callback 喚醒。結果最快在下一個 callback 生效。
- Queue 滿 → 丟最新一筆。只用執行緒，不用共享記憶體（SHM）。

## Protocol `P`

| 成員 | |
|---|---|
| `Tap` `Command` | 資料內容，必須可 trivially copy |
| `Processor` `Handler` `Sink` | callback DSP／worker／`CommandSink<Command>` |
| `tap_capacity` `command_capacity` | 2 的次方 |
| `valid(cmd,cfg)` | 提交時檢查 |
| `sequence(cmd)` | ≠0 且嚴格遞增，否則拒收 |
| `deliver(h,tap,sink)` | worker 端 |
| `callback(port,proc,block,missing)` | audio 端：tap＋套用規則 |

`DefaultProtocol` 維持舊行為：DSP 前的原始 tap 直接寫進 slot（`try_write`，只寫 frames×ch）；`ParameterSnapshot`，每個 callback 最多 pop 4 筆，取最新。實作在 `detail/*_impl.hpp`，於 `.cpp` 具現化。

## 建置

```bash
make -j2
make test        # 測試＋project2_sim，不開裝置
make component   # 只建函式庫
```

即時（PortAudio，可選）：

```bash
bash scripts/bootstrap_portaudio.sh
make live
./build/project2_live --help            # 列出 AHS releases
./build/project2_live --list-devices
./build/project2_live --input 0 --output 1 --channels 1 --sample-rate 48000 --frames 128 --seconds 10
./build/project2_live --processor v7-c0291dd1e --gain 0.1 --frames 64 --latency 3
./build/project2_live --processor latest --gain 0.08 --frames 32 --seconds 0   # 執行到 Ctrl-C
./build/loopback_latency --list
./build/loopback_latency --device 0 --frames 32 --in-channel 1               # 經線材或空氣的往返延遲
```

| 選項 | |
|---|---|
| `--processor` | `passthrough`（預設）／`latest`／release 名稱。目前 `latest` = minphase。位元相同版本 = `v7-c0291dd1e` |
| `--gain` | 0..1，預設 0.1（−20 dB，同 AHS） |
| `--latency MS` | 裝置緩衝請求，0<x≤1000；預設 1 ms，由系統調整到裝置最小值（PortAudio 的 `defaultLow*Latency` 大很多：H4essential 往返 26.4 → 13.0 ms @32）；實際值會印出。`project3_live` 預設相同 |
| `--seconds N` | ≤86400；0 = 執行到 Ctrl-C。`project3_live` 相同 |
| `--test-band HZ`、`--test-gain G`、`--test-ramp-s S` | 僅量測用，預設關閉：在 processor 後加帶通（Q 4）與額外增益，強迫嘯叫在 HZ 附近；加上斜坡時，輸入超過 −15 dBFS 達 200 ms 就靜音並印出 `TEST onset_gain=`（嘯叫門檻）。見 `--help` |
| `--worker-priority` | `realtime`（預設）／`normal`。只作用於 worker，從不改 callback。macOS：time-constraint（period = callback；computation ≥50 µs）＋加入輸入裝置的 IO workgroup；Linux：SCHED_FIFO。失敗 → 警告、一般優先權、行為不變。印出為 `Worker priority: workgroup\|time_constraint\|sched_fifo\|none`。`project3_live` 有相同選項（period = hop）。 |
| `--frames` | 1..2048 |

- AHS 需 48000 Hz。直通請用耳機。喇叭＋AHS 是真實回授迴路，請從小音量開始。
- Bootstrap：PortAudio 19.7.0＋SHA-256 驗證 → `build/portaudio`。需要網路、curl、tar、make、cc、`pkg-config`（或 `PORTAUDIO_CFLAGS`／`PORTAUDIO_LIBS`）。Linux 需 host API 開發套件。已在 macOS arm64 驗證。
- 印出的延遲 = 裝置回報值，不等於聲學往返時間，也不能證明端到端 ≤10 ms。往返延遲用 `loopback_latency` 量：輸出 ch 1 送 20 ms chirp，對一個輸入聲道做互相關；選項 `--frames`、`--in-channel`、`--level-dbfs`、`--suggested-ms`。H4essential 在每種 buffer 下的回報值都比實測少 8.04 ms。
- `build/portaudio/.pc` 若殘留舊路徑會讓 `make live` 失敗 → 重跑 bootstrap。

CMake：

```bash
cmake -S . -B build-cmake
cmake --build build-cmake -j2
ctest --test-dir build-cmake --output-on-failure
```

即時：`-DRT_AUDIO_BUILD_LIVE=ON`。本地 PortAudio：`PKG_CONFIG_PATH="$PWD/build/portaudio/lib/pkgconfig"`。

## 介面（Ports）

| 介面 | 執行緒 | 輸入輸出 |
|---|---|---|
| `AudioCallback::process_callback` | 裝置 callback，唯一 | f32 輸入 → f32 輸出＋frames／時間／狀態 |
| `AudioCallback::statistics` | control | relaxed 計數器，非原子快照 |
| `RealtimeProcessor::prepare` | control，啟動前 | 在這裡配置記憶體 |
| `::apply_parameters` | audio，block 開頭 | 完整快照，每 block 最多 1 次 |
| `::process` | audio | 寫滿所有輸出樣本 |
| `AnalysisHandler::prepare` / `on_audio` | worker | 初始化／tap＋sink |
| `CommandSink::try_submit` | 唯一指令生產者 | 非阻塞；false = 拒收或已滿 |
| `PortAudioDevice(AudioCallback&, DeviceSelection)` | control | 裝置＋`suggested_latency` |

- 自訂迴圈：用 `try_read_analysis()`＋`try_submit()`，不用 `Worker`。每條 queue 絕不可有兩個生產者／消費者。UI 須經由 worker。
- f32 interleaved、1–2 聲道、1–2048 frames；暫存空間依 `max_frames` 配置。
- `ProcessBlock` 指標只在該次呼叫有效；輸入輸出須完全分開或完全相同。
- `AnalysisBlock`：前 `frames*ch` 有效，尾端為舊資料；buffer 會重用 → 要保留就複製。
- 用 `first_sample` 判斷丟失缺口。裝置缺口看 `status_flags`＋時間戳。
- null 輸入 → 補零＋`input_missing`。frames 不合法／null 輸出 → 回傳 false，不動 buffer。
- 順序：prepare → worker start → 裝置 start → 裝置 stop → worker stop → 解構。單一 control thread。Worker 只能啟動一次。

`ParameterSnapshot`：完整設定，非差量。`revision` ≠0 且遞增。`notch_count` 0–16。頻率／頻寬為有限值，0<x<Nyquist；`depth_db` 0–120。`bypass` 0/1。`transition_ms` 0–1000。這裡只做傳輸檢查；係數、平滑與 bypass 由 processor 負責。

## 加入演算法

| 型態 | 做法 |
|---|---|
| A 全在 callback | `DefaultProtocol`＋`RealtimeProcessor` |
| B 背景分析，notch 參數夠用 | ＋`AnalysisHandler` |
| C 背景分析，自訂型別 | 自訂 `P` → `Engine<P>`＋`Worker<P>` |

```cpp
rt_audio::StreamConfig config{48000.0, 1, 128};
MyRealtimeProcessor processor;
auto engine = std::make_unique<rt_audio::Project2>(config, processor);
MyAnalysisHandler detector;
rt_audio::AnalysisWorker worker(*engine, detector);
worker.start();
bool ok = engine->process_callback(input, output, frames, timing);  // 裝置 callback
worker.stop();               // 裝置停止後
worker.rethrow_if_failed();
```

`noexcept` 不等於即時安全：不可加鎖／配置記憶體／I/O／等待／無上界迴圈。範例：`apps/project2_sim.cpp`。

## AHS（`release/ahs/`）

```cpp
#include <rt_audio/ahs.hpp>
auto s = rt_audio::ahs::make_session("v7-c0291dd1e", config, 0.1F);
rt_audio::PortAudioDevice device(s->callback());
s->start(); device.start();
device.stop(); s->stop(); s->rethrow_if_failed();
```

| release | 架構 | 放在哪裡 | 與 AHS 比較 |
|---|---|---|---|
| `v7-c0291dd1e` | callback | 整個 AHS 在 processor 內（Speex 48↔16、AFC、偵測、notch、guard）；參考訊號 = 自身輸出 | 位元相同 |
| `v7-split-c0291dd1e` | split | AFC／notch／guard 在 callback；`HowlingDetector` 在 worker。Q1 `Hop` 為 64 樣本 AFC 輸出，Q2 `Detection` ≤8 個候選，全部依序套用 | 不同（晚 1 個 callback），每次執行有差異 |
| `v7-lowlat-c0291dd1e` | callback | 同 v7，pump 用現有樣本驅動引擎（不等 64 樣本）；引擎與重取樣不變 | 不同；開迴路 = v7 平移 2.67 ms |
| `v7-lowlat-fir-c0291dd1e` | callback | lowlat＋線性相位 FIR 48↔16（111/97 taps）取代 Speex Q4；通過 AHS R2 | 不同（演算法變更） |
| `v7-minphase-c0291dd1e` | callback | lowlat-fir 係數轉為最小相位，幅度相同；通過 AHS R2 幅度 | 不同（演算法變更） |
| `v7-minphase-phpr-c0291dd1e` | callback，**實驗性** | minphase＋PHPR 略過主瓣內檢查點（AHS#14 C-A） | 不同（修改偵測器） |
| `v7-minphase-hp100-c0291dd1e` | callback，**實驗性** | minphase＋100 Hz 輸出高通（AHS#14 C-B） | 不同（修改引擎） |
| `v7-minphase-phpr-hp100-c0291dd1e` | callback，**實驗性** | minphase＋C-A＋C-B | 不同（修改） |

- `make_session` 支援全部；`make_processor` 只支援 callback 型（`latest` = 最新的 callback 型）。目前 `latest` = `v7-minphase-c0291dd1e`；實驗性 release 永遠不會是 `latest`。
- 來源 AHS `codex/item2-round45-20261013` @ `c0291dd1e`。`upstream/` 原樣保留，SHA-256 記在 `PROVENANCE.md`。多版本並存：以巨集改 namespace＋Speex `RANDOM_PREFIX`。
- 程式本身的音訊延遲（脈衝、開迴路）：v7 6.67 ms（= Speex 4.0＋等待 64 樣本 2.67）；lowlat 4.00 ms（只有 Speex）；lowlat-fir 2.15 ms（FIR 1.15＋1.00）；minphase **0.27 ms**（脈衝峰值；通帶群延遲 0.11–0.51＋0.11–0.45 ms）。端到端 = 此值＋裝置輸入輸出緩衝。較小的 callback 只減少裝置緩衝。
- 新增 release → [SPEC §2](release/ahs/SPEC_TW.md)。

## 失敗處理

| 狀況 | 結果 |
|---|---|
| Q1 滿（32） | 丟新的一筆，`analysis_dropped++`，音訊正常 |
| Q2 滿（32） | 回傳 false，`commands_dropped++`，可重試 |
| 指令晚到（split：晚於其 hop 2 個以上） | `commands_late++` |
| 不合法或過舊的指令 | 回傳 false，`commands_rejected++` |
| worker 太慢或停止 | callback 維持現有狀態 |
| worker 拋例外 | `failed()`，音訊正常，`rethrow_if_failed()` |
| 裝置 overflow／underflow | 計數，與 queue 丟棄分開 |
| 裝置參數錯誤 | adapter 輸出靜音，`paAbort` |

Queue 不會擴容、不會覆寫、執行中不會重設。Callback：不配置記憶體、不加鎖、不等待。

## 已驗證

- 測試：ring 邊界／回繞／跨執行緒、直通、格式、缺口、參數檢查與合併、worker 生命週期與錯誤。
- 2026-11-03 macOS 26.6 arm64 Apple clang Make：24 項 PASS，`project2_live` 可建置，`notebook/bridge.cpp` 可編譯。
- AHS callback 型 = `LivePipeline` 位元相同（閉迴路、48 萬樣本、frames 32–512＋隨機）。Split：同步模式位元相同；worker 模式晚 1 個 callback、0 丟棄。
- 未驗證：重構後的 CMake（當時沒有 cmake）、sanitizer（主機探測失敗）、實際端到端延遲、實際房間。AirPods：0 xrun，裝置回報約 525 ms（藍牙）。
- 測試不等於最壞執行時間（WCET）或端到端延遲證明。

參考：[PA callback](https://portaudio.com/docs/v19-doxydocs/writing_a_callback.html)、[PA API](https://portaudio.com/docs/v19-doxydocs/portaudio_8h.html)。
