<center> <a href="ALGORITHM_INTERFACE.md">ENG</a> / <a href="ALGORITHM_INTERFACE_TW.md">zhTW</a> </center>

# Plugging in algorithms

> Real-time rules (threads, priorities, compute budgets) are in [INTEGRATION_SPEC.md](INTEGRATION_SPEC.md). Read it before integrating C++ algorithm code.

Algorithms connect to Quencher at one of two levels:

| Case | Where it plugs in | What changes |
|---|---|---|
| New release of an existing system (P2 / P3) | rt-audio C++ release | rt-audio only; Quencher lists it automatically |
| A new processing system (new product, new engine, not rt-audio) | Quencher's `System` interface | Add one Python class and register it |

## 1. New release (C++, rt-audio)

P2 and P3 algorithms implement rt-audio's processor interfaces and are published per rt-audio's release spec:

- P2 (AHS): `rt-audio/release/ahs/SPEC.md`, folder `release/ahs/ahs-<version>-<commit>/`, registered in `release/ahs/registry.cpp`.
- P3 (KCS): `rt-audio/release/kcs/SPEC.md`, implements `rt_audio::project3::AudioProcessor` (48 kHz, mono, float32, block ≤ 128 frames, declares `lookahead_frames`), folder `release/kcs/kcs-<version>-<commit>/`, registered in `release/kcs/registry.cpp`.

After rt-audio is rebuilt, the release appears in `releases` of `GET /api/v1/systems`, in the web UI and in the CLI; nothing changes in Quencher. Quencher lists releases by folder name, so the name must match what `project2_live --processor` / `project3_live --processor` accept (P2 drops the `ahs-` prefix).

## 2. New system (Python, `quencher/systems/base.py`)

Subclass `System`, implement the methods below and add it to `load()` in `quencher/systems/__init__.py`:

| Method | Required | Description |
|---|---|---|
| `id`, `title`, `description` | ✓ | System id (used by the API), display name, one-line description |
| `releases()` | ✓ | Release names, `passthrough` first |
| `sources()` | ✓ | Offline input case names |
| `offline(source, releases, workdir)` | ✓ | Returns `OfflineResult(tracks=[Track(key, label, audio, stats)], note, marker_s)`; `audio` is 48 kHz mono float32 |
| `live_ready()` |  | Whether the live engine is available |
| `devices()` |  | Audio device list |
| `live_params(release)` |  | `Param` list: the web form, CLI flags and validation are generated from it; limits may differ per release |
| `live_command(release, values)` |  | Returns the argv to run. The process must print stats lines to stdout and exit cleanly on SIGINT |
| `parse_stats(line)` |  | Default parses `callbacks=1 frames=2 ...` |
| `parse_level(line)` |  | Default parses `level <input dBFS> <output dBFS>` (one per 20 ms) for the live waveform |
| `metrics()` / `derive(stats)` |  | Live counters and derived values (e.g. ratios); the console shows `bad` ones when > 0 |

The service layer handles input validation (release, case, parameter ranges), at most one live process at a time, writing WAVs and waveform envelopes, and HTTP security checks. A system implementation only deals with its own engine.

The `Fake` class in `tests/test_core.py` is the smallest complete example.
