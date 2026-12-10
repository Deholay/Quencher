<center> <a href="THIRD_PARTY.md">ENG</a> / <a href="THIRD_PARTY_TW.md">zhTW</a> </center>

# Third-party components and sources

## Runtime dependencies

| Package | Tested version | License | Use | Source |
|---|---|---|---|---|
| NumPy | 2.4.3 | BSD-3-Clause | Array math, float32 file I/O | NumPy project (USA, NumFOCUS) |
| SciPy | 1.17.1 | BSD-3-Clause | WAV I/O, resampling | SciPy project (USA, NumFOCUS) |
| Python standard library | ≥ 3.10 | PSF-2.0 | HTTP server, CLI, process management | Python Software Foundation |

## Frontend

- No third-party JavaScript/CSS libraries, no CDN, no web fonts, no external requests. Fonts are the operating system's own.
- `web/icon.svg` was drawn for this project.
- All frontend and backend code was written for this project; no external templates or code snippets are used.

## rt-audio (C++, `rt-audio/` in this repo)

| Component | License | Source | Notes |
|---|---|---|---|
| PortAudio 19.7.0 | MIT-style (PortAudio License) | portaudio.com | Downloaded at build time with SHA-256 check; not in git |
| SpeexDSP (resampler) | BSD-3-Clause | Xiph.Org | Kept verbatim under the AHS release's `upstream/third_party/` |
| AHS, KCS algorithm sources | Per each release's `PROVENANCE.md` | Project-internal AHS / KCS repos | `upstream/` copied verbatim |
| SPSC ring buffer | Project-internal | Derived from quant-architect, noted in `detail/spsc_ring.hpp` | |

## Contract checks

- No packages, services, components or CDNs from mainland-China vendors.
- No hard-coded passwords, keys or tokens (Quencher needs no credentials).
