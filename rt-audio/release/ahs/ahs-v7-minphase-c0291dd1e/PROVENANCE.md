# AHS release v7-minphase-c0291dd1e

技術驗證，非合約交付。

- 來源：與 `ahs-v7-c0291dd1e` 相同（`harryliao0615/AHS`，分支 `codex/item2-round45-20261013`，commit `c0291dd1e2051d7934563bbc31daa36bbc044fb4`），upstream 檔案未修改。原本與 `ahs-v7-c0291dd1e` 共用其 `upstream/`；2026-12-10 舊版本移除後，`upstream/` 搬進本資料夾（內容不變，SHA-256 見文末）。
- 架構：`callback`。**算法變更（只在 rt-audio）**：重取樣器的相位。
  - 以 `v7-lowlat-fir-c0291dd1e` 為基礎，pipeline 程式碼在 `fir_pipeline.hpp`（原屬 lowlat-fir，以係數為模板參數）；唯一差別是 `fir_coeffs.hpp`。
  - 降取樣 111 tap、升取樣 97 tap 的 FIR 換成**最小相位**版本：從 lowlat-fir 的同一組線性相位設計（`design_fir.py` 重新產生的係數與 lowlat-fir 已提交的 `fir_coeffs.hpp` 逐值相同）出發，`minimum_phase(h * h, homomorphic)` 取得振幅相同的最小相位濾波器，重設 DC 增益後轉 float32。麥克風與參考訊號用同一種降取樣器。
  - AFC、偵測器、陷波、guard 與組態（`LivePipeline::config()`）不變；mono 混音、非有限值處理、靜音參考 priming、呼叫順序沿用 upstream。
- 檔案：`design_fir.py`（設計＋R2 驗證，產生 `fir_coeffs.hpp`；重用 `linear_design.py`——lowlat-fir 的線性相位設計與 `check()`）、`fir_coeffs.hpp`（float 係數）、`minphase.cpp`（工廠函式）。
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
- **嚴格增益掃描**（2026-12-03，Local Mac、電池供電；`notebook/ahs_rt.py` 的 `max_stable_gain(..., "strict")`：迴路增益 −20 dB → g @4 s、硬削波喇叭、步階後任一 250 ms > −12 dBFS 即不穩定；g 從 −6 dB 起 1 dB 線性掃描；來源 AHS `testdata/speech_female.wav` 前 12 s；路徑 `make_path(seed)`）。表中為「比 passthrough 多出的穩定增益」（dB）：

| seed | passthrough 最大穩定增益 | lowlat-fir | minphase | minphase − lowlat-fir |
|---|---|---|---|---|
| 1 | +2 | +3 | +2 | −1 |
| 2 | 0 | +7 | +7 | 0 |
| 3 | +2 | +2 | +4 | +2 |
| 4 | +1 | +2 | +2 | 0 |
| 5 | +1 | −1 | +3 | +4 |
| 6 | 0 | +3 | +2 | −1 |
| 平均 | | +2.67 | +3.33 | |

  - 逐路徑：較好 2／相同 2／較差 2，差距 −1～+4 dB。**無系統性差異，不宣稱改善**；平均 +0.67 dB 由 seed 5 單一路徑主導。
  - lowlat-fir 本輪結果與 `notebook/ahs_rt.ipynb` 先前記錄的逐路徑數字相同（+3／+7／+2／+2／−1／+3），掃描可重現。
  - 假說（未驗證）：延遲變短使迴路相位條件 ∠G(ω)+ωD = 2πn 對應的頻率改變，哪一條路徑變好或變差取決於路徑本身，和 AHS v6 矩陣「只改迴路延遲，結果大幅變動」的觀察一致。
- 未做：R2 的逐頻串接 cos/sin 穩態投影交叉驗證、引擎新增 7800–8000 Hz 成分的影像分析、通帶相位非線性對聽感的評估、MSG／540 矩陣、實機。與 AHS 不逐位元組相同。

## upstream（原 `ahs-v7-c0291dd1e/PROVENANCE.md`）

- 來源：`harryliao0615/AHS`，分支 `codex/item2-round45-20261013`，commit `c0291dd1e2051d7934563bbc31daa36bbc044fb4`（2026-11-02）
- 組態：AHS `apps/live_pipeline.h` 的 `LivePipeline::config()`：AFC + 陷波 + guard、16 kHz、block 64、頻移關閉、growth PAPR 15 dB；Speex Q4 48↔16 kHz
- `upstream/` 內檔案與來源 commit 逐位元組相同，未修改。轉接層（`fir_pipeline.hpp`）用巨集把 `ahs`／`ahs_live` 命名空間改名，編譯時加 Speex 符號前綴。Speex `resample.c` 仍編進函式庫，給 `notebook/ahs_bridge` 的 upstream 對照用。
- 授權：`src/ahs/`、`apps/` 為 AHS 自有程式；`third_party/speexdsp/` 為 BSD-3-Clause（見 `COPYING`、`provenance.json`）。

## upstream 檔案 SHA-256

```
8b62e29f9c973d86a340f3a2b9155fd38163cc8973d6f91fa45c8ceac383d150  apps/fixed_resampler.h
fa8f14c6630b89558d93502501ea6fdc4113bb3afbfc84c0cc98b25b907d0373  apps/live_pipeline.h
a5557b890faa10c194debf30ae032db47f03fba78c52b0d645d35b19ebbafac7  apps/render_reference.h
b91c7b3107a4358046b548364ebe353d48cf6e7359ed00be59d26d78a4127c58  src/ahs/afc.h
8f0d2845cb5ef68d257333afb293546cfa479267c13448f1f33ff3d15511d84c  src/ahs/afc_gate.h
879fb306e45c09cfc5646fa4d7316b2b4c3db69580c7f550253bc57da8314e81  src/ahs/biquad.h
f71998f50a7d8d4b2ef6d091611f41e235da4b101bc98a7cf673677204e4e9ed  src/ahs/detector.h
47f6e4e87198281058f8871c5c0d85dd0822ca44af12b4c9db68ce6651582c7c  src/ahs/engine.h
ad5c1ac1bf778060095fd2bc2b6343b031a6ec5135658ca7d0ffc40c3a5ce73e  src/ahs/fft.h
76ffc4a2371c71deddfa2ca4dd95c1091f0fbfb222946f438fa8ca5e4af0551b  src/ahs/freq_shift.h
a7a0af495239caaea073a53a0316211b6ba5d14e6800cd197c7ed09039c2b2ea  src/ahs/notch_bank.h
bb154b905da6447043ce0de76116fa5fd54a622e6c8cd1c3ed4c930071e3ce63  src/ahs/pbfd_kalman.h
2654a4264b2bfe298dedc508748d140111840c315cc8eb646a3a68c13fa75b01  third_party/speexdsp/COPYING
102f6a14a95f8ae0bcfc69270f3a9e3fbba08b63bba688ca524f71e3faa48c23  third_party/speexdsp/arch.h
d6c14298b723eb50fba388511971726dadf7e8faf685c152c8c01c3f42c25107  third_party/speexdsp/provenance.json
c4ec3bc71fc4414d7ebd62fc745290c7b5b06b149a05dd70cf72553bc57c8c76  third_party/speexdsp/resample.c
7e439ec0dd30c32216b3ced17135f8992e5aaf53389d3f5996a7d900c453e65f  third_party/speexdsp/speex_resampler.h
```
