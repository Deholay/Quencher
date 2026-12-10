# 低頻修正實驗（EXPERIMENTAL，rt-audio 端，尚未成為 AHS commit）

三個實驗 release 共用這個資料夾：

| release | 修正 |
|---|---|
| `v7-minphase-phpr-c0291dd1e` | C-A：PHPR 跳過 Hann 主瓣內的檢查點 |
| `v7-minphase-hp100-c0291dd1e` | C-B：輸出端 100 Hz 二階 Butterworth 高通 |
| `v7-minphase-phpr-hp100-c0291dd1e` | C-A＋C-B |

- **依據**：AHS `docs/item2_lowfreq_detector_prereg_20261204`（harryliao0615/AHS#14），目前仍在審查。這三個 release 是在 rt-audio 端先試做，**不是 AHS 核准的實作**，結果也**不是** AHS#14 的 E1／E2 判定。
- **基礎**：`v7-minphase-c0291dd1e`，包括最小相位 FIR、pump 方式和呼叫順序。只改了 AHS 引擎的兩個標頭：
  - `src/ahs/detector.h`、`src/ahs/engine.h` 是 upstream `c0291dd1e` 的複製，再套上 `lowfreq.patch`。
  - 其他 upstream 檔案直接使用 `ahs-v7-c0291dd1e/upstream/` 裡未修改的版本。
- **新增設定**：兩個設定的預設值都是關閉，也就是和 upstream 相同。
  - `DetectorConfig::phpr_skip_main_lobe`：跳過 |k·m − k| < 2 bin 的 PHPR 檢查點。
  - `EngineConfig::output_highpass`：在 guard 之後、shift 之前，加 RBJ 高通，Q = 1/√2，fc = `detector.min_freq_hz`（100 Hz）。
- **命名空間**：`rt_audio_ahs_v7_lowfreq_c0291dd1e`、`rt_audio_ahs_live_v7_lowfreq_c0291dd1e`、`rt_audio::ahs::v7_lowfreq_fir_pipeline`，和未修改的 release 連在同一個執行檔裡也不會違反 ODR。Speex 符號共用 v7 的那份。
- **registry**：標記為 `experimental`，**永遠不會被選為 `latest`**。
- **SHA-256**：
  - 原始 `detector.h`：`f71998f50a7d8d4b2ef6d091611f41e235da4b101bc98a7cf673677204e4e9ed`
  - 原始 `engine.h`：`47f6e4e87198281058f8871c5c0d85dd0822ca44af12b4c9db68ce6651582c7c`
  - 修改後 `detector.h`：`d28bc27d509a9b251d1e4e02f7d0d4f8fe49b832bbd292144b5c435d36dbe6b8`
  - 修改後 `engine.h`：`40f2d4f51215d3cfca3ecba41f3bdc6ff9b95a3cbe4c8b503f433b08429e2e8e`

## 驗證

測試環境：2026-12-04，Local Mac，macOS 26.6，Apple clang 17，arm64。

- **建置**：`make`、`make test`、CMake 全部通過，沒有警告。
- **舊版本不變**：passthrough、v7、v7-lowlat-fir、v7-minphase 在 6 種來源（路徑 seed 1、+6 dB）下的輸出，和加入這三個 release 之前逐位元相同（24／24）。
- **C-A 純音測試**：用 AHS#14 的 `tone_probe.cpp`，打開 `phpr_skip_main_lobe`，標頭用本資料夾的版本。
  - 90–160 Hz 的成長純音，原本完全偵測不到，改後都在 **208 ms** 內被偵測到；削波的版本結果相同。
  - 70 Hz 仍然偵測不到。PHPR 已經通過，但頻率穩定度不通過：`freq_dev` 是 27.5 Hz，門檻是 6 Hz。
  - ≥190 Hz 的偵測時間和原本相同。
- **閉迴路測試**：`ahs_bridge loop`，迴路增益 −20 → +6 dB @ 4 s，6 種來源 × `make_path` seed 1–6，共 36 個案例。統計步階後 250 ms 窗超過 −12 dBFS 的次數：

| release | 超標窗合計 | 有超標的案例 | 其中主頻 <190 Hz 的超標窗 |
|---|---|---|---|
| v7 | 132 | 25／36 | 75 |
| v7-lowlat-fir | 52 | 17／36 | 33 |
| v7-minphase | 105 | 18／36 | 52 |
| + C-A（phpr） | 86 | 17／36 | 49 |
| + C-B（hp100） | 60 | 20／36 | **0** |
| + C-A＋C-B | 55 | 19／36 | **0** |

  - C-B 讓所有 <190 Hz 的超標窗都歸零，例如 speech_female seed 1 從 30 個降到 0 個。但有些案例反而變差，例如 seed 5 speech_female 從 0 變 5、seed 6 speech_female 從 0 變 6，出事的窗主頻都在 190 Hz 以上。
  - **假說（未驗證）**：高通在 100–200 Hz 有 0.7–2.3 ms 的群延遲，改變了迴路相位，讓嘯叫移到別的頻率。
  - C-A 在閉迴路裡效果很小。這組測試的低頻嘯叫大多在 67 Hz 附近：
    - 頻率低於 `min_freq_hz` 的設計範圍。
    - 頻率穩定度判準也不通過。
- **未做**：AHS 540 矩陣（AHS#14 的 E2）、誤觸發案例、聽感評估、實機。
