<center> <a href="GUIDANCE.md">ENG</a> / <a href="GUIDANCE_TW.md">zhTW</a> </center>

# Project 3 quick tour

In this component the worker returns processed audio; the playback callback picks the result or the delayed dry signal by sample index.

Reading order:

```text
types.hpp → processor.hpp → engine.hpp / engine.cpp → worker.hpp / worker.cpp
                                                     ↓
                            portaudio_device.hpp → apps/project3_live.cpp
```

- `Engine`: in the audio callback, captures input, regroups it into fixed hops, then outputs samples at a fixed delay.
- `AudioProcessor`: receives input in the background, accumulates its own STFT/model window and publishes audio through `OutputSink`.
- `ProcessingWorker`: drives the processor; exceptions never reach the audio callback.
- `PortAudioDevice`: handles the device lifetime, no DSP.
- `PassthroughProcessor`: pass-through implementation for wiring; no key-click suppression algorithm.

Core rules: each of the two queues has one producer and one consumer; output keeps the original sample index; late results are not played afterwards;
the callback never waits for the worker. Start the worker, then the device; stop the device first, then join the worker.
Interfaces, the latency formula and the overload policy are in the [README](README.md).
