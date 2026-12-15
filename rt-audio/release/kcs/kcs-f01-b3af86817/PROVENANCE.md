# kcs-f01-b3af86817

技術驗證，非合約交付。

| 項目 | 值 |
|---|---|
| 來源 repo | https://github.com/harryliao0615/KCS（本機 `../KCS`） |
| 分支 | `codex/item3-f01-propagation-20261211` |
| commit | `b3af868170340f5869bf5471e35a064654fd50f5`（「封存 f01 核心與即時路徑合成驗證及兩軸自審」） |
| KCS 版本 | f01：`SpectralCap`（STFT 256／hop 64、中位數比值偵測、固定壓 20 幀、`latency_samples`＝256 @16 kHz）；Python 參考 commit `6c517b5a6d77fa07c8b4e71288b67dfdab7aca3b` |
| 48 kHz 傳輸 | KCS `F01Stream48k`＝`V23Stream48k` 的 FIR／相位（與 v23 release 相同的 61 tap Kaiser FIR、全域相位） |
| 接入日期 | 2026-12-15 |
| 取代 | `kcs-v23-ce6237c12`（已移除，見 git 歷史） |
| 授權 | KCS README：程式碼授權**尚未指定**，視為保留所有權利；本 release 僅供內部技術驗證，散布前須取得授權 |

## upstream/（逐位元組，`git -C ../KCS show b3af8681…:<path>` 取得）

`verify_equivalence.py` 每次執行時重新比對 commit。

### `upstream/cpp/`：KCS 的 C++ 16 kHz 核心，**直接編譯**

來源：`item3/cpp/kcs-f01-6c517b5a6/`。與 Harry 轉交的 `kcs-f01-cpp-b3af86817` 包逐位元組相同。

| 檔案 | SHA-256 | 用途 |
|---|---|---|
| `core.hpp` | `e5dde1074c7e2b00ed5951aa59ef82aeb1b7f7a05ec069e457eb62a4fefaae4f` | `kcs_f01::Core16k` |
| `core.cpp` | `9dd2062fd15997757877c3f1f32ff57a78d9902acaa4f60cc2d30dfb5eaf8ea1` | 同上；`-std=c++20 -O2`，不開 fast-math |
| `equiv_main.cpp` | `cd5c15b636149050ac80e72a4ded118d9fb11d65ecaa39d903331eada665eab4` | KCS 的 16 kHz 核心對照程式，參考用，不編譯 |
| `PROVENANCE.md` | `fafd168e48d2b3c0d618a375f7250f2d7bc885bf644520525ddb85669dbb65ab` | KCS 端來源對照 |

KCS 端已驗證 C++ 核心對 Python f01：事件、動作、全部 counters 相同，最大誤差 9.99e-16（KCS `item3/f01_propagation_review_20261211/evidence/REVIEW.md`；Codex 自核，非 Claude 簽收）。

### `upstream/scripts/`：Python 參考，不編譯、不在 runtime 執行

`item3_f01_stream.F01Stream48k` 的完整 import 閉包。

| 檔案 | SHA-256 | 為什麼需要 |
|---|---|---|
| `item3_v25x5_f01.py` | `433aa30574b7848275b0255faf3ff85e2926a3c0fafde089ffe4ad35d6508551` | f01 核心（KCS 凍結來源） |
| `item3_v25x4_eos.py` | `c9c88a33b232558d1c7a890fa2aa645f3f7b21027ec9acb56524027581f27235` | f01 的父類別（KCS 凍結來源） |
| `item3_v25x2_mask.py` | `b15a3cef854720e6da77c38f80c9c7231de328dad0429740f1a906941a19f27d` | 同上（KCS 凍結來源） |
| `item3_f01_stream.py` | `93987d110653b39e93babfae4f471542d6a3e0152bfb18c1fa1e69052e481f66` | 對照對象：`F01Stream48k` |
| `item3_e01_stream.py` | `02fe8b4715bb5e1cfbebc50742c2c3fb153165c343f53b6bdc081cdbcf36f48e` | `F01Stream48k` 的父類別 |
| `item3_v23_stream.py` | `2a3f5d2af0320f7be35057ddf119022e80b05725bf2fc440b19b9885807e6d47` | 48 kHz 傳輸：`V23Stream48k._through/_expand` |
| `item3_rt_host.py` | `d09576a89bfa73618047b85accf1c3fbc67bb52913584343f0b9041061af2c2a` | `CausalFIR`、`rate_taps()` |
| `item3_transient_v23.py` | `670fd51360a4e315f5664fa35025c759fff1cdc3f977e90fd7e038f966998c31` | 只為讓 import 成立 |
| `item3_transient.py` | `2fdc5079e1d977030be775876feaab17d98ac3a4c6cfa3c81a3cbb431e722e1c` | 同上 |
| `item3_transient_v17.py` | `9711a0366d2e2a23ae11694c38cfc19dfd1bb54d8fdff5cce24a3f164d9c0ead` | 同上 |
| `item3_rt.py` | `65395d90ce63eb9a26a6919983a6f65f762b76c3c85d0e89210459f2f7f2faf7` | 同上 |
| `item3_hpss.py` | `4fe2753bfc007ee3b02d47fe9d16f60f234f17f7b256f2825d84174b53b3a301` | 同上 |
| `item3_latency_probe.py` | `6e2a6262fdb44757ad03d5aa8c30c826e4817aaf4d0a0ea03b77a4a79c02c478` | 同上 |
| `item3_v17_latency_probe.py` | `5ae12b6d64bfe6353667b6458ad68a43ecdc88cf3650c38419b8312c857fd46d` | 同上 |

KCS 檔案在 KCS 端零改動；這裡只有複本。

## rt-audio 寫的部分

| 檔案 | 對應 KCS | 備註 |
|---|---|---|
| `pipeline.hpp/.cpp` `Pipeline48k` | `V23Stream48k._through/_expand`＋`CausalFIR`＋`rate_taps()` | 與 v23 release 的 `Pipeline48k` 同一份 FIR／相位程式，核心換成 `kcs_f01::Core16k`；延遲 30＋3×256＋30＝**828** frames |
| `processor.cpp` | 無（rt-audio 轉接） | Project 3 `AudioProcessor`，見 SPEC §1.1 |
| `equiv_main.cpp`、`verify_equivalence.py` | `F01Stream48k.process_block` | 48 kHz 整條鏈的對照 |

**未接**（刻意）：`finish()`／`begin_flush()` 排空與 EOS、尾段配額、`episodes`／`actions` 完整紀錄（只保留最後一筆供對照）、Python 例外型別。

## 只在 rt-audio 的行為（分歧自 KCS f01 `F01Stream48k`）

1. 非有限輸入換成 0（KCS：`E_NONFINITE`，串流進入終止 FAILED）。
2. 核心鎖存失敗（`ok()` 為 false）→ 整條鏈重建，期間 engine 播原音（KCS：終止 FAILED）。
3. 輸入缺口或 `InputOverflow` → 整條鏈重建（KCS：一個 session 一個 fresh instance）。
4. 無 `finish()`、無尾段配額（即時串流無 EOS）。

有限、連續輸入時 1–4 都不改變輸出。

## 等價驗證

`python3 -I release/kcs/kcs-f01-b3af86817/verify_equivalence.py`（rt-audio 根目錄，先 `make all`）；結果 `equivalence_results.json`。

環境：Local Mac，macOS 26.6 arm64，Apple M5，Apple clang 17.0.0（`-O2`，C++20），Python 3.13.0，NumPy 2.4.3。輸入：沿用 v23 release 的**合成訊號**（諧波音＋衰減雜訊 click、強 click、靜音＋click、白雜訊、削波），各 6 s @48 kHz，Python 端以 128 點 block 呼叫 `process_block`；不是 KCS 素材，不代表品質。

| 訊號 | 最大 \|誤差\|（float32 輸出） | 不同樣本數 / 288000 | episode Py/C++ | episode 與 counters |
|---|---:|---:|---:|---|
| tone_clicks_seed0 | 0 | 0 | 61/61 | 相同 |
| tone_clicks_seed1 | 0 | 0 | 67/67 | 相同 |
| tone_clicks_seed2 | 0 | 0 | 56/56 | 相同 |
| tone_clicks_seed3 | 0 | 0 | 44/44 | 相同 |
| tone_strong_clicks | 0 | 0 | 66/66 | 相同 |
| tone_very_strong_clicks | 0 | 0 | 65/65 | 相同 |
| silence_clicks | 4.865e-17 | 12586 | 0/0 | 相同 |
| noise | 2.274e-13 | 1 | 0/0 | 相同 |
| loud_clipped | 0 | 0 | 65/65 | 相同 |

容許值：episode（start、end）與全部 counters 必須完全相同；輸出不要求逐位元相同。`silence_clicks` 無 episode：靜音段讓歷史功率為 0，f01 不觸發（KCS 設計）。

## 延遲（48 kHz frames）

演算法 828（17.25 ms）。hop＝callback 32 時固定延遲 864（18.00 ms）；64 → 896（18.67 ms）；128 → 1024（21.33 ms）。H4 往返 13.02 ms＋18.00 ms ≈ 31.0 ms，**超過合約 30 ms**；需較低延遲介面或縮短核心。尚未實機量測。
