<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# Browser compatibility test

Rerun: start the server with test data, then run the test (Playwright 1.63.0):

```bash
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
cd tests/browser && npm install && npx playwright install chromium firefox webkit msedge && npm test
```

- `BROWSERS=chromium,webkit npm test` limits the browsers; `QUENCHER_URL` points at another port.
- Results go to `docs/reports/browser/results.json` with screenshots; the record is [docs/reports/BROWSER_TEST.md](../../docs/reports/BROWSER_TEST.md).
- Exit code 1 if any check fails. `msedge` is skipped (recorded as skipped) if Edge is not installed.
