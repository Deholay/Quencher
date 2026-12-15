<center> <a href="SPEC.md">ENG</a> / <a href="SPEC_TW.md">zhTW</a> </center>

# KCS release spec (Project 3)

Technical validation, not a contract deliverable. Applies to `release/kcs/`, rt-audio Project 3. Implementation: `include/rt_audio/kcs.hpp`, `registry.cpp`, `kcs-<version>-<commit>/`. Publisher conventions follow [AHS SPEC §2](../ahs/SPEC.md) (version folder, verbatim `upstream/` copy, `PROVENANCE.md` SHA-256), but the API is not shared.

## 0. Hardware and stream spec (before the algorithm)

Sources are marked in three classes: **Contract** = KCS `item3/test_plan_v3_2026-10.md` §4 and row 4 of `item3/definition_table.md` (confirmed in R2 comments; no formal written version); **KCS design** = design/implementation in the KCS repo; **This release** = choices made here in rt-audio.

| Item | Spec | Source | Enforced in code |
|---|---|---|---|
| Device sample rate | 48000 Hz | Contract (the 16 kHz amendment was withdrawn on 2026-10-13) | `prepare()` rejects other values |
| Device block | ≤128 frames (`frames_per_buffer`) | Contract | `prepare()` rejects >128 |
| Worker hop | ≤128 frames (`block_frames`) | This release (same limit as the device block) | `prepare()` rejects >128 |
| Channels | mono | KCS design (processor_io_spec: E_MONO, no automatic downmix) | `prepare()` rejects channels≠1 |
| Data format | float32 | KCS design (48 kHz bridge); Project 3 is float32 natively | — |
| End-to-end latency | Worst of 20 clicks ≤30 ms, measured on a physical loop, bypass and processor reported separately | Contract | **Cannot be guaranteed by code**; must be measured |
| Measurement chain | Wired audio interface, physical line out → line in loopback; device-reported latency does not count as a measurement | Contract / AGENTS.md | — |
| Compute budget per 128 samples | 128/48000 s = 2.667 ms | KCS `bridge48k_timing_prediction_v1.md` | Must be measured separately |

Latency budget (this release, 48 kHz frames). Default hop = callback = **16** (since 2026-12-15; 32 from 2026-11-12, 128 before):

| Stage | hop 16 | hop 32 | hop 64 | hop 128 | Nature |
|---|---:|---:|---:|---:|---|
| Down-sampling FIR group delay | 30 | 30 | 30 | 30 | Algorithm (KCS bridge), fixed |
| f01 core `latency_samples` 256 @16 kHz | 768 | 768 | 768 | 768 | Algorithm (KCS f01), fixed |
| Up-sampling FIR group delay | 30 | 30 | 30 | 30 | Algorithm (KCS bridge), fixed |
| **Algorithm latency `lookahead_frames`** | **828** | **828** | **828** | **828** | Declared to Project 3 |
| hop + worker reserve | 20 | 36 | 68 | 196 | Architecture |
| **`delay_frames` = `minimum_delay_frames(hop, hop)`** | **848 (17.67 ms)** | **864 (18.00 ms)** | **896 (18.67 ms)** | **1024 (21.33 ms)** | Software delay (fixed) |
| ZOOM H4essential round trip, cable loopback (buffers, driver, converters) | 11.96 ms | 12.31 ms | — | — | Measured 2026-12-15 (`loopback_latency`, PHONE/LINE OUT into MIC/LINE IN, 10/10 valid) |
| **End to end on the H4** | **29.63 ms** | 30.31 ms | — | — | Contract ≤30 ms; live fallback at hop 16 not yet measured |

`minimum_delay_frames(hop, cb)`: with B = ⌈(hop+828)/hop⌉·hop (the worker receives input in whole hops), B when the callback divides the hop, otherwise the conservative bound B+cb−1 (fixed 2026-12-15: previously ⌈(hop+algorithm)/cb⌉·cb, which gave the same numbers for v23 but is too small for f01 at hop 128 with callback 32/64). After the hop block holding the last input needed by source block `[s, s+hop)` is captured, the worker has about one callback period (hop 32: 0.667 ms) to finish; if it is late, the engine plays the aligned dry signal (Project 3 contract).

The hop only changes blocking, not the algorithm: outputs at all three hops are sample-identical (`kcs_tests`). The following was measured with v23; not re-measured for f01. Dry-fallback ratio at live pacing (2026-11-12, Apple M5, not isolated, 11 runs per hop, 6 demo mixes totalling 36 s): hop 128 median 0.27% (0–0.56%), 64 median 0.46% (0.01–2.00%), 32 median 0.42% (0.07–1.27%); the ranges overlap, hop 32 may be slightly higher than 128, and without isolation this is inconclusive. It comes mainly from occasional thread-scheduling stalls (up to about 94 ms), not from compute (about 0.2 ms for a block with a trigger).

### 0.1 Local hardware status (checked 2026-11-05, `system_profiler SPAudioDataType`)

MacBook Air (Apple M5): built-in microphone/speakers 48 kHz, AirPods Pro (Bluetooth, input 24 kHz), a car Bluetooth microphone, a Teams virtual device. **No wired audio interface.**

- Built-in speakers + built-in microphone form an acoustic path, not a line loopback, and do not meet the measurement chain.
- Bluetooth input at 24 kHz does not meet 48 kHz; Bluetooth codec latency is not part of the contract measurement chain either.
- Conclusion: this machine can only do functional and equivalence validation; **end-to-end ≤30 ms cannot be verified here**. The "Environment and hardware" table in KCS `test_plan_v3` (interface model, driver, buffers, wiring) is still entirely blank; an interface must be chosen first.

## 1. User interface

```cpp
#include <rt_audio/kcs.hpp>   // CMake target: rt_audio::kcs

namespace p3 = rt_audio::project3;
auto config = rt_audio::kcs::recommended_config();          // 48k, mono, hop=callback 32, lookahead 828, delay 848
auto processor = rt_audio::kcs::make_processor("latest");   // p3::AudioProcessor
auto engine = std::make_unique<p3::Engine>(config);
p3::ProcessingWorker worker(*engine, *processor);
// worker.start() → device.start() … device.stop() → worker.stop() → worker.rethrow_if_failed()
```

| Function | Behaviour |
|---|---|
| `releases()` | Registered releases, oldest to newest |
| `make_processor(name)` | `"latest"` or a `name` from `releases()`; unknown names throw `std::invalid_argument` |
| `recommended_config(name, hop=32)` | A `StreamConfig` meeting §0; hop = callback, delay = `minimum_delay_frames(hop, hop)` |
| `minimum_delay_frames(hop, callback, name)` | Minimum fixed delay for a given hop/callback (1..128); used by `project3_live` when `--delay-frames` is not given |

`prepare()` checks the "Enforced in code" column of §0 and also requires `lookahead_frames ≥` the release's algorithm latency (f01: 828); otherwise it throws `std::invalid_argument`.

### 1.1 Signal semantics

- Each input hop enters the 48 kHz chain on the absolute sample axis (down-sampling FIR → keep 1 of every 3 → f01 core → in-phase zero insertion → up-sampling FIR); output sample n corresponds to source n−828. The processor regroups this into hop-aligned output blocks, and `first_sample` keeps the source index.
- Output bandwidth is limited by the 7 kHz resampling FIR (KCS design), so the timbre differs from the full-band dry fallback when switching at block boundaries.
- **Input discontinuity** (`first_sample` jumps or `InputOverflow`): the whole chain is rebuilt (equivalent to KCS's "one fresh instance per session"); output blocks spanning the gap are not published and the engine plays the dry signal.
- **Non-finite input**: replaced with 0 and counted. KCS `F01Stream48k` enters a terminal FAILED state here; a live stream cannot stop, so this is a difference between this release and KCS (equivalence is unaffected for finite input).
- **Latched core failure** (f01 `Core16k::ok()` false, e.g. an internal non-finite value): the whole chain is rebuilt and the engine plays dry meanwhile. KCS also enters a terminal FAILED state here.
- KCS's 11-second input quota and `finish()` draining are **not** implemented: those are offline-scoring guards and EOS behaviour, and a live stream has no EOS.
- Output queue full: keep one pending block and retry next time; if it fails again, drop it (skipping is allowed; the engine plays the dry signal).

## 2. Publisher spec

| Item | Rule |
|---|---|
| Folder | `release/kcs/kcs-<KCS version>-<first 9 chars of commit>/` |
| `upstream/` | The KCS reference implementation's Python files, byte-for-byte unchanged (SHA-256 in PROVENANCE); reference only, not compiled or run at runtime |
| Port | C++ in `pipeline.hpp` / `pipeline.cpp`; processor adapter in `processor.cpp` |
| Equivalence | `verify_equivalence.py` runs the KCS 48 kHz reference stream (f01: `F01Stream48k`) and the C++ chain on the same input and reports the maximum error, its position and whether the event lists match; tolerances are recorded in PROVENANCE |
| rt-audio-only changes | Recorded in §1.1 of this file and in PROVENANCE, stating which KCS version they diverge from |
| Registration | Append to the `registry.cpp` table; published names must never be renamed |
| Removal | Since 2026-12-15 Quencher keeps only the newest KCS release: `kcs-v23-ce6237c12` was replaced by `kcs-f01-b3af86817`; its source and PROVENANCE remain in git history |
