<center> <a href="SECURITY_SCAN.md">ENG</a> / <a href="SECURITY_SCAN_TW.md">zhTW</a> </center>

# Security scan report

**Result: no Medium or High finding remains open in project code.** This is a rescan after the waveform-first console, the live `--levels` meter, the `loopback_latency` tool and the pruning of AHS releases to passthrough + v7-minphase. Manual review of those changes found one Medium and two Low issues. The automated scanners did not find them, and all three are fixed. The Medium and one Low have regression tests. All tool findings in project code are Low or Informational, and each is accepted with a rationale below. One Medium-mapped tool finding (SpeexDSP `resample.c`) sits in vendored third-party code, which must stay byte-identical. It is harmless and is documented as third-party. The findings Q-1 to Q-5 from the previous scan (commit `12b7b53`) are still fixed or accepted, and their regression tests still pass.

| | |
|---|---|
| Date | 2026-12-10 (before and after scans the same day) |
| Commit scanned | `feat/loopback-latency` at a5ef58b (before), and the commit that adds this report (after) |
| Changes reviewed | `git diff 12b7b53..a5ef58b`: 74 files, +1200 / −2398 lines |
| Environment | Ubuntu 24.04.5 LTS (Linux 6.18, x86_64), Python 3.13.18, GCC 13.3, Docker 29.9, PortAudio 19.6.0 (Ubuntu `portaudio19-dev`) |
| Raw outputs | [`security/raw/before/`](security/raw/before/) and [`security/raw/after/`](security/raw/after/). The previous scan's raw outputs are in git history at `12b7b53`. |

## Tools

| Tool | Version | Type | Scope |
|---|---|---|---|
| Bandit | 1.9.4 | Python SAST | `quencher/ tests/ scripts/` (ours); all Python under `rt-audio/` separately |
| Semgrep CE | 1.189.0 | Multi-language SAST, rulesets `p/python p/javascript p/owasp-top-ten p/secrets` (+ `p/c` for rt-audio) | `quencher/ web/ tests/ scripts/` (20 files); all of `rt-audio/` sources incl. `upstream/`, without `build/` (113 files before, 114 after) |
| pip-audit | 2.10.1 | Dependency CVEs (PyPI advisory DB / OSV) | `requirements.txt` |
| Gitleaks | 8.30.1 (Docker `zricethezav/gitleaks`) | Secret scan | git history up to a5ef58b (25 commits) and its working tree (before); history of all refs (26 commits) and the current working tree (after) |
| Cppcheck | 2.13.0 | C/C++ static analysis, `--enable=warning,style,performance,portability` | `rt-audio/components`, `rt-audio/apps`, `rt-audio/notebook/*.cpp`; release wrapper code in `rt-audio/release/` (not `upstream/`); `upstream/` separately as third-party |
| OWASP ZAP | 2.17.1 (Docker `zaproxy/zap-stable`, `--network host`) | DAST | `zap-baseline.py` and `zap-full-scan.py` (spider + active scan) on `http://127.0.0.1:8765/`; `zap-api-scan.py` (active) on every `/api/v1` endpoint from [`tests/security/openapi.json`](../../tests/security/openapi.json); a targeted active scan on `/files/p3_input.wav` (path traversal) |
| Manual review | – | OWASP Top 10 review of the changes since `12b7b53` | `web/index.html`, `app.js`, `app.css` (DOM XSS, `localStorage`, CSP compatibility); `quencher/service.py`, `systems/base.py` (`parse_level`), `systems/rtaudio.py` (engine stdout parsing, `levels` in the live status, engine argv); C++ `apps/level_meter.hpp`, `--levels` in `project2_live.cpp` / `project3_live.cpp`, `CallbackObserver` in `components/project3/.../portaudio_device.{hpp,cpp}`, `apps/loopback_latency.cpp`; the move of AHS `upstream/` |

Severity scale: tools' own levels. Cppcheck has none, so `error` → High, `warning` → Medium, `style/performance/portability` → Low (`information` → Info). Manual findings are rated by impact on the loopback-only console.

## Before / after counts

| Tool (scope) | Before H / M / L / Info | After H / M / L / Info |
|---|---|---|
| Manual review (changes since `12b7b53`) | 0 / 1 / 2 / 0 | **0 / 0 / 0 open** (1 M + 2 L fixed) |
| Bandit (ours) | 0 / 0 / 7 / 0 | 0 / 0 / 7 / 0 (accepted) |
| Semgrep (ours, 20 files) | 0 | 0 |
| Semgrep (rt-audio incl. upstream, 113 / 114 files) | 0 | 0 |
| pip-audit | 0 vulnerabilities | 0 vulnerabilities |
| Gitleaks (history + working tree) | 0 leaks | 0 leaks |
| Cppcheck (ours: components, apps, bridges) | 0 / 0 / 9 / 0 | 0 / 0 / 9 / 0 (accepted) |
| Cppcheck (ours: release wrappers) | 0 / 0 / 9 / 0 | 0 / 0 / 9 / 0 (accepted) |
| ZAP baseline | 0 / 0 / 0 / 2 | 0 / 0 / 0 / 2 |
| ZAP full scan | 0 / 0 / 0 / 2 | 0 / 0 / 0 / 2 |
| ZAP API scan | 0 / 0 / 1 / 1 | 0 / 0 / 1 / 1 |
| ZAP targeted `/files/` scan | 0 / 0 / 0 / 2 (Path Traversal: PASS) | 0 / 0 / 0 / 2 (Path Traversal: PASS) |
| *Third-party:* Cppcheck on `upstream/` | 0 / 2 / 9 / 1 | 0 / 2 / 9 / 1 (third-party) |
| *Third-party + glue:* Bandit on rt-audio Python | 0 / 0 / 34 / 0 | 0 / 0 / 34 / 0 |

Compared with the previous scan: Cppcheck on the release wrappers dropped from 10 to 9 because `ahs-v7-split` (C-4 `tap_capacity`) was removed. Cppcheck on our components and apps gained two `useStlAlgorithm` notes in the new `loopback_latency.cpp`. Bandit on rt-audio Python went from 26 to 34 because the scope is now all of `rt-audio/`: `components/project2/notebook/project2_demo.py` and `release/kcs/.../verify_equivalence.py` existed before but were not scanned. Semgrep on our code went from 27 to 20 files only because no `__pycache__` was present this time. The `toomanyconfigs` note on `upstream/` is now counted as Info, not Low.

## Findings

Status: **fixed** (code changed, regression test added), **accepted** (risk accepted with rationale), **third-party** (vendored code that must stay byte-identical).

### Manual review (project code, changes since `12b7b53`)

| ID | Severity | Location | Finding | Status | Fix / rationale |
|---|---|---|---|---|---|
| Q-6 | Medium | `quencher/systems/base.py` `parse_level`, `parse_stats`; `rt-audio/apps/level_meter.hpp` `db()` | Engine stdout is parsed into the `/api/v1/live` JSON. A diverging processor (or any `inf` sample) makes the meter print `level … inf`. `float("inf")`/`float("nan")` were accepted, and `json.dumps` then emitted the non-standard tokens `Infinity`/`NaN`. The browser's `JSON.parse` rejects them, so the console's status poll failed: it showed the engine as stopped while it kept running, and the ▶/■ button then tried to *start* (409) instead of stopping a possibly howling loop. A stats value past float range had the same effect, and an integer over 4300 digits raised `ValueError` in the reader thread, which closed the pipe and so ended the engine (CWE-20/CWE-754). | fixed | `parse_level` drops non-finite pairs and clamps to [−100, 100] dB. `parse_stats` drops a line with a non-finite or unparseable value. `LevelMeter::db()` clamps to [−100, 100] dBFS, so the engine never prints `inf`/`nan`. Tests: `EngineOutputTest.test_parse_level_and_stats_reject_non_finite` and `test_live_status_stays_strict_json` (strict JSON parse of `GET /api/v1/live` with a fake engine printing `inf`/`nan`/oversized numbers), and C++ `level_meter_tests` `non_finite_samples_stay_in_range` (in `make test`). |
| Q-7 | Low | `rt-audio/apps/level_meter.hpp` `print` | The ring slots were plain floats written by the audio thread and read by the main thread. If the main thread stalled for a whole ring (256 windows ≈ 5 s, e.g. blocked on a full stdout pipe), a slot could be read while it was being rewritten. That is a formal data race (UB), though it can only affect two printed numbers. | fixed | Slots are lock-free `std::atomic<float>`. After reading a slot, the reader re-checks the write counter and drops the slot if the writer may have reused it. Test: `level_meter_tests` (`prints_peaks_in_dbfs`, `slow_reader_skips_old_windows`). |
| Q-8 | Low | `rt-audio/apps/loopback_latency.cpp` `main` | The new operator-only measurement tool cast unchecked `double` arguments to `int`/`unsigned long` (`--device 1e30` is UB). It also sized its recording buffer from an unchecked `--sample-rate` (negative → huge `resize`) and `--trials × --interval-ms`. The server never runs this tool, so the impact is limited to a local user's own command line (CWE-190/CWE-789). | fixed | Integer options must be whole numbers in range before the cast. `--sample-rate` must be 8000–384000, and the recording must be ≤ 1 h. Checked before PortAudio opens. Verified by hand: each of these exits 2 with the usage text. There is no automated test, because the tool needs a duplex audio device. |

Q-6 was confirmed first. The new tests failed against a5ef58b (1 failure + 1 error in Python; C++ `non_finite_samples_stay_in_range` failed), see [`raw/before/unittest_security_regressions.txt`](security/raw/before/unittest_security_regressions.txt). They pass after the fix ([`raw/after/unittest.txt`](security/raw/after/unittest.txt), [`raw/after/make_test.txt`](security/raw/after/make_test.txt)).

Reviewed with no finding:

- **Front end** (`web/index.html`, `app.js`, `app.css`). Every DOM write goes through `textContent`, `replaceChildren` or the `h()` builder (`createElement` + `setAttribute`/`append` of strings). There is no `innerHTML`, `insertAdjacentHTML`, `document.write`, `eval` or string-to-code timer. Attribute names and event handlers come only from code. Device names (`<b>Mic</b>` in the tests) and release names are rendered as text. `localStorage` holds only the theme (`light`/`dark`, applied as a `data-theme` value) and the remembered device *names*, which are only compared with the device list. No credentials or tokens are stored. The page fits the CSP (`default-src 'none'; script-src 'self'; style-src 'self'; media-src 'self'; connect-src 'self'; form-action 'none'; …`): it has no inline `<script>`, `style=` attribute, `<style>` block, `javascript:` URL or inline handler. Styles set from JS use the CSSOM, which the CSP does not restrict, and the A/B form submit is handled in JS (`preventDefault`), so `form-action 'none'` does not break it. ZAP's CSP and XSS rules pass.
- **Engine argv** (`rtaudio.py`). The live form now exposes only the two device indices (ints 0–255, validated by `Param.coerce`). Everything else is fixed (`--seconds 0 --frames 32 --levels`, `--gain 1`, `--block-frames 32`). Arguments are still an argv list with no shell.
- **`--seconds 0` / `--levels` parsing** (`project2_live.cpp`, `project3_live.cpp`). Only a value that parses completely as zero (`0`, `0.0`) means "until stopped". Anything else still goes through `parse_number` (finite, positive, ≤ 86400). The live run stops on SIGINT (`/api/v1/live/stop`) or when the device stops.
- **`CallbackObserver`** (`components/project3/.../portaudio_device.{hpp,cpp}`). It is optional (null by default) and called only for accepted callbacks, with the device's own `frames × channels` buffers. The interface requires it to be real-time safe and to outlive the device. The only implementation (`MeterObserver`) does arithmetic on the lock-free meter. The P2 `MeteredCallback` and `TestLoop` wrappers are likewise allocation- and lock-free. The new `--test-*` options are range-checked.
- **Removed AHS releases and `upstream/` move**. All 17 `upstream/` files moved to `release/ahs/ahs-v7-minphase-c0291dd1e/upstream/` as pure renames (0 changed lines). The SHA-256 values of `resample.c`, `speex_resampler.h`, `arch.h` and `COPYING` match `provenance.json` (SpeexDSP `7a15878`). The release allow-list (`releases()`) and the C++ registry now list only passthrough and v7-minphase.

### Automated tools: project code

| ID | Tool | Severity | Location | Finding | Status | Rationale |
|---|---|---|---|---|---|---|
| B-1 | Bandit B404 | Low | `quencher/service.py:10`, `quencher/systems/rtaudio.py:18` | `import subprocess` | accepted | Running the C++ engine as a child process is the design. |
| B-2 | Bandit B603 | Low | `service.py:135`, `rtaudio.py:39,65,101` | subprocess without shell | accepted | Every call uses an argv list with `shell=False`. Executables are fixed paths under `rt-audio/build`. User input is limited to an allow-listed release name and numbers validated by `Param.coerce` (finite only, Q-3). |
| B-3 | Bandit B607 | Low | `rtaudio.py:39` | `make` started via `PATH` | accepted | Developer build step on the operator's own machine; no user input in the argv. |
| C-2 | Cppcheck useStlAlgorithm | Low | `components/project2/notebook/bridge.cpp:79`, `notebook/ahs_bridge.cpp:72,109`, `notebook/kcs_bridge.cpp:56`, `apps/loopback_latency.cpp:191,193` | raw loop could be an STL algorithm | accepted | Readability suggestion only. |
| C-3 | Cppcheck knownConditionTrueFalse | Low | `components/project2/include/.../engine_impl.hpp:96`, `components/project2/tests/project2_tests.cpp:302` | condition always true/false | accepted | Holds only for the test probe protocol whose `valid()` always returns true; other protocols validate. The test assertion is intentional. |
| C-4 | Cppcheck unusedStructMember | Low | `notebook/ahs_bridge.cpp:291` (`ProbeTap::pad`) | member never used | accepted | `pad` sizes the probe payload on purpose. |
| C-5 | Cppcheck unreadVariable / shadowFunction / useStlAlgorithm | Low | `release/kcs/kcs-v23-ce6237c12/pipeline.cpp:92,218,464` (9) | zero-initialised scratch variables, a shadowed name, a raw loop | accepted | Numerical routine ported line-for-line from the KCS reference; it is verified sample-exact against it (`kcs_v23_equiv`, `make test`), so it is left unchanged. |
| Z-1 | ZAP 10027 | Info | `/app.js` | "suspicious comment" (`… built from GET /api/v1/systems`) | accepted | The comment names a public, documented endpoint. |
| Z-2 | ZAP 10109 | Info | `/` | modern web application detected | accepted | Informational. |
| Z-3 | ZAP 100001 | Low | `/` (in the API scan) | unexpected Content-Type `text/html` | accepted | The API scan also requested `/`, which is the HTML UI; API routes return JSON. |
| Z-4 | ZAP 100000 | Info | `/api/v1/*` | client-error responses (143: 120 × 400, 16 × 404, 7 × 421) | accepted | Expected refusals of attack payloads: 400 (validation), 404, 421 (foreign Host on cloud-metadata probes). |

Semgrep, pip-audit and Gitleaks found nothing. All passive and active ZAP rules passed on the new front end and API, before and after the fix: XSS (reflected, persistent, DOM), SQL injection, CRLF injection, OS command injection, path traversal, anti-CSRF, header checks (CSP, anti-clickjacking, nosniff, server/X-Powered-By leaks), cookie rules (there are no cookies) and cloud-metadata probes.

### Third-party (vendored `rt-audio/release/*/upstream/`, not modified)

| ID | Tool | Severity | Location | Finding | Status | Justification |
|---|---|---|---|---|---|---|
| T-1 | Cppcheck selfAssignment | Medium (mapped from `warning`) | `release/ahs/ahs-v7-minphase-c0291dd1e/upstream/third_party/speexdsp/resample.c:366,477` | `sum = SATURATE32PSHR(sum, 15, 32767)` is `sum = sum` | third-party | With `FLOATING_POINT` (our build), SpeexDSP defines `SATURATE32PSHR(x,…)` as `(x)`. The line is a no-op by design, with no memory or security effect. The files must stay identical to SpeexDSP commit `7a15878` (SHA-256 in `provenance.json`, re-verified for this scan). |
| T-2 | Cppcheck style / information | Low / Info | `upstream/` (9: constParameterPointer, variableScope, redundantInitialization; 1 Info: toomanyconfigs) | style | third-party | Style only; vendored verbatim. |
| T-3 | Bandit B101 | Low | `release/kcs/.../upstream/scripts/item3_transient_v17.py`, `_v23.py` (4) | `assert` | third-party | Offline analysis scripts, never run by Quencher. |
| T-4 | Bandit B404/B603/B607/B101 | Low | `rt-audio/notebook/ahs_rt.py`, `kcs_rt.py`, `cpu_floor.py` (22); `components/project2/notebook/project2_demo.py` (3); `release/kcs/kcs-v23-ce6237c12/verify_equivalence.py` (5) | subprocess (compiler, bridges, test binaries), `assert` | accepted | rt-audio's build, bridge and verification glue. argv lists, no shell, no network or user-controlled paths: release names are allow-listed by the service before they reach the bridge. |

## Other changes made during this work

- [`tests/security/openapi.json`](../../tests/security/openapi.json): the `/live/start` example params now name the current live params (`input`, `output`). The removed `seconds` param would have been refused as unknown, so the API scan would only have exercised the refusal path.
- `rt-audio/Makefile`: `make test` now also builds and runs `build/level_meter_tests` (header-only; it needs no PortAudio).
- PortAudio: `files.portaudio.com` (used by `scripts/bootstrap_portaudio.sh`) was not reachable from this scan machine at first, so `make live` was built against Ubuntu's `portaudio19-dev` 19.6.0 through `pkg-config`. The engine code is the same; only the device library version differs from the 19.7.0 the bootstrap script pins.

## Reproduce

```bash
python3 -m pip install -r requirements.txt bandit semgrep pip-audit
(cd rt-audio && bash scripts/bootstrap_portaudio.sh && make component live && make test)
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
python3 -m unittest discover -s tests
bandit -r quencher tests scripts
bandit -r rt-audio -x rt-audio/build
semgrep scan --metrics=off --no-git-ignore --config p/python --config p/javascript --config p/owasp-top-ten --config p/secrets quencher web tests scripts
semgrep scan --metrics=off --no-git-ignore --config p/c --config p/owasp-top-ten --config p/secrets --config p/python --exclude rt-audio/build rt-audio
pip-audit -r requirements.txt
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --log-opts="--all" -v
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --no-git -v
CPPCHECK="cppcheck --enable=warning,style,performance,portability --std=c++20 --suppress=missingIncludeSystem \
  -I rt-audio/components/project2/include -I rt-audio/components/project3/include \
  -I rt-audio/release/ahs/include -I rt-audio/release/kcs/include -i rt-audio/build"
$CPPCHECK rt-audio/components rt-audio/apps rt-audio/notebook/ahs_bridge.cpp rt-audio/notebook/kcs_bridge.cpp
$CPPCHECK -i rt-audio/release/ahs/ahs-v7-minphase-c0291dd1e/upstream rt-audio/release
$CPPCHECK rt-audio/release/ahs/ahs-v7-minphase-c0291dd1e/upstream
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-baseline.py -t http://127.0.0.1:8765/ -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t http://127.0.0.1:8765/ -m 3 -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t "http://127.0.0.1:8765/files/p3_input.wav" -m 1 -I
```

ZAP must run with `--network host` so it reaches `127.0.0.1:8765` and sends an allowed `Host` header. The targeted `/files/` scan needs an offline run first (`POST /api/v1/offline` with `{"system": "p3", "source": "synthetic_sparse_clicks", "releases": ["passthrough"]}`), so that `p3_input.wav` exists. Cppcheck's text outputs were written with `--template='{file}:{line}:{column}: {severity}: {message} [{id}]'`. The "before" scans ran on a clean worktree of a5ef58b with the same commands.

## Limits

- pip-audit audits the newest NumPy/SciPy that satisfy `requirements.txt` (2.5.3 / 1.18.1 on the scan date). An install that resolves older versions should be re-audited.
- The live engine was not exercised by ZAP with real audio devices (the cloud machine has none). `/api/v1/live/start` was attacked and refused bad input. With valid input the engine starts and exits with code 1 (no audio device), reported through `GET /api/v1/live`. The `--levels` path (Q-6) is covered by the fake-engine and C++ unit tests, not by a real device.
- The real `testdata/` is not in the repository. Offline runs used the synthetic data from `scripts/make_synthetic_data.py`.
- Static tools do not prove absence of defects; the scan covers the code as of the date above.
