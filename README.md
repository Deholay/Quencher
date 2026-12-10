<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Quencher

A real-time audio processing system (rt-audio, C++) and its local console (web UI, REST API, CLI).
Two systems are connected: **P2 howling suppression** (AHS) and **P3 key-click suppression** (KCS).

## Layout and ownership

| Path | Contents | Owner |
|---|---|---|
| `rt-audio/components/`, `rt-audio/apps/`, `rt-audio/apps/*_offline.cpp` | Real-time system: engine, worker, SPSC queues, devices, priorities, offline drivers | System |
| `quencher/`, `web/`, `tests/` | Service layer, REST API, web UI, CLI | System |
| `docs/` | Integration spec, API, interface docs | System |
| `rt-audio/release/ahs/`, `rt-audio/release/kcs/` | Algorithm releases (each keeps its `upstream/` verbatim) | Algorithm provider |
| `data/` | Test audio (not in git, see `data/README.md`) | — |

**How algorithms plug into the system: [docs/INTEGRATION_SPEC.md](docs/INTEGRATION_SPEC.md)** (thread split, callback/worker rules, priorities, compute budgets, acceptance checklist).

`rt-audio/` is merged as a git subtree; its original history is kept.

## Console architecture

```
web/ (HTML/CSS/JS)     quencher/cli.py
        │ HTTP /api/v1        │
        ▼                     ▼
  quencher/api.py  ──►  quencher/service.py      validation, offline runs, live process
                              │  System interface (quencher/systems/base.py)
                              ▼
                     quencher/systems/rtaudio.py  P2 / P3 adapter: paths, builds, C++ CLIs
                              │
                              ▼
                 rt-audio (C++ engines + release/ahs, release/kcs algorithms)
```

- The web UI only knows `/api/v1`. Systems, releases and device pickers all come from `GET /api/v1/systems`; nothing about P2/P3 is hard-coded in the frontend.
- Adding a system or an algorithm: [docs/ALGORITHM_INTERFACE.md](docs/ALGORITHM_INTERFACE.md).
- API specification: [docs/API.md](docs/API.md).

## Install

Requirements: macOS or Linux, a C++20 compiler, make, Python ≥ 3.10.

```bash
python3 -m pip install -r requirements.txt
bash rt-audio/scripts/bootstrap_portaudio.sh    # download and build PortAudio 19.7.0 (SHA-256 checked)
make -C rt-audio component live                 # C++ libraries and live apps
make -C rt-audio test                           # C++ tests (no audio device)
```

The offline bridges are compiled automatically on first use.

Or install the `quencher` command:

```bash
python3 -m pip install -e .
```

### Configuration (environment variables, all optional)

| Variable | Default | Purpose |
|---|---|---|
| `QUENCHER_RT_AUDIO` | `rt-audio/` | rt-audio location |
| `QUENCHER_P2_SOURCES` | `data/p2` | P2 offline input WAVs |
| `QUENCHER_P3_SOURCES` | `data/p3` | P3 demo cases |
| `QUENCHER_OUT` | `var/out` | Output audio and scratch files |

## Start the web UI

```bash
python3 -m quencher serve --open
```

Open `http://127.0.0.1:8765`. The server binds to 127.0.0.1 only and is not reachable from the network.

### Using the screens

The page is the live view: a scrolling waveform of the last ~8 s, with the microphone input (grey), the output (solid) and, in orange, what the processor took off. The big number is how much it takes off right now (input minus output peak, in dB).

- **Top**: P2 howling / P3 key-click; "Offline A/B" opens a side drawer; the round button toggles light/dark.
- **▶ / ■**: start and stop. It runs until stopped.
- **Original / Suppress**: passthrough or the algorithm. Switching while running restarts the engine on the same devices, so you can compare by ear and on the waveform.
- **Microphone / Speaker**: the only settings. The choice is remembered by device name.
- **Offline A/B drawer**: pick a source and releases → Run. One waveform per release; click a waveform to seek, `1`–`9` switch release keeping the play position, `Space` play/pause. On P2 the red line marks the loop-gain step. "Engine log" shows the live engine's raw messages.
- **With speakers you may get real howling**: start with the volume low. P3 passthrough sends the input to the output at unity gain.

## Command line

```bash
python3 -m quencher systems                 # systems, releases, input cases, live params
python3 -m quencher devices                 # audio devices
python3 -m quencher offline p3 snr0_sparse_in_gap_t1 passthrough kcs-v23-ce6237c12 --out ./ab
python3 -m quencher live p2 v7-minphase-c0291dd1e --input 1 --output 1   # until Ctrl-C
python3 -m quencher live p3 kcs-v23-ce6237c12 --input 1 --output 1
```

Every command supports `--json` for scripting; `quencher <command> --help` lists all options. Device indices change when devices are plugged or unplugged: check `devices` before a live run.

### Live settings (fixed)

Only the devices are choices. The rest is fixed to the setup that was tested on hardware:

| Setting | Value | Why |
|---|---|---|
| Duration | until stopped | A suppressor stays on; Ctrl-C / ■ stops it |
| Frames per callback | 32 (P3: KCS hop 32) | Lowest latency; the engine's own default is 128 |
| Device buffer request | 1 ms | The host clamps it to the device minimum. PortAudio's default is much larger (ZOOM H4essential: 26.4 ms round trip vs 13.0 ms) |
| Output gain (P2) | 1 (unity) | Same level as passthrough, so the comparison is fair; set loudness on the speaker |

To try other values, run the engines directly (`rt-audio/build/project2_live --help`).

The device round trip is measured with `rt-audio/build/loopback_latency` (output → cable or air → input); see [rt-audio/README.md](rt-audio/README.md).

## Tests

```bash
python3 -m unittest discover -s tests
```

The tests use a fake system and need neither rt-audio nor an audio device.

Without the real recordings, `python3 scripts/make_synthetic_data.py` writes synthetic inputs to `data/p2` and `data/p3` so offline A/B works. The browser compatibility test is in [tests/browser/](tests/browser/README.md); rt-audio's own tests run with `make -C rt-audio test`.

## Third-party components

See [THIRD_PARTY.md](THIRD_PARTY.md).

## Reports

| Report | Contents |
|---|---|
| [Browser compatibility test](docs/reports/BROWSER_TEST.md) | Chrome, Firefox, Safari engine (WebKit), Edge at 1280×800, 768×1024, 375×812; screenshots. Rerun: [tests/browser/README.md](tests/browser/README.md) |
| [Security scan](docs/reports/SECURITY_SCAN.md) | Bandit, Semgrep, pip-audit, Gitleaks, Cppcheck, OWASP ZAP; findings, fixes and rationale; raw outputs |
