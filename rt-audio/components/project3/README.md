<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Project 3: background audio processing with fixed-delay playback

This component implements the system pipeline needed for saxophone key-click suppression: microphone input, input SPSC, a background DSP / inference
interface, output SPSC, playback-deadline decisions and time-aligned dry fallback. The default algorithm is pass-through;
it does not implement STFT, classifiers, masks, AR repair or ISTFT. Those plug in through `AudioProcessor`.

```text
mic → callback input stage → input SPSC → ProcessingWorker → AudioProcessor
                    │                                            │
                    │                                        output SPSC
                    ↓                                            ↓
             dry signal, fixed delay ──────────→ callback output stage → speaker
                                       picks the complete block for the same time position
```

The device adapter uses one full-duplex PortAudio callback that captures first, then renders. The input and output stages
share one frame clock and one audio thread, avoiding cross-thread contention on the dry delay ring.
Splitting one engine's capture/render across two unsynchronised device threads is not supported.

## Differences from Project 2

| | Project 2 | Project 3 |
|---|---|---|
| Background worker returns | Complete filter parameters | Processed audio + original sample index |
| Where the algorithm runs | IIR in the real-time callback; analysis in the background | Audio processing in the background worker |
| Worker not finished | Keep the current filter settings | Play the dry signal for the same position |
| Latency | Direct audio-processing path | Fixed software delay, including lookahead / waiting budget |

## Build

This `components/project3` directory can be copied and used on its own; the core does not depend on Project 2, an external quant checkout,
PortAudio or Python. The SPSC copy comes from Project 2's current `detail/spsc_ring.hpp`, including the existing
`atomic_ref` and in-place read/write API, originally traced to quant-architect; noted in the header.
Only threads within one process are verified here; no claim of cross-process SHM portability is made.

In this directory (C++20, GCC/Clang, CMake 3.20+):

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
```

In another CMake project:

```cmake
add_subdirectory(path/to/project3 project3-build)
target_link_libraries(my_app PRIVATE rt_audio::project3)
```

`RT_AUDIO_PROJECT3_WITH_PORTAUDIO=ON` adds the `rt_audio::project3_portaudio` target.
It needs `pkg-config` to find PortAudio, but the public device header does not include `portaudio.h`.

From the repository root:

```bash
make test                              # tests and simulators for both projects
./build/project3_sim                   # synthetic audio + stopping the worker midway to verify fallback
bash scripts/bootstrap_portaudio.sh    # if PortAudio is not prepared yet
make live                             # build both projects' device programs
./build/project3_live --list-devices
./build/project3_live --input 0 --output 1 --channels 1 \
  --sample-rate 48000 --frames 128 --block-frames 128 \
  --lookahead-frames 256 --delay-frames 512 --seconds 10
```

Change the device indexes per the list, or omit them to use the system defaults. Use headphones for pass-through to avoid acoustic feedback.
The program stops the device first, then stops/joins the worker, at the given time or on Ctrl-C.

## Algorithm I/O ports

The complete entry point is `#include <rt_audio/project3.hpp>`; the namespace is `rt_audio::project3`.

| Interface | Thread | Data and contract |
|---|---|---|
| `Engine::process_callback(input, output, frames, timing)` | The only audio callback | interleaved float32; input is copied first, then output is filled |
| `AudioProcessor::prepare(config)` | control, before start | initialise STFT / model / window state |
| `AudioProcessor::on_audio(block, sink)` | background worker | receives fixed-hop audio; may accumulate context and publish zero, one or several earlier processed blocks |
| `OutputSink::try_submit_output(block)` | the only worker producer | non-blocking publish of a complete processed block; on failure the worker decides to retry / drop |
| `OutputSink::playback_deadline()` | readable by the worker | first source sample whose playback has not been decided; for reference only, may change right after reading |
| `Engine::try_read_input(block)` | the only worker consumer | for a custom worker loop; must not read concurrently with `ProcessingWorker` |
| `Engine::statistics()` | monitoring / control | independent atomic counters; not a snapshot of one instant |

The valid data of an `AudioBlock` is the first `frames * channels` floats, with `first_sample`,
`input_time_seconds`, `status_flags` and `input_missing`. Queues hold sample copies, not device pointers.
The block storage passed to `on_audio` is reused; a rolling window must copy the data it needs, not keep a reference.

Output must follow:

- `first_sample` points at the original input sample position and **must not add lookahead or delay**.
- `frames == config.block_frames`, `channels == config.channels`, and the start is a multiple of the hop.
- Increasing by sample index, no duplicates, no overlap; blocks without a result may be skipped.
- Do not publish ranges not yet captured, and do not use newer audio to fill an older playback position.
- When submission fails because the queue is full, the start position is not consumed and can be retried later; once past the deadline it should be dropped.
- A successful submit only means it entered the queue; if it races the playback deadline, the consumer may still discard it as late.
- The plug-in handles input gaps, device discontinuities, output value range and algorithm state itself.

If the algorithm uses a larger STFT window or a different internal hop, regroup inside the plug-in and still publish the fixed output hop.
For example, if processing source `[0,128)` needs the next 256 frames, keep the window until the context arrives, then
publish `first_sample=0, frames=128`; the engine picks it at the fixed playback time.

Minimal wiring:

```cpp
#include <rt_audio/project3.hpp>
#include <rt_audio/project3/portaudio_device.hpp>
#include <memory>

namespace p3 = rt_audio::project3;
p3::StreamConfig config;
auto engine = std::make_unique<p3::Engine>(config);
p3::PassthroughProcessor processor; // replace with your own AudioProcessor
p3::ProcessingWorker worker(*engine, processor);
p3::PortAudioDevice device(*engine); // declared after the worker so an exception closes the device first
worker.start();
device.start();
// the control thread manages the run; do not destroy objects here
device.stop();
worker.stop();
worker.rethrow_if_failed();
```

Plug-in example (shows I/O only, not a suppression algorithm):

```cpp
class MyProcessor final : public p3::AudioProcessor {
public:
    void prepare(const p3::StreamConfig&) override {
        // Allocate your model, STFT window and overlap-add state.
    }
    void on_audio(const p3::AudioBlock& input, p3::OutputSink& output) override {
        // Copy into your rolling window, keeping the source sample index.
        // After inference / repair / reconstruction, write the complete hop into result.samples.
        p3::AudioBlock result = input; // this example keeps the dry signal
        if (!output.try_submit_output(result)) {
            // When full, keep it pending; drop late results; never wait in the callback.
        }
    }
};
```

## Timing and playback policy

Defaults: 48 kHz, 1 channel, device callback 128 frames, worker hop 128 frames,
reserved lookahead 256 frames, fixed software delay 512 frames (about 10.67 ms).

`lookahead_frames` is the plug-in's declared look-ahead need; it does not create an STFT window automatically or force a pass-through plug-in to wait.
The configuration must satisfy `delay_frames >= block_frames + lookahead_frames`, with delay ≤ 16384 frames.
The extra time is available for scheduling and processing; it must still be measured with the real algorithm and device. A larger delay does not mean
the queues grow automatically; both queues hold only 32 blocks, and an excessive backlog triggers drops and fallback.

In terms of the output frame clock `t`:

```text
t < delay_frames       → start-up silence
t >= delay_frames      → play source sample = t - delay_frames
```

When the first sample of each source block is due, the choice is made once: if the processed result is ready, play it;
otherwise the whole block uses the dry signal for the same time position. The decision persists across callbacks; a late result cannot replace content
mid-block. Results not yet due are held, expired results are dropped, and nothing is ever played late or changes the fixed delay.

The actual device callback may be 1–2048 frames and need not equal the worker hop. The engine accumulates input and
plays in segments, and also supports a delay that is not a multiple of the hop. When the device stops, a partially filled last input hop is not submitted,
and the tail of the delay buffer is not played automatically; a new stream needs a new engine/worker.

`first_sample` counts delivered frames, not the hardware sample clock. A drop in the input queue creates an index gap;
device overflow/underflow also requires checking the flags and ADC timestamps.

## Real-time and overload contract

- The callback does not run user DSP, allocate/free, lock a mutex, wait for the worker or do I/O.
- Each callback handles at most 2048 frames and tries to read at most 32 outputs; bounded even if the worker keeps publishing.
- The dry ring is allocated when the engine is constructed, sized for the maximum delay plus a whole callback, and supports in-place I/O.
  Buffers must be separate or identical; partial overlap is not supported.
- A null input is treated as zeros; a null output or invalid sizes return false without touching buffers. The device adapter zeroes and aborts.
- A full input queue only drops the new worker input; the dry signal is still written to the dry ring and playback continues.
- A full output queue returns false; missing processed results automatically fall back to the aligned dry signal.
- A worker exception stops the worker and sets `failed()`; the callback keeps playing ready results or the dry signal.
- Lifetime operations are control-thread only; the processor must return so that `stop()` can join.
- Switching between dry and processed audio at block boundaries may produce timbre or waveform discontinuities; this version adds no crossfade.
- Parameters and UI control can be managed by your own worker; never add producers/consumers to the same queue.

## Files and verification

| File | Responsibility |
|---|---|
| `include/rt_audio/project3/types.hpp` | Formats, timing, capacities and statistics |
| `processor.hpp` | Background algorithm and audio-publishing interface |
| `engine.hpp`, `src/engine.cpp` | Audio callback, both queues, delay ring and playback choice |
| `worker.hpp`, `src/worker.cpp` | Background thread and error propagation |
| `portaudio_device.hpp`, `backends/portaudio/` | Optional microphone/speaker adapter |
| `tests/project3_tests.cpp` | Time alignment, overload, boundary and threading checks |

The tests cover stereo / variable callbacks / in-place I/O, dry-ring wrap-around, audio re-blocking, late results,
future results, full queues and retries, plug-in wiring with lookahead, worker failure and concurrent data integrity.
`project3_sim` stops the worker midway and still compares the fixed-delay output sample by sample.

Functional tests do not demonstrate the handout's end-to-end ≤ 30 ms target. The live program shows the software delay and an
estimated sum of device-reported latencies; a real audio loopback measurement is still required, and microphone/speaker or suppression effect has not been measured.

Verified on macOS arm64 / Apple Clang 17: the 12 Project 3 test groups, the existing 10 Project 2
test groups and both simulators pass; CMake Release integrated CTest 4/4 and standalone component CTest 1/1 pass.
The PortAudio adapter compiles and links; `--help` and rejection of invalid arguments pass; no real device was started.
