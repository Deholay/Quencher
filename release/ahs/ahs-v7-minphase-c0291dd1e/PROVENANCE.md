# AHS release v7-minphase-c0291dd1e

技術驗證，非合約交付。

- 來源：與 `ahs-v7-c0291dd1e` 相同（`harryliao0615/AHS`，分支 `codex/item2-round45-20261013`，commit `c0291dd1e2051d7934563bbc31daa36bbc044fb4`），共用其 `upstream/`，upstream 檔案未修改。
- 架構：`callback`。**算法變更（只在 rt-audio）**：重取樣器的相位。
  - 以 `v7-lowlat-fir-c0291dd1e` 為基礎，pipeline 程式碼共用 `../ahs-v7-lowlat-fir-c0291dd1e/fir_pipeline.hpp`（以係數為模板參數）；唯一差別是 `fir_coeffs.hpp`。
  - 降取樣 111 tap、升取樣 97 tap 的 FIR 換成**最小相位**版本：從 lowlat-fir 的同一組線性相位設計（`design_fir.py` 重新產生的係數與 lowlat-fir 已提交的 `fir_coeffs.hpp` 逐值相同）出發，`minimum_phase(h * h, homomorphic)` 取得振幅相同的最小相位濾波器，重設 DC 增益後轉 float32。麥克風與參考訊號用同一種降取樣器。
  - AFC、偵測器、陷波、guard 與組態（`LivePipeline::config()`）不變；mono 混音、非有限值處理、靜音參考 priming、呼叫順序沿用 upstream。
- 檔案：`design_fir.py`（設計＋R2 驗證，產生 `fir_coeffs.hpp`；重用 lowlat-fir 的設計與 `check()`）、`fir_coeffs.hpp`（float 係數）、`minphase.cpp`（工廠函式）。
- R2 準則（AHS `docs/windows_a_resampler_revision2_for_review.md` @ c0291dd1e）的**振幅**指標，以 float 係數計算，FFT 網格 2^19：

| 項目 | 本版 | lowlat-fir | 門檻 |
|---|---|---|---|
| 通帶 0–6500 Hz 偏差（降／升） | 0.067／0.071 dB | 0.067／0.071 dB | ≤0.10 dB |
| 降取樣阻帶 8000–24000 Hz | 77.6 dB | 77.6 dB | ≥70 dB |
| 升取樣阻帶 8200–24000 Hz | 77.1 dB | 77.1 dB | ≥70 dB |
| 升取樣 8000／8100 Hz（過渡區，只報告） | 42.3／53.8 dB | 42.3／53.8 dB | — |
| 串接 48→16→48 鏡像 8000–24000 Hz（1 Hz 網格） | 77.3 dB | 77.3 dB | ≥70 dB |
| DC 偏差（降／升） | 7.1e-9／3.5e-10 | 1.6e-8／1.7e-8 | ≤1e-4 |

- **通帶群延遲**（0–6500 Hz；線性相位時是常數，最小相位時隨頻率變化）：

| | 最小 | 1 kHz | 最大 | lowlat-fir（常數） |
|---|---|---|---|---|
| 降取樣 | 0.114 ms | 0.121 ms | 0.509 ms | 1.146 ms |
| 升取樣 | 0.109 ms | 0.111 ms | 0.450 ms | 1.000 ms |

  R2 的「每方向延遲 ≤2.1 ms」以通帶群延遲最大值判定：0.509／0.450 ms，通過。R2 原文是否另有線性相位要求：**未核對**。

- 實作驗證（Apple M5／Apple clang，合成輸入）：
  - 無回授時整條鏈的脈衝響應 = numpy 用設計係數串接的結果，最大誤差 6.6e-9；鏈通帶 20–6500 Hz −0.066～+0.069 dB。
  - 程式碼音訊延遲（脈衝峰值，`ahs_bridge latency`）：frames 32／64／128 皆 **13 樣本 = 0.271 ms**（lowlat-fir 103 樣本 = 2.146 ms）。最小相位濾波器的峰值位置不等於各頻率的群延遲；各頻率的延遲見上表。
  - 舊版本不變：`v7`、`v7-lowlat`、`v7-lowlat-fir` 在無回授、迴路增益 <1、嘯叫三種情況（frames 32、128）的輸出，與加入本版前逐位元組相同（SHA-256 比對）。
  - `make test`、CMake 建置與 `ctest` 全過，無警告。
- 未做：R2 的逐頻串接 cos/sin 穩態投影交叉驗證、引擎新增 7800–8000 Hz 成分的影像分析、通帶相位非線性對聽感的評估、MSG／540 矩陣、實機。與 AHS 不逐位元組相同。
