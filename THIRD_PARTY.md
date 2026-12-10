<center> <a href="THIRD_PARTY.md">ENG</a> / <a href="THIRD_PARTY_TW.md">zhTW</a> </center>

# Third-party components and sources

## Runtime dependencies

| Package | Tested version | License | Use | Source |
|---|---|---|---|---|
| NumPy | 2.4.3, 2.5.3 | BSD-3-Clause | Array math, float32 file I/O | NumPy project (USA, NumFOCUS) |
| SciPy | 1.17.1, 1.18.1 | BSD-3-Clause | WAV I/O, resampling | SciPy project (USA, NumFOCUS) |
| Python standard library | ≥ 3.10 | PSF-2.0 | HTTP server, CLI, process management | Python Software Foundation |

## Frontend

- No third-party JavaScript/CSS libraries, no CDN, no web fonts, no external requests. Fonts are the operating system's own.
- `web/icon.svg` was drawn for this project.
- All frontend and backend code was written for this project; no external templates or code snippets are used.

## rt-audio (C++, `rt-audio/` in this repo)

| Component | License | Source | Notes |
|---|---|---|---|
| PortAudio 19.7.0 | MIT (SPDX `MIT`; the "PortAudio License" is the MIT text plus non-binding requests to send back modifications). Copyright (c) 1999-2006 Ross Bencina and Phil Burk | portaudio.com | Downloaded at build time by `scripts/bootstrap_portaudio.sh` with SHA-256 check; statically linked into `project2_live`/`project3_live`; not in git. License text: `LICENSE.txt` in the archive |
| ALSA `libasound` (Linux only) | LGPL-2.1-or-later | alsa-project.org | Operating-system library that PortAudio uses on Linux; dynamically linked, not redistributed. macOS uses the system Core Audio framework |
| SpeexDSP (resampler: `resample.c`, `speex_resampler.h`, `arch.h`) | BSD-3-Clause. Copyright Xiph.Org Foundation, Jean-Marc Valin, Thorvald Natvig and others (`COPYING`) | Xiph.Org (github.com/xiph/speexdsp, commit `7a15878`) | Kept verbatim under the AHS release's `upstream/third_party/speexdsp/` with `COPYING` and SHA-256 per file in `provenance.json`; no modifications |
| AHS, KCS algorithm sources | Per each release's `PROVENANCE.md` | Project-internal AHS / KCS repos | `upstream/` copied verbatim |
| SPSC ring buffer | Project-internal | Derived from quant-architect, noted in `detail/spsc_ring.hpp` | |

## Test and scan tools (development only, not part of the deliverable)

| Tool | License | Use |
|---|---|---|
| Playwright 1.63.0 (+ Chromium, Firefox, WebKit builds) | Apache-2.0 (Microsoft) | Browser compatibility test, `tests/browser/` |
| Bandit | Apache-2.0 (PyCQA) | Python static analysis |
| Semgrep Community Edition | LGPL-2.1 (Semgrep Inc.) | Static analysis |
| pip-audit | Apache-2.0 (PyPA) | Dependency vulnerability audit |
| Gitleaks | MIT | Secret scanning |
| Cppcheck | GPL-3.0-or-later | C/C++ static analysis |
| OWASP ZAP | Apache-2.0 (OWASP / Checkmarx) | Web vulnerability scanning |

These run only on a developer or CI machine; nothing from them is shipped. See [docs/reports/SECURITY_SCAN.md](docs/reports/SECURITY_SCAN.md).

## Contract checks

- No packages, services, components or CDNs from mainland-China vendors.
- No hard-coded passwords, keys or tokens (Quencher needs no credentials); confirmed by Gitleaks and Semgrep `p/secrets` over the full git history and source ([SECURITY_SCAN.md](docs/reports/SECURITY_SCAN.md)).
- Licenses above were checked on 2026-12-10 against the license files shipped with each component (PortAudio `LICENSE.txt`, SpeexDSP `COPYING`).
