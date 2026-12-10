<center> <a href="SPEC.md">ENG</a> / <a href="SPEC_TW.md">zhTW</a> </center>

# AHS release I/O interface spec

Applies to `release/ahs/`, rt-audio Project 2. Implementation: `include/rt_audio/ahs.hpp`, `registry.cpp`, `ahs-v7-c0291dd1e/processor.cpp`, `ahs-v7-split-c0291dd1e/split.cpp`; generic core engine `components/project2/include/rt_audio/project2/engine.hpp`.

This spec has two parts: §1 is for **users** (how callers use it and what is guaranteed); §2 is for **publishers** (what a new AHS release must deliver). Future Project 3 releases live in `release/<name>/`, follow the folder conventions of §2, and do not share this file's API.

---

## 1. User interface

### 1.1 Public API

```cpp
#include <rt_audio/ahs.hpp>   // CMake target: rt_audio::ahs

namespace rt_audio::ahs {
struct Release {
    std::string_view name;          // release name, e.g. "v7-c0291dd1e"
    std::string_view source_commit; // full AHS commit (40 characters)
    std::string_view source_branch; // AHS source branch
    std::string_view configuration; // human-readable summary of the AHS configuration this release runs
    std::string_view architecture;  // "callback" or "split", see §1.7
};
std::span<const Release> releases() noexcept;

class Session {                     // one stream: engine + the analysis worker the release needs
public:
    virtual AudioCallback& callback() noexcept = 0;  // hand to PortAudioDevice or a simulator
    virtual void start() = 0;                        // start() first, then start the device
    virtual void stop() noexcept = 0;                // stop the device first, then stop()
    virtual void rethrow_if_failed() const = 0;      // call after stop()
};
std::unique_ptr<Session> make_session(
    std::string_view name, const StreamConfig& config, float output_gain = 0.1F);
std::unique_ptr<RealtimeProcessor> make_processor(   // "callback" releases only
    std::string_view name = "latest", float output_gain = 0.1F);
}
```

| Function | Behaviour |
|---|---|
| `releases()` | All registered releases, **oldest to newest**; the last entry is the newest. Strings point to static data, valid until program exit |
| `make_session(name, config, gain)` | **Available for every release.** `name` is `"latest"` (the newest) or a `name` from `releases()`. `prepare()` runs at creation; returns a `Session` ready to connect to a device |
| `make_processor(name, gain)` | `"callback"` releases only, for embedding in your own `Project2`. Here `"latest"` is the **newest callback release**. Returns a `RealtimeProcessor` that has not been `prepare()`d |

Errors (all thrown on the control thread at creation):

| Case | Exception |
|---|---|
| `name` is not in the list | `std::invalid_argument("Unknown AHS release: <name>")` |
| `output_gain` is not finite or not in [0, 1] | `std::invalid_argument` |
| `make_processor` called for a `"split"` release | `std::invalid_argument("... is a split release; use make_session()")` |
| `make_session` stream format violates §1.3 | `std::invalid_argument` |

### 1.2 Wiring

`Session` is recommended; both architectures are wired the same way:

```cpp
auto session = rt_audio::ahs::make_session("latest", config, 0.1F);
rt_audio::PortAudioDevice device(session->callback());
session->start(); device.start();
// ...
device.stop(); session->stop(); session->rethrow_if_failed();
```

- Declare `device` after `session` so that exception unwinding stops the device first.

`"callback"` releases can also be used as a bare processor wired into Project 2 yourself:

```cpp
auto processor = rt_audio::ahs::make_processor("latest", 0.1F);
auto engine = std::make_unique<rt_audio::Project2>(config, *processor); // prepare() is called here
rt_audio::NoopAnalysisHandler handler;                                  // AHS needs no analysis
rt_audio::AnalysisWorker worker(*engine, handler);
```

- The `processor` must outlive the `engine` (declare the processor first, then the engine).
- One processor serves one engine only.

### 1.3 Stream requirements

Checked by `prepare(const StreamConfig&)`; a violation throws and engine creation fails.

| Field | Requirement | On violation |
|---|---|---|
| `sample_rate` | **Must be 48000.0** | `std::invalid_argument("AHS release <name> requires 48000 Hz")` |
| `channels` | 1 or 2 (already limited by Project 2) | — |
| `frames_per_buffer` | 1..`max_frames` (2048); the actual frames per callback may vary | — |

### 1.4 Signal semantics

| Item | Spec |
|---|---|
| Input | Interleaved float32. Stereo is first reduced to mono as (L+R)/2; non-finite values become 0 |
| Missing input | Project 2 substitutes a silent buffer, equivalent to AHS's SILENT input |
| Output | The same mono signal is written to every channel; multiplied by `output_gain`, then clamped to [−1, 1]; **every sample is written** |
| Speaker reference | The processor's own previous final output (gain applied, clamped), down-sampled internally and fed to the AFC. **Callers do not and cannot provide a separate reference** |
| In-place processing | `input == output` is allowed |
| `apply_parameters()` | Ignored. AHS detects and places notches by itself; `ParameterSnapshot` does not affect the output |
| Start-up | `prepare()` first enqueues a silent reference of `frames_per_buffer` length. The first few callbacks output silence until the 48→16 kHz resampler and the 64-sample block fill; this matches AHS `ahs_live_win.cpp` |
| Latency | About 2 ms per direction for resampling (AHS offline measurement, Speex Q4 R2), plus 64-sample (16 kHz) block accumulation; **not measured inside rt-audio**; device latency is extra |

### 1.5 Real-time guarantees

Follows the `RealtimeProcessor` contract:

- `prepare()`: called on the control thread; all memory is allocated here (queue capacity `max_frames × 8`). May be called repeatedly; each call rebuilds all state.
- `process()`: called on the audio thread, `noexcept`, no allocation, no locks, no I/O.
- If the internal timeline breaks (queue overflow, resampler error), AHS would normally restart an epoch; memory cannot be allocated in the callback, so here it **outputs silence from then on** until the next `prepare()`. A duplex callback with equal input and output lengths never triggers this.

### 1.6 Release identity guarantee

Each release's output inside rt-audio must be **byte-identical** to the output of that AHS commit's own `LivePipeline` run with the same call order (same machine, same compiler). Byte identity across platforms or compilers is not guaranteed.

Current record: `v7-c0291dd1e` on Apple M5 / Apple clang, compared at 6 closed-loop gains with 480,000 samples each: 0 samples differ (AHS side C++17 `-O3`, rt-audio side C++20 `-O2`).

### 1.7 Architecture (`architecture`)

| | `"callback"` | `"split"` |
|---|---|---|
| In the callback | All of AHS: AFC → detection → notch → guard | AFC → notch → guard |
| Analysis worker | Noop | AHS `HowlingDetector` (256-point FFT, once per 64 samples) |
| Analysis queue contents | Unused | `Hop`: sequence number + 64 samples of post-AFC signal (16 kHz) |
| Return queue contents | Unused | `Detection`: hop sequence number + up to 8 `ahs::HowlingCandidate` |
| Applying detections | At the same 64-sample boundary | On arrival, at the next 64-sample boundary, **all applied in order**, each advancing the AHS timer by one hop |
| Identity with AHS | Byte-identical (§1.6) | **Not identical**: detections take effect late; results depend on worker timing and may differ between runs |

The split release's queue types are AHS's own types, carried through Project 2's SPSC and worker via `Engine<Protocol>` (lock-free behaviour unchanged). In `statistics()`, `analysis_dropped` counts lost hops, `commands_dropped` counts detections the worker still could not submit after retrying for 5 ms, `commands_applied` counts applied detections, and `commands_late` counts those that arrived late: when applied, the engine had already processed the 2nd (inclusive) or later hop after the hop the detection analysed, i.e. at least one hop that could have used it did not.

Current split record (Apple M5 / Apple clang, synthetic input, scratchpad comparison program):

- With detections applied synchronously, output is byte-identical to AHS `LivePipeline`, proving the callback-side restructuring is faithful.
- Real worker thread (callback interval 2.67 ms): output is identical to "always applied one callback late"; 0 lost hops, 0 dropped detections. Compared with AHS about 98% of samples differ, relative error −14 dB (no feedback) to −20 dB (howling).
- Howling suppression: roughly comparable to the callback release, sometimes better, sometimes worse (single-resonance loop model, no conclusion; a comparison needs the MSG matrix).

### 1.7.1 Published releases

| Release | Architecture | vs AHS | Code audio latency (impulse, no feedback) |
|---|---|---|---|
| `v7-c0291dd1e` | callback | Byte-identical | 6.667 ms (frames 32: 7.333 ms) |
| `v7-split-c0291dd1e` | split | Different (detections one callback late) | Same as the v7 pipeline |
| `v7-lowlat-c0291dd1e` | callback | Different: the pump does not wait for a full 64 samples; without feedback equals v7 shifted by 2.67 ms | 4.000 ms (all frames) |
| `v7-lowlat-fir-c0291dd1e` | callback | Different: lowlat + resampler replaced by linear-phase FIR (algorithm change, passes the R2 criterion) | **2.146 ms** (all frames) |
| `v7-minphase-c0291dd1e` | callback | Different: lowlat-fir resampler replaced by a minimum-phase FIR with the same magnitude (algorithm change, passes the R2 magnitude criterion; passband group delay 0.11–0.51 / 0.11–0.45 ms) | **0.271 ms** (impulse peak, all frames) |

`"latest"` is currently `v7-minphase-c0291dd1e` (for both `make_session` and `make_processor`).

**Experimental releases** (`Release::experimental == true`): releases that modify the upstream algorithm on the rt-audio side, not yet adopted by AHS. They can be selected by name but are **never `"latest"`**. Currently: `v7-minphase-phpr-c0291dd1e`, `v7-minphase-hp100-c0291dd1e`, `v7-minphase-phpr-hp100-c0291dd1e`, all trials of the AHS#14 low-frequency fixes; details in `lowfreq-patch-c0291dd1e/PROVENANCE.md`. These three are the listed exception to rule 4 of §2.3 ("must not modify upstream behaviour"): the changes live only in `lowfreq-patch-c0291dd1e/`, and `ahs-v7-c0291dd1e/upstream/` stays byte-identical.

**When an algorithm change exists only in rt-audio**: upstream must stay verbatim; the change goes in the release's own adapter files with design/verification scripts and results (e.g. `ahs-v7-lowlat-fir-c0291dd1e/design_fir.py`), and PROVENANCE states which part changed, which AHS spec it was checked against, and which verifications were not done. For byte identity with AHS, choose `v7-c0291dd1e`.

### 1.8 Out of scope

- Live status output (whether howling is detected, notch count and frequencies, guard attenuation): not available yet, planned later.
- AHS's own underrun counter: not wired into `Statistics`.
- Sample rates other than 48 kHz.

---

## 2. Publisher spec: adding an AHS release

`"callback"` releases follow §2.1–2.5. `"split"` releases also see §2.6.

### 2.1 Naming

| Item | Rule | Example |
|---|---|---|
| Release name `name` | `<configuration version>-<first 9 chars of commit>` | `v7-c0291dd1e` |
| Folder | `release/ahs/ahs-<name>/` | `release/ahs/ahs-v7-c0291dd1e/` |
| C++ identifier `<sym>` | `name` with `-` replaced by `_` | `v7_c0291dd1e` |

Published `name`s must never be renamed or removed; callers may have hard-coded them.

### 2.2 Folder contents

```
release/ahs/ahs-<name>/
  PROVENANCE.md      source repo, branch, full commit, date, configuration, license, SHA-256 of every upstream file
  processor.cpp      the only adapter layer
  upstream/          copied verbatim from the AHS commit, keeping AHS's relative paths
    src/ahs/*.h      engine.h and every header it includes
    apps/            live_pipeline.h, render_reference.h, fixed_resampler.h
    third_party/speexdsp/  resample.c, speex_resampler.h, arch.h, COPYING, provenance.json
```

- Files in `upstream/` are **never modified**; after copying, compare SHA-256 against the source commit and record the result in `PROVENANCE.md`.
- Copy only files that are actually included. Never copy unlicensed or GPL/AGPL code.

### 2.3 `processor.cpp` must

1. Include `<rt_audio/ahs.hpp>` and other rt-audio headers first, then rename the upstream namespaces with macros and `#undef` them right after the include:
   ```cpp
   #define ahs rt_audio_ahs_<sym>
   #define ahs_live rt_audio_ahs_live_<sym>
   #include "live_pipeline.h"
   #undef ahs_live
   #undef ahs
   ```
   This lets several releases link into one executable without violating the ODR.
2. Provide a factory in `namespace rt_audio::ahs::<sym>`:
   ```cpp
   std::unique_ptr<RealtimeProcessor> make(float output_gain);
   ```
   `output_gain` has already been range-checked by the registry.
3. Implement the behaviour of §1.3–1.5, with the call order of that AHS version's deployment program (for v7, `transfer()` in `ahs_live_win.cpp`: enqueue a silent reference first, then each callback runs `capture` → `render` → `committed` in order). If a new AHS version changes the deployment order or sample rate, follow that version's code and document the difference in `PROVENANCE.md`.
4. Must not modify upstream behaviour; if different behaviour is needed, make a new commit on the AHS side and publish a new release.

### 2.4 Registration

**`release/ahs/registry.cpp`**: append to **the end** of both tables, in the same order:

```cpp
namespace <sym> { std::unique_ptr<RealtimeProcessor> make(float output_gain); }
// table:
{"<name>", "<full 40-char commit>", "<branch>", "<configuration summary>"},
// factories:
&<sym>::make,
```

**`release/ahs/CMakeLists.txt`**: copy the v7 block and create an OBJECT library for the new release:
- Include the three upstream paths as `SYSTEM PRIVATE` (upstream warnings do not fail `-Werror`).
- Define `OUTSIDE_SPEEX`, `RANDOM_PREFIX=rt_audio_ahs_<sym>_speex`, `FLOATING_POINT` (Speex C symbols are prefixed per release).
- Add `-Wall -Wextra -Wpedantic -Werror` to C++ files only.
- Merge it into `rt_audio_ahs` with `target_sources(rt_audio_ahs PRIVATE $<TARGET_OBJECTS:...>)`.

**`Makefile`**: the current `AHS_RELEASE`, `AHS_UPSTREAM` and `AHS_FLAGS` describe one release only. When adding a second release, give it its own upstream path set and `RANDOM_PREFIX`, and add its `processor.o` and `resample.o` to `AHS_OBJECTS`.

### 2.5 Pre-release checks

| Check | Pass condition |
|---|---|
| Upstream verbatim | Every file's SHA-256 equals `git show <commit>:<path>` from the source commit |
| Build | `make` and CMake both build without warnings or errors |
| Selection | `project2_live --help` lists the new release; `--processor <name>` and `--processor latest` both start |
| Identity | Per §1.6, byte-identical to that AHS commit's `LivePipeline` on the same input; covering at least no feedback, loop gain < 1 and howling |
| Old releases | Outputs of published releases are unchanged by this change |

### 2.6 `"split"` releases

- Folder `release/ahs/ahs-<name>-split-<commit>/` or `ahs-<configuration>-split-<commit>/`, e.g. `ahs-v7-split-c0291dd1e/`.
- **Shares** `upstream/` with the callback release of the same commit, without copying it again; uses the same namespace renaming and Speex prefix and links to the same Speex object.
- The adapter file (e.g. `split.cpp`) defines a Protocol (fields documented in the comments of `engine.hpp`): `Tap` and `Command` built from AHS types and trivially copyable; `sequence()` non-zero and increasing; `deliver()` calls the handler; `callback()` calls the processor.
- If the engine loop must be rewritten (because `AhsEngine`'s detection is private), it must map line by line to upstream `engine.h`, and the file header must state which parts were omitted and why.
- Provide `make_session(const StreamConfig&, float)`, registered in `registry.cpp` as `{nullptr, &<sym>::make_session}` with `architecture` set to `"split"`.
- Extra pre-release checks: with detections **applied synchronously** the output is byte-identical to AHS; with a real worker, report the differences from AHS, lost hops and dropped detections.
