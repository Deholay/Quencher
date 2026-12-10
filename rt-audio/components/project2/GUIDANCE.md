<center> <a href="GUIDANCE.md">ENG</a> / <a href="GUIDANCE_TW.md">zhTW</a> </center>

# Project 2 quick tour

The core lives in `components/project2/` and builds on its own. Audio is processed directly in the callback; background analysis sends parameters back over SPSC, and the callback never waits for analysis to finish.

```text
Audio:    mic → PortAudioDevice → Project2 → RealtimeProcessor → device output → speaker
Analysis: Project2 → analysis SPSC → AnalysisWorker → AnalysisHandler
Return:   AnalysisHandler → parameter SPSC → Project2 → processor.apply_parameters()
```

- `PortAudioDevice`: connects microphone/speaker; the audio system fires the callback.
- `Project2`: owns both queues, copies audio for analysis, receives parameters and calls the DSP.
- `RealtimeProcessor`: audio-processing interface where IIR and smoothers plug in.
- `AnalysisWorker`: background thread that pulls audio and calls the analyser.
- `AnalysisHandler`: analysis interface where howling detection plugs in and publishes parameters.
- `types.hpp`: audio blocks, parameter snapshots and shared formats.

`apps/project2_live.cpp` does the wiring: it hands the processor to the engine, then lets the device and the worker use the same engine. Start the worker first, then the device; stop in the reverse order.

## Plugging in algorithms

- DSP: implement `prepare()`, `apply_parameters()` and `process()` of `RealtimeProcessor`.
- Detection: implement `AnalysisHandler::on_audio()` and publish full parameter snapshots through `ParameterSink::try_submit_parameters()`.
- The defaults are `PassthroughProcessor` (pass-through) and `NoopAnalysisHandler` (no analysis); no suppression algorithm is built in.

## Runtime rules

- The callback does not allocate memory, lock, wait, or do file or terminal I/O.
- Each SPSC has exactly one producer and one consumer; a UI must not become a second parameter producer.
- A full analysis queue only drops the analysis copy and playback continues; an empty parameter queue keeps the current settings.
- Each audio block reads at most 4 parameter entries and applies the newest; the return queue carries parameters, not audio.

## Condensed rules

```C++
using namespace rt_audio;

StreamConfig config;

// ① Prepare the audio processor
PassthroughProcessor processor;

// ② The engine knows which processor to call
auto engine = std::make_unique<Project2>(config, processor);

// ③ The background worker knows where to get audio and whom to hand it to
NoopAnalysisHandler handler;
AnalysisWorker worker(*engine, handler);

// ④ The audio device knows which engine to call when audio arrives
PortAudioDevice device(*engine);

// ⑤ Start
worker.start();
device.start();
```

## Reading order
```
types.hpp                         learn the data formats first
    ↓
processor.hpp → processor.cpp     audio-processing interface and pass-through
    ↓
analysis.hpp                      analysis and parameter-publishing interfaces
    ↓
engine.hpp → engine.cpp           how the callback connects DSP and both queues
    ↓
worker.hpp → worker.cpp           how the background thread runs analysis
    ↓
project2_live.cpp                 how all components are created, connected, started and stopped
```

* `.hpp` declares interfaces, no implementation
* `.cpp` implements the matching `.hpp`

> Other code depends on the `.hpp` files
