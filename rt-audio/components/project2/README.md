<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Project 2 component

This directory can be copied and built on its own, or added to another application with CMake `add_subdirectory()`.
The core provides a synchronous audio callback, an analysis SPSC, a parameter SPSC and an optional background analysis worker.
The default processor only passes audio through; IIR, smoother and detection algorithms plug in through interfaces.

## Build and integration

Only C++20, GCC/Clang, CMake 3.20+ and the system thread library are needed.
The local SPSC uses GCC/Clang atomic builtins and requires native lock-free 64-bit atomics.
The core does not need PortAudio, pkg-config, Python or a quant-architect checkout.

From this directory:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
```

From another CMake project (the caller has declared `project(... LANGUAGES CXX)`):

```cmake
add_subdirectory(path/to/project2 project2-build)
add_executable(my_audio_app main.cpp)
target_link_libraries(my_audio_app PRIVATE rt_audio::project2)
```

Applications can keep using `#include <rt_audio/project2.hpp>` or include individual headers by responsibility.
The core CMake target propagates its include directory, C++20 and the Threads dependency.
A standalone build includes the tests by default; as a subdirectory it follows the caller's `BUILD_TESTING`.

## Interfaces and dependency direction

| Header (in `include/rt_audio/project2/`) | Responsibility |
|---|---|
| `types.hpp` | StreamConfig, audio blocks, parameter snapshots, timing and statistics |
| `processor.hpp` | RealtimeProcessor and PassthroughProcessor |
| `analysis.hpp` | AnalysisHandler, NoopAnalysisHandler, ParameterSink |
| `engine.hpp` | Project2 callback and the local SPSC pipeline |
| `worker.hpp` | AnalysisWorker start/stop and exception propagation |
| `portaudio_device.hpp` | Optional PortAudioDevice; the public header does not need PortAudio headers |
| `detail/spsc_ring.hpp` | Copied fixed-capacity SPSC, internal to the component |

`types.hpp` is the shared format; the processor and analysis interfaces depend on it; the engine combines DSP and queues;
the worker drives the analysis interface; the device adapter calls the engine. The core has no dependency on device backends.

```text
mic -> PortAudioDevice -> Project2::process_callback -> RealtimeProcessor -> speaker
                            |                              ^
                            v                              |
                       analysis SPSC                  parameter SPSC
                            |                              ^
                            +---- AnalysisWorker ----------+
                                  AnalysisHandler
```

All objects are constructed before streaming starts. The real-time side may be called by one audio callback only; the analysis queue has
one consumer and the parameter queue one producer. The audio callback never waits for the analysis thread.

## Optional device component

`RT_AUDIO_PROJECT2_WITH_PORTAUDIO=ON` adds the `rt_audio::project2_portaudio` target,
which needs pkg-config to find PortAudio. It links the core target automatically; a core-only build leaves this option off.

```cmake
set(RT_AUDIO_PROJECT2_WITH_PORTAUDIO ON)
add_subdirectory(path/to/project2 project2-build)
target_link_libraries(my_audio_app PRIVATE rt_audio::project2_portaudio)
```

The `PortAudioDevice` constructor opens the stream without starting recording/playback; `start()` / `stop()` control the stream,
`list_devices()` returns a device list that owns its data, and `info()` gives format and latency information.
The implementation hides the PortAudio API behind PImpl. The device must be constructed after the engine and destroyed before it.
Stop the device callback first, then the worker; all device lifetime operations happen on the control thread.

## Local SPSC source

`detail/spsc_ring.hpp` is copied from `quant-architect/include/quant/ipc/spsc_ring.hpp`,
source commit `cedae9ed27577a96c225eacc49f2e7f103cbecb2`. Only the namespace and platform notes were changed;
the fixed capacity, single producer/consumer, acquire/release and immediate return on full/empty are kept as they were.
It is a source copy, not a symlink, submodule or external include path.

## Behaviour contract

- Audio is interleaved float32, 1–2 channels, 1–2048 frames per call.
- `process_callback` produces audio directly; when the analysis queue is full only the analysis copy is dropped.
- The DSP's `prepare()` allocates state before start; `process()` and `apply_parameters()` must be real-time safe.
- Each block reads at most 4 full parameter snapshots and applies the newest; when the queue is empty the existing DSP state is kept.
- `ParameterSnapshot` exposes frequency, bandwidth, suppression depth, bypass and transition time; the DSP implementation decides the actual effect.
- When using `AnalysisWorker`, do not read the analysis queue elsewhere, and do not write the parameter queue concurrently from a UI.
- Exact frame / buffer / parameter ranges and reference lifetimes are documented in each public header.

Device programs and simulators stay in `apps/` at the repository root; full usage is in the root README.
