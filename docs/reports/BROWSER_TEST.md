<center> <a href="BROWSER_TEST.md">ENG</a> / <a href="BROWSER_TEST_TW.md">zhTW</a> </center>

# Browser compatibility and responsive layout test record

**Result: all 172 checks pass in all four browser engines at all three viewports.** That is 4 browsers × 3 viewports × 14 checks, plus a device-API failure check per browser.

| | |
|---|---|
| Date | 2026-12-10 |
| Test | [`tests/browser/compat.test.js`](../../tests/browser/compat.test.js) (Playwright 1.63.0, headless) |
| OS | Ubuntu 24.04.5 LTS, Linux 6.18, x86_64 (cloud container, no audio hardware) |
| Server | `python3 -m quencher serve --port 8765` (Quencher 0.1.0), rt-audio built from this repo, PortAudio 19.7.0 |
| Test data | synthetic, from [`scripts/make_synthetic_data.py`](../../scripts/make_synthetic_data.py) (`data/p2/synthetic_voice.wav`, `data/p3/synthetic_sparse_clicks/`) |
| Raw results | [`browser/results.json`](browser/results.json); screenshots in [`browser/`](browser/) |

## Results

| Browser | Version | Engine | OS | Viewport | Result | Issues |
|---|---|---|---|---|---|---|
| Google Chrome (Chromium) | 158.0.8127.88 | Blink | Ubuntu 24.04 | 1280×800 | Pass (14/14) | – |
| Google Chrome (Chromium) | 158.0.8127.88 | Blink | Ubuntu 24.04 | 768×1024 | Pass (14/14) | – |
| Google Chrome (Chromium) | 158.0.8127.88 | Blink | Ubuntu 24.04 | 375×812 | Pass (14/14) | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 1280×800 | Pass (14/14) | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 768×1024 | Pass (14/14) | – |
| Mozilla Firefox | 155.0 | Gecko | Ubuntu 24.04 | 375×812 | Pass (14/14) | – |
| Safari engine (WebKit) | 26.6 | WebKit | Ubuntu 24.04 | 1280×800 | Pass (14/14) | see note 1 |
| Safari engine (WebKit) | 26.6 | WebKit | Ubuntu 24.04 | 768×1024 | Pass (14/14) | see note 1 |
| Safari engine (WebKit) | 26.6 | WebKit | Ubuntu 24.04 | 375×812 | Pass (14/14) | see notes 1, 2 |
| Microsoft Edge (stable) | 158.0.4370.61 | Blink | Ubuntu 24.04 | 1280×800 | Pass (14/14) | – |
| Microsoft Edge (stable) | 158.0.4370.61 | Blink | Ubuntu 24.04 | 768×1024 | Pass (14/14) | – |
| Microsoft Edge (stable) | 158.0.4370.61 | Blink | Ubuntu 24.04 | 375×812 | Pass (14/14) | – |
| all four | as above | | Ubuntu 24.04 | 1280×800, `/api/v1/devices` forced to HTTP 500 | Pass (1/1 each) | – |

## What each run checks

1. Page loads and the API connects (status pill shows 已連線).
2. No horizontal overflow (`document.documentElement.scrollWidth <= innerWidth`) on first load, after P3 results, after P2 results and on the Live tab.
3. P3 offline A/B (input, passthrough, KCS v23, clean reference) renders 4 tracks. Every track's waveform canvas has drawn pixels.
4. A rendered `/files/*.wav` (16-bit PCM, 48 kHz) loads in an `<audio>` element (`loadedmetadata`, duration 6.00 s). This includes WebKit.
5. Keyboard: `2` then `1` switch the active track; `Space` toggles play/pause and back.
6. P2 offline A/B (source, passthrough, AHS v7) renders 3 tracks with drawn canvases. System switch P2/P3 is exercised by these two runs.
7. Theme toggle changes `data-theme`, the page background and the saved `localStorage` value, and toggles back.
8. Live tab renders the release's parameter form (input, output, seconds, frames, gain, latency) and the device selects. This machine has no audio devices, so the list is empty, the selects offer "系統預設" (system default) and a note says no device was found.
9. No console errors or uncaught page errors during the whole run.
10. Separate run: `/api/v1/devices` is forced to return HTTP 500. The Live form must still render with system-default devices and show "無法列出裝置（…），將使用系統預設。"

## Defects found and fixed

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | `web/app.js` `loadDevices` | If `/api/v1/devices` failed, `state.devices` stayed `null`. The device selects then showed "載入中…" (loading) forever, and the error went to `#liveErr`, which is cleared when the system is switched. | A failed or empty list now falls back to `[]` (system default devices), and the reason is shown in a new `#devNote` status line. Check 10 covers it. |
| 2 | `web/app.js` `select` | Switching tracks quickly (`2` then `1` before the first WAV loaded) left the first track's pending seek handler attached. It would then fire for the second source with the wrong position. | The pending handler is removed before a new source is set. |

## Notes and limitations

1. **WebKit on Linux is not Safari.** The WebKit test uses Playwright's WebKit build (26.6) on Linux. It has the same layout, JavaScript and CSP engine as Safari, but not Apple's media stack, fonts or macOS/iOS integration. Real Safari on macOS and iOS should be spot-checked by hand before delivery: load the page, run one P3 A/B, play a track, switch with `1`/`2`.
2. On the 375×812 WebKit screenshots, the play bar (`.transport`) appears over a track. The bar is `position: sticky; bottom: 0` by design. WebKit's full-page screenshot draws it where it sits in the 812-px-high viewport, and in the browser it stays pinned to the bottom of the screen while the list scrolls.
3. While taking a screenshot, Playwright injects a stylesheet into the page. WebKit logs a CSP refusal for it, which is our `style-src 'self'` working as intended. The test ignores console output only during screenshots. No CSP violation occurs from the application itself.
4. **Live audio was not tested.** The cloud machine has no microphone or speaker, so live start/stop with real devices, the live stat cards and actual audio playback could not be tested. Playback is checked up to "the browser decoded the WAV and the player state toggles"; nothing was heard. These need a manual test on a machine with audio hardware.
5. Edge contacted `www.bing.com` and `edge.microsoft.com` on its own (browser services). Those requests come from the browser, not the page; the page's CSP allows `connect-src 'self'` only.
6. Viewports are emulated by window size (no touch emulation, so the run is the same across engines; Firefox has no mobile emulation mode).

## Screenshots

`browser/<browser>_<viewport>_<screen>.png`, where browser is `chromium`, `firefox`, `webkit` or `msedge`; viewport is `1280x800`, `768x1024` or `375x812`; and screen is `p3_offline`, `p2_offline` or `live`. Examples: [Chrome 1280×800 P3](browser/chromium_1280x800_p3_offline.png), [Firefox 768×1024 P2](browser/firefox_768x1024_p2_offline.png), [WebKit 375×812 Live](browser/webkit_375x812_live.png), [Edge 375×812 P3](browser/msedge_375x812_p3_offline.png).

## Rerun

See [`tests/browser/README.md`](../../tests/browser/README.md).
