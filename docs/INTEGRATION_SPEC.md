<center> <a href="INTEGRATION_SPEC.md">ENG</a> / <a href="INTEGRATION_SPEC_TW.md">zhTW</a> </center>

# Algorithm integration spec (rt-audio)

Version 1.0 · 2026-12-10 · Applies to `rt-audio/` (P2 howling suppression, P3 key-click suppression)

This document defines how algorithms plug into the rt-audio real-time system: which work runs on which thread, what is allowed and forbidden there, how thread priorities are set, and what evidence a delivery must include. Terms: **must** = a violation is not accepted; **should** = exceptions need a written justification; **may** = optional.

## 1. Responsibility split

| Item | System (rt-audio + Quencher) | Algorithm |
|---|---|---|
| Opening/closing audio devices, firing callbacks, negotiating sample rate / block size | ✓ | |
| Creating threads, start/stop order, priority settings | ✓ | |
| SPSC queues, data transport, timestamps, drop and fallback policy | ✓ | |
| Statistics counters, web UI / API / CLI | ✓ | |
| Signal-processing correctness and audio-quality metrics | | ✓ |
| Following the thread rules and compute budgets of sections 3–5 | | ✓ |
| Declaring latency (`lookahead_frames`, group delay) and providing measurements | | ✓ |
| Packaging per the release spec (version folder, verbatim `upstream/`, `PROVENANCE.md`) | | ✓ |

Rule of judgement: the system guarantees "callbacks on time, data delivered per spec, a fallback when the algorithm is late"; the algorithm guarantees "it finishes within its assigned thread and budget, and outputs only through the defined interfaces". Clicks, dropouts or latency caused by an algorithm breaking section 3 are not system defects.

## 2. Thread model

A live run has exactly three kinds of threads:

| Thread | Created by | Priority | Purpose |
|---|---|---|---|
| **Audio callback** (device IO thread) | OS audio API (Core Audio / ALSA via PortAudio) | Set by the audio API; the system does not change it | Move audio, run in-callback DSP |
| **Worker** (one per engine) | `Worker<P>` (P2) / `ProcessingWorker` (P3) | Real-time by default (section 6) | Analysis (P2) or all processing (P3) |
| **Control** | Main program | Normal | `prepare`, start/stop, read statistics, talk to Quencher |

Quencher's Python process (API, web UI, CLI) talks to the engines only through child processes and standard output. It is never on the audio path and always runs at normal priority.

**Algorithms must not create their own threads or thread pools, nor change any thread's priority.** If parallel compute is needed, request it from the system, which allocates it centrally.

## 3. What each thread may do

### 3.1 Audio callback (strictest)

**Must**:
- Finish within each call and write every output sample.
- Bounded time: worst-case compute ≤ **25%** of the callback period (0.67 ms at 48 kHz, 128 frames).

**Forbidden** (`noexcept` does not mean real-time safe):
- Allocating or freeing memory (`new` / `malloc` / `std::vector` growth / `std::string` / capturing `std::function`).
- Locking or waiting: mutex, condition variable, semaphore, `join`, `sleep`, spin-waiting on another thread.
- File, terminal or network I/O; logging.
- System calls (most syscalls other than reading the clock), throwing exceptions, unbounded loops, dynamic loading.
- Code paths whose cost changes greatly with the input (e.g. running an FFT only when an event is detected), unless that worst case still fits the budget.

### 3.2 Worker

**May**: heavier compute (FFT, detection, inference, repair) and accumulate context.

**Must**:
- Never block the callback: output only through the system's sinks/queues; on failure decide to retry or drop, never wait.
- Average processing time ≤ **50%** of the hop period, worst case ≤ 1 hop period (matching the scheduling parameters in section 6).
- No memory allocation and no I/O (same reason as the callback: the worker is real-time scheduled, and a page fault or I/O stall makes a whole run of blocks late). Allocate all buffers in `prepare()`.

### 3.3 Control (`prepare()`)

Called once before start, on a non-real-time thread. All memory, models, tables and filter state **must** be allocated here. I/O and file loading are allowed.

## 4. Where the work goes

### 4.1 P2 howling suppression: "DSP in the callback, analysis in the worker"

```
mic → callback: processor.process() → speaker
         │ ① tap (audio copy)        ▲ ② params/commands (≤ 4 read per block, newest wins)
         ▼                           │
       Q1 (32) ──► worker: handler.on_audio() ──► Q2 (32)
```

| Work | Runs in | Interface |
|---|---|---|
| Filtering (notch, IIR, AFC filter), gain, smoothing, bypass, output limiting | callback | `RealtimeProcessor::process()` |
| Applying new parameters (coefficient switch, interpolation) | callback, at block start | `RealtimeProcessor::apply_parameters()` |
| Howling detection, spectral analysis, peak tracking, decisions | worker | `AnalysisHandler::on_audio()` → `ParameterSink::try_submit_parameters()` |
| Custom command types (not notch parameters) | custom Protocol `P` | `Engine<P>` + `Worker<P>` |

Choosing a shape:

| Shape | When | How |
|---|---|---|
| A all in callback | Total compute fits the 3.1 budget | `DefaultProtocol` + `RealtimeProcessor` (e.g. the `v7-*` callback releases) |
| B background analysis + notch params | Detection is too heavy; results fit notch parameters | A + `AnalysisHandler` |
| C background analysis + custom commands | Needs its own result types | Custom `P` (e.g. `v7-split`) |

Rules: worker results take effect at the **next** callback at the earliest; parameters are full snapshots (not deltas) with a strictly increasing `revision`; stale or malformed commands are rejected and counted.

### 4.2 P3 key-click: "everything in the worker; the callback only moves data and falls back"

```
mic → callback input stage → input SPSC (32) → worker: processor.on_audio() → output SPSC (32)
              │                                                          │
              └──── dry audio, fixed delay ────► callback output stage (plays the result for that position if present, else dry)
```

| Work | Runs in | Interface |
|---|---|---|
| All algorithm compute (STFT, classification, masking, AR repair, ISTFT, resampling) | worker | `AudioProcessor::on_audio(block, sink)` |
| Initialising models and windows | control | `AudioProcessor::prepare(config)` |
| Playback timing, dry fallback, delay alignment | callback (system) | Algorithms must not interfere |

Rules (details in `rt-audio/components/project3/README.md`):
- Output `first_sample` points at the original input position and must **not** add lookahead or delay.
- Every block has `frames == block_frames`, starts on a hop multiple, increases without overlap; blocks without a result may be skipped.
- Declare `lookahead_frames`; the system sets a fixed delay with `delay_frames ≥ block_frames + lookahead_frames`.
- Results later than the playback deadline are discarded and the dry signal plays (counted in `fallback_frames`). **This is not an error, but it must stay a small fraction within budget** (section 7).

## 5. Data and time contract

| Item | Spec |
|---|---|
| Format | float32 interleaved; P3 KCS is mono only |
| Sample rate | 48000 Hz (contract); algorithms may resample internally, and the latency must be included in the declaration |
| Block | Device callback 1–2048 frames; **KCS ≤ 128**; P3 default hop = callback = 32 |
| Time | Every block carries `first_sample` (sample index); device discontinuities are flagged by `status_flags` / `input_missing`, and the algorithm must handle gaps itself |
| Buffer lifetime | Block pointers are valid only during the call; copy anything you keep |
| Queues | Capacity 32, single producer / single consumer; when full the newest item is dropped and counted; no growth |

## 6. Priority design (system defaults)

| Thread | Default | macOS | Linux | On failure |
|---|---|---|---|---|
| Audio callback | Unchanged | Core Audio IO thread (system real-time) | ALSA / JACK thread | — |
| Worker | `realtime` | `THREAD_TIME_CONSTRAINT_POLICY`: period = P2 callback period / P3 hop period; computation = max(period × 50%, 50 µs); constraint = period; preemptible. Also joins the device's **IO workgroup** so it is scheduled together with the IO thread | `SCHED_FIFO`, priority 70 (clamped to the system range) | Prints a warning and continues at normal priority with the same behaviour |
| Control / Quencher | Normal | — | — | — |

- `--worker-priority normal` turns it off for debugging or comparison. The level obtained is printed: `Worker priority: workgroup | time_constraint | sched_fifo | none`.
- Linux needs `CAP_SYS_NICE` or an `rtprio` entry in `/etc/security/limits.conf`, otherwise it falls back to `none`.
- When idle the worker sleeps 200 µs and polls; the callback does not wake it (waking is a system call the callback must not make).
- **Why computation = 50%**: the scheduler keeps half of each period for other real-time work. An algorithm that needs more than 50% is not viable at the current block size: increase the hop (trading latency) or reduce compute, rather than asking for higher priority.

## 7. Acceptance (must accompany every algorithm delivery)

| # | Item | Method | Criterion |
|---|---|---|---|
| 1 | Real-time safety | Review of callback/worker paths; `make test` | No allocation, locks or I/O; tests pass |
| 2 | Callback compute time | Per-callback timing `_cb_us` from the offline bridges (`ahs_bridge loop` / `kcs_bridge run`); the web offline A/B shows P2 `callback p99 µs` | p99 ≤ 25% of the period, max ≤ 50% |
| 3 | Worker compute time | Bridge `stages` mode (per-block mean / p99 / max per stage) | Mean ≤ 50% of the hop, max ≤ hop |
| 4 | Live fallback ratio (P3) | `project3_live` stats `fallback_frames / (processed + fallback)` | Median ≤ 1% (reference on a non-isolated machine) |
| 5 | Drops and rejections | Live stats `analysis_dropped`, `commands_rejected`, `input_dropped` | 0 in normal runs |
| 6 | Latency declaration | Impulse measurement (bridge `latency`) | Matches the declared value |
| 7 | Offline = live | Same input through the bridge (sync) and at live pacing | Sample-identical (P3 also across hops) |
| 8 | Packaging | `release/<ahs|kcs>/SPEC.md` §2 | Version folder, verbatim `upstream/`, `PROVENANCE.md` SHA-256, `registry.cpp` entry |

Once accepted, the release appears automatically in the Quencher web UI, the API (`GET /api/v1/systems`) and the CLI.

## 8. References

- P2 interfaces and failure handling: `rt-audio/README.md`, `rt-audio/components/project2/GUIDANCE.md`
- P3 interfaces and timing policy: `rt-audio/components/project3/README.md`
- Release specs: `rt-audio/release/ahs/SPEC.md`, `rt-audio/release/kcs/SPEC.md`
- Priority implementation: `rt-audio/components/project2/include/rt_audio/project2/realtime.hpp`
- Upper-level (Quencher) system interface: [ALGORITHM_INTERFACE.md](ALGORITHM_INTERFACE.md); REST API: [API.md](API.md)
