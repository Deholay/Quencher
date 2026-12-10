<center> <a href="README.md">ENG</a> / <a href="README_TW.md">zhTW</a> </center>

# 瀏覽器相容性測試

重跑方式：先以測試資料啟動伺服器，再執行測試（Playwright 1.63.0）：

```bash
python3 scripts/make_synthetic_data.py
python3 -m quencher serve --port 8765 &
cd tests/browser && npm install && npx playwright install chromium firefox webkit msedge && npm test
```

- `BROWSERS=chromium,webkit npm test` 可限定瀏覽器；`QUENCHER_URL` 可指向其他連接埠。
- 結果寫入 `docs/reports/browser/results.json` 並附截圖；測試紀錄見 [docs/reports/BROWSER_TEST_TW.md](../../docs/reports/BROWSER_TEST_TW.md)。
- 任一檢查失敗時結束碼為 1。未安裝 Edge 時 `msedge` 會被略過（並記錄為略過）。
