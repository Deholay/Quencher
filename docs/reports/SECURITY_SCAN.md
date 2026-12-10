<center> <a href="SECURITY_SCAN.md">ENG</a> / <a href="SECURITY_SCAN_TW.md">zhTW</a> </center>

# Security scan report

**Result: no Medium or High finding remains open in project code.** Three Medium and two Low issues came from manual review. The automated scanners did not find them. Three Mediums and one Low are fixed, each with a regression test, and the other Low is accepted. All tool findings in project code are Low or Informational, and each is accepted with a rationale below. One Medium-mapped tool finding (SpeexDSP `resample.c`) sits in vendored third-party code, which must stay byte-identical; it is harmless and documented as third-party.

| | |
|---|---|
| Date | 2026-12-10 (before and after scans the same day) |
| Commit scanned | `main` at 7312562 (before), and the commit that adds this report (after) |
| Environment | Ubuntu 24.04.5 LTS (Linux 6.18, x86_64), Python 3.13.18, GCC 13.3, Docker 29.9 |
| Raw outputs | [`security/raw/before/`](security/raw/before/) and [`security/raw/after/`](security/raw/after/) |

## Tools

| Tool | Version | Type | Scope |
|---|---|---|---|
| Bandit | 1.9.4 | Python SAST | `quencher/ tests/ scripts/` (ours); rt-audio Python glue and vendored scripts separately |
| Semgrep CE | 1.189.0 | Multi-language SAST, rulesets `p/python p/javascript p/owasp-top-ten p/secrets` (+ `p/c` for rt-audio) | `quencher/ web/ tests/ scripts/` (27 files); all of `rt-audio/` sources incl. `upstream/` (126 files) |
| pip-audit | 2.10.1 | Dependency CVEs (PyPI advisory DB / OSV) | `requirements.txt` |
| Gitleaks | 8.30.1 (Docker `zricethezav/gitleaks`) | Secret scan | full git history of all refs (21 commits) and the current working tree |
| Cppcheck | 2.13.0 | C/C++ static analysis, `--enable=warning,style,performance,portability` | `rt-audio/components`, `rt-audio/apps`, `rt-audio/notebook/*.cpp`; release wrapper code in `rt-audio/release/` (not `upstream/`); `upstream/` separately as third-party |
| OWASP ZAP | 2.17.1 (Docker `zaproxy/zap-stable`, `--network host`) | DAST | `zap-baseline.py` and `zap-full-scan.py` (spider + active scan) on `http://127.0.0.1:8765/`; `zap-api-scan.py` (active) on every `/api/v1` endpoint from [`tests/security/openapi.json`](../../tests/security/openapi.json); a targeted active scan on `/files/p3_input.wav` (path traversal) |
| Manual review | – | OWASP Top 10 review of `quencher/api.py`, `service.py`, `systems/`, `web/app.js` | request parsing, input validation, subprocess use, DOM writes |

Severity scale: tools' own levels. Cppcheck has none, so `error` → High, `warning` → Medium, `style/performance/portability` → Low. Manual findings are rated by impact on the loopback-only console.

## Before / after counts

| Tool (scope) | Before H / M / L / Info | After H / M / L / Info |
|---|---|---|
| Manual review (ours) | 0 / 3 / 2 / 0 | **0 / 0 / 0 open** (3 M + 1 L fixed, 1 L accepted) |
| Bandit (ours) | 0 / 0 / 7 / 0 | 0 / 0 / 7 / 0 (accepted) |
| Semgrep (ours, 27 files) | 0 | 0 |
| Semgrep (rt-audio incl. upstream, 126 files) | 0 | 0 |
| pip-audit | 0 vulnerabilities | 0 vulnerabilities |
| Gitleaks (history + working tree) | 0 leaks | 0 leaks |
| Cppcheck (ours: components, apps, bridges) | 0 / 0 / 9 / 0 | 0 / 0 / 7 / 0 (2 fixed, 7 accepted) |
| Cppcheck (ours: release wrappers) | 0 / 0 / 10 / 0 | 0 / 0 / 10 / 0 (accepted) |
| ZAP baseline | 0 / 0 / 0 / 2 | 0 / 0 / 0 / 2 |
| ZAP full scan | 0 / 0 / 0 / 2 | 0 / 0 / 0 / 2 |
| ZAP API scan | 0 / 0 / 1 / 1 | 0 / 0 / 1 / 1 |
| ZAP targeted `/files/` scan | – | 0 / 0 / 0 / 2 (Path Traversal: PASS) |
| *Third-party:* Cppcheck on `upstream/` | 0 / 2 / 10 / 0 | 0 / 2 / 10 / 0 (third-party) |
| *Third-party + glue:* Bandit on rt-audio Python | 0 / 0 / 26 / 0 | 0 / 0 / 26 / 0 |

## Findings

Status: **fixed** (code changed, regression test added), **accepted** (risk accepted with rationale), **third-party** (vendored code that must stay byte-identical).

### Manual review (project code)

| ID | Severity | Location | Finding | Status | Fix / rationale |
|---|---|---|---|---|---|
| Q-1 | Medium | `quencher/api.py` `_json_body` | A negative `Content-Length` (e.g. `-1`) passed the `> MAX_BODY` check, and `rfile.read(-1)` then read until EOF: no body-size limit, thread held open (CWE-770/400). | fixed | `Content-Length` must be all digits, else 400. Test `test_negative_content_length_refused`. |
| Q-2 | Medium | `quencher/api.py` `_dispatch` | `Transfer-Encoding: chunked` bodies, and bodies sent to routes that do not read one (e.g. GET with `Content-Length`), stayed in the socket and were parsed as the next request on the keep-alive connection (request desync, CWE-444). | fixed | Any `Transfer-Encoding` is refused with 400. A body the route did not read closes the connection. Tests `test_chunked_body_refused`, `test_unread_body_closes_connection`. |
| Q-3 | Medium | `quencher/systems/base.py` `Param.coerce`, `quencher/api.py` | Python's `json` accepts `NaN`/`Infinity`. `NaN` fails every `<`/`>` comparison, so it passed the `[lo, hi]` check and reached the engine command line (e.g. `--seconds nan`). `Infinity` for an int param raised `OverflowError` (500), and deeply nested JSON raised `RecursionError` (500) (CWE-20/1284). | fixed | JSON constants are rejected (`parse_constant`). `coerce` rejects bool, non-finite and overflowing values. `RecursionError` gives 400. Tests `test_non_finite_numbers_refused`, `test_param_coerce_rejects_non_finite_and_bool`, `test_deep_json_is_400`. |
| Q-4 | Low | `quencher/api.py` handler | No socket timeout: a client that never finished its request held a server thread forever (slowloris, CWE-400). Loopback-only, so local attackers only. | fixed | 30 s socket timeout (`serve(..., timeout=)`). Test `IdleTimeoutTest`. |
| Q-5 | Low | `quencher/api.py` `_dispatch` (500) | Engine/build failures return the error text (may include local paths or compiler stderr) (CWE-209). | accepted | The API is loopback-only and serves the operator at the same machine, who needs the message to diagnose the engine; no secrets exist in the process. |

All of Q-1 to Q-4 were confirmed first. The new tests failed against the old code (7 failures/errors, [`raw/before/unittest_security_regressions.txt`](security/raw/before/unittest_security_regressions.txt)) and pass after the fix.

### Automated tools: project code

| ID | Tool | Severity | Location | Finding | Status | Rationale |
|---|---|---|---|---|---|---|
| B-1 | Bandit B404 | Low | `quencher/service.py:10`, `quencher/systems/rtaudio.py:18` | `import subprocess` | accepted | Running the C++ engine as a child process is the design. |
| B-2 | Bandit B603 | Low | `service.py:131`, `rtaudio.py:39,65,97` | subprocess without shell | accepted | Every call uses an argv list with `shell=False`. Executables are fixed paths under `rt-audio/build`. User input is limited to an allow-listed release name and numbers validated by `Param.coerce` (now finite-only, Q-3). |
| B-3 | Bandit B607 | Low | `rtaudio.py:39` | `make` started via `PATH` | accepted | Developer build step on the operator's own machine; no user input in the argv. |
| C-1 | Cppcheck unusedVariable | Low | `rt-audio/notebook/ahs_bridge.cpp:224` (`mid`), `kcs_bridge.cpp:270` (`over`) | unused locals | fixed | Removed. |
| C-2 | Cppcheck style | Low | `components/project2/notebook/bridge.cpp:79`, `notebook/ahs_bridge.cpp:72,109`, `notebook/kcs_bridge.cpp:56` | `useStlAlgorithm` | accepted | Readability suggestion only. |
| C-3 | Cppcheck knownConditionTrueFalse | Low | `components/project2/include/.../engine_impl.hpp:96`, `components/project2/tests/project2_tests.cpp:302` | condition always true/false | accepted | Holds only for the test probe protocol whose `valid()` always returns true; other protocols validate. The test assertion is intentional. |
| C-4 | Cppcheck unusedStructMember | Low | `notebook/ahs_bridge.cpp:291` (`ProbeTap::pad`), `release/ahs/ahs-v7-split-c0291dd1e/split.cpp:56` (`tap_capacity`) | member never used | accepted | `pad` sizes the probe payload on purpose; `tap_capacity` is read by the `Engine<Protocol>` template (cppcheck does not follow it). |
| C-5 | Cppcheck unreadVariable / shadowFunction / useStlAlgorithm | Low | `release/kcs/kcs-v23-ce6237c12/pipeline.cpp:92,218,464` | zero-initialised scratch variables, a shadowed name, a raw loop | accepted | Numerical routine ported line-for-line from the KCS reference; it is verified sample-exact against it (`kcs_v23_equiv`, `make test`), so it is left unchanged. |
| Z-1 | ZAP 10027 | Info | `/app.js` | "suspicious comment" (`… GET /api/v1/systems`) | accepted | The comment names a public, documented endpoint. |
| Z-2 | ZAP 10109 | Info | `/` | modern web application detected | accepted | Informational. |
| Z-3 | ZAP 100001 | Low | `/` (in the API scan) | unexpected Content-Type `text/html` | accepted | The API scan also requested `/`, which is the HTML UI; API routes return JSON. |
| Z-4 | ZAP 100000 | Info | `/api/v1/*` | client-error responses | accepted | Expected refusals of attack payloads: 400 (validation), 404, 421 (foreign Host on cloud-metadata probes). |

Semgrep, pip-audit and Gitleaks found nothing. All passive and active ZAP rules passed: XSS (reflected, persistent, DOM), SQL injection, CRLF injection, OS command injection, path traversal, anti-CSRF, header checks (CSP, anti-clickjacking, nosniff, server/X-Powered-By leaks), cookie rules (there are no cookies) and cloud-metadata probes.

### Third-party (vendored `rt-audio/release/*/upstream/`, not modified)

| ID | Tool | Severity | Location | Finding | Status | Justification |
|---|---|---|---|---|---|---|
| T-1 | Cppcheck selfAssignment | Medium (mapped from `warning`) | `release/ahs/ahs-v7-c0291dd1e/upstream/third_party/speexdsp/resample.c:366,477` | `sum = SATURATE32PSHR(sum, 15, 32767)` is `sum = sum` | third-party | With `FLOATING_POINT` (our build), SpeexDSP defines `SATURATE32PSHR(x,…)` as `(x)`. The line is a no-op by design, with no memory or security effect. The files must stay identical to SpeexDSP commit `7a15878` (SHA-256 in `provenance.json`). |
| T-2 | Cppcheck style | Low | `upstream/` (10: constParameterPointer, variableScope, redundantInitialization) | style | third-party | Style only; vendored verbatim. |
| T-3 | Bandit B101 | Low | `upstream/scripts/item3_transient_v17.py`, `_v23.py` (4) | `assert` | third-party | Offline analysis scripts, never run by Quencher. |
| T-4 | Bandit B404/B603/B607/B101 | Low | `rt-audio/notebook/ahs_rt.py`, `kcs_rt.py`, `cpu_floor.py` (22) | subprocess (compiler, bridges), one `assert` | accepted | rt-audio's build/bridge glue. argv lists, no shell, no network or user-controlled paths: release names are allow-listed by the service before they reach the bridge. |

## Other changes made during this work

- `rt-audio/components/project2/include/rt_audio/project2/detail/spsc_ring.hpp`: GCC 13 reports a false `-Wstringop-overflow` in `try_push` (the index is always masked into `slots_`), which broke the `-Werror` build on Linux. It is silenced for that one function, on GCC only, with a comment. Clang/macOS is unaffected.
- `web/app.js`: device listing failures no longer leave the Live form stuck on "載入中…"; see [BROWSER_TEST.md](BROWSER_TEST.md).

## Reproduce

```bash
python3 -m pip install -r requirements.txt bandit semgrep pip-audit
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
python3 -m unittest discover -s tests
bandit -r quencher tests scripts
semgrep scan --metrics=off --no-git-ignore --config p/python --config p/javascript --config p/owasp-top-ten --config p/secrets quencher web tests scripts
pip-audit -r requirements.txt
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:latest detect --source /repo --log-opts="--all" -v
cppcheck --enable=warning,style,performance,portability --std=c++20 --suppress=missingIncludeSystem \
  -I rt-audio/components/project2/include -I rt-audio/components/project3/include \
  -I rt-audio/release/ahs/include -I rt-audio/release/kcs/include -i rt-audio/build \
  rt-audio/components rt-audio/apps rt-audio/notebook/ahs_bridge.cpp rt-audio/notebook/kcs_bridge.cpp
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-baseline.py -t http://127.0.0.1:8765/ -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-full-scan.py -t http://127.0.0.1:8765/ -m 3 -I
docker run --rm --network host -v "$PWD/tests/security:/zap/wrk" zaproxy/zap-stable zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -I
```

ZAP must run with `--network host` so it reaches `127.0.0.1:8765` and sends an allowed `Host` header. The exact options used for each raw file are in its header or log.

## Limits

- pip-audit audits the newest NumPy/SciPy that satisfy `requirements.txt` (2.5.3 / 1.18.1 on the scan date). An install that resolves older versions should be re-audited.
- The live engine was not exercised by ZAP with real audio devices (the cloud machine has none); `/api/v1/live/start` was attacked and refused bad input; with valid input the engine starts and exits with code 1 (no audio device), reported through `GET /api/v1/live`.
- Static tools do not prove absence of defects; the scan covers the code as of the date above.
