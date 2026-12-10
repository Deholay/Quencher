// Browser compatibility + responsive test for the Quencher web console.
//
//   python3 -m quencher serve --port 8765          # in another terminal, with data/p2, data/p3
//   node tests/browser/compat.test.js              # all browsers
//   BROWSERS=chromium,webkit node tests/browser/compat.test.js
//
// Browsers: chromium (Chrome), firefox, webkit (Safari engine), msedge (Microsoft Edge,
// if installed). Results go to docs/reports/browser/results.json, screenshots next to it.
// Exit code 1 if any check fails.
"use strict";

const fs = require("fs");
const path = require("path");
const { chromium, firefox, webkit } = require("playwright");

const BASE = process.env.QUENCHER_URL || "http://127.0.0.1:8765/";
const OUT = path.resolve(__dirname, "../../docs/reports/browser");
const VIEWPORTS = [[1280, 800], [768, 1024], [375, 812]];
const ENGINES = {
  chromium: { type: chromium, opts: {}, label: "Chrome (Chromium)" },
  firefox: { type: firefox, opts: {}, label: "Firefox" },
  webkit: { type: webkit, opts: {}, label: "Safari engine (WebKit)" },
  msedge: { type: chromium, opts: { channel: "msedge" }, label: "Microsoft Edge" },
};
const WANT = (process.env.BROWSERS || Object.keys(ENGINES).join(",")).split(",");
const P2_RELEASES = ["passthrough", "v7-minphase-c0291dd1e"];

async function check(results, name, fn) {
  try { const note = await fn(); results.push({ name, ok: true, note: note || "" }); }
  catch (e) { results.push({ name, ok: false, note: String(e.message || e).split("\n")[0] }); }
}
function assert(cond, msg) { if (!cond) throw new Error(msg); }

// Pixels drawn on every track canvas (non-transparent alpha somewhere).
const CANVAS_DRAWN = () => [...document.querySelectorAll("canvas.wave")].map((c) => {
  const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
  for (let i = 3; i < d.length; i += 4) if (d[i]) return true;
  return false;
});

// Load a WAV the way the app does (an <audio> element) and report whether it decodes.
const WAV_LOADS = (url) => new Promise((resolve) => {
  const a = new Audio();
  const done = (ok, why) => resolve({ ok, why, duration: a.duration, canPlay: a.canPlayType("audio/wav") });
  a.addEventListener("loadedmetadata", () => done(true, "loadedmetadata"), { once: true });
  a.addEventListener("error", () => done(false, `MediaError ${a.error && a.error.code}`), { once: true });
  setTimeout(() => done(false, "timeout"), 15000);
  a.src = url;
});

// The A/B drawer covers the page with a scrim: close it to reach the top bar.
async function setDrawer(page, open) {
  if ((await page.getAttribute("#abOpen", "aria-expanded")) === String(open)) return;
  await page.click(open ? "#abOpen" : "#abClose");
  await page.waitForTimeout(400); // slide transition
}

async function runOffline(page, sysId, releases) {
  await setDrawer(page, false);
  await page.click(`#systems button:nth-child(${sysId === "p2" ? 1 : 2})`);
  await setDrawer(page, true);
  await page.waitForFunction(() => document.querySelector("#source").options.length > 0);
  if (releases) {
    await page.$$eval("#rels input", (els, want) => els.forEach((e) => { e.checked = want.includes(e.value); }), releases);
  }
  const resp = page.waitForResponse((r) => r.url().endsWith("/api/v1/offline"), { timeout: 180000 });
  await page.click("#run");
  const r = await resp;
  assert(r.status() === 200, `/offline HTTP ${r.status()}`);
  await page.waitForSelector("#tracks .track");
  await page.waitForTimeout(300); // requestAnimationFrame draw
  return (await r.json()).tracks;
}

async function testViewport(browser, key, [w, h]) {
  const results = [];
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const errors = [];
  // Playwright injects a stylesheet while it takes a screenshot; WebKit reports our CSP
  // refusing it. That is the test tool, not the app, so console output during shots is ignored.
  let shooting = false;
  page.on("console", (m) => { if (m.type() === "error" && !shooting) errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));
  const shot = async (name) => {
    shooting = true;
    try { await page.screenshot({ path: path.join(OUT, `${key}_${w}x${h}_${name}.png`), fullPage: true }); }
    finally { await page.waitForTimeout(100); shooting = false; }
  };

  await check(results, "load + API connected", async () => {
    await page.goto(BASE);
    await page.waitForFunction(() => document.querySelector("#conn").classList.contains("ok"), null, { timeout: 15000 });
  });
  const overflow = async (where) => {
    const o = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
    assert(o.sw <= o.iw, `${where}: scrollWidth ${o.sw} > innerWidth ${o.iw}`);
    return `${where}: ${o.sw} <= ${o.iw}`;
  };
  await check(results, "no horizontal overflow (initial)", () => overflow("initial"));

  let tracks = [];
  await check(results, "P3 offline A/B renders tracks", async () => {
    tracks = await runOffline(page, "p3", null);
    const n = await page.$$eval("#tracks .track", (e) => e.length);
    assert(n === tracks.length && n >= 3, `rendered ${n} of ${tracks.length}`);
    return `${n} tracks`;
  });
  await check(results, "P3 canvases drawn", async () => {
    const drawn = await page.evaluate(CANVAS_DRAWN);
    assert(drawn.length && drawn.every(Boolean), `drawn=${JSON.stringify(drawn)}`);
  });
  await check(results, "WAV /files/*.wav loads in <audio>", async () => {
    const r = await page.evaluate(WAV_LOADS, tracks[1].url);
    assert(r.ok, `${r.why}; canPlayType=${r.canPlay}`);
    return `duration ${r.duration.toFixed(2)} s, canPlayType("audio/wav")="${r.canPlay}"`;
  });
  await check(results, "keyboard 1-9 selects track", async () => {
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press("2");
    await page.waitForSelector('.track.active[data-i="1"]', { timeout: 5000 });
    await page.keyboard.press("1");
    await page.waitForSelector('.track.active[data-i="0"]', { timeout: 5000 });
  });
  await check(results, "Space toggles play/pause", async () => {
    await page.waitForTimeout(500); // let the selected WAV load
    const before = await page.getAttribute("#playPause", "aria-label");
    await page.keyboard.press(" ");
    await page.waitForFunction((b) => document.querySelector("#playPause").getAttribute("aria-label") !== b, before, { timeout: 5000 });
    await page.keyboard.press(" ");
    await page.waitForFunction((b) => document.querySelector("#playPause").getAttribute("aria-label") === b, before, { timeout: 5000 });
  });
  await check(results, "no horizontal overflow (P3 results)", () => overflow("P3 results"));
  await shot("p3_offline");

  await check(results, "P2 offline A/B renders tracks", async () => {
    tracks = await runOffline(page, "p2", P2_RELEASES);
    const drawn = await page.evaluate(CANVAS_DRAWN);
    assert(drawn.length === P2_RELEASES.length + 1 && drawn.every(Boolean), `drawn=${JSON.stringify(drawn)}`);
    return `${drawn.length} tracks drawn`;
  });
  await check(results, "no horizontal overflow (P2 results)", () => overflow("P2 results"));
  await shot("p2_offline");

  await check(results, "theme toggle", async () => {
    await setDrawer(page, false);
    const before = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
    await page.click("#theme");
    const after = await page.evaluate(() => ({ t: document.documentElement.dataset.theme, bg: getComputedStyle(document.body).backgroundColor,
                                               saved: localStorage.getItem("quencher.theme") }));
    assert(after.t && after.saved === after.t && after.bg !== before, JSON.stringify(after));
    await page.click("#theme");
    return `${before} -> ${after.bg} (${after.t})`;
  });

  await check(results, "Live view renders device pickers", async () => {
    await page.waitForFunction(() => document.querySelectorAll("#params [name]").length > 0);
    await page.waitForFunction(() => ![...document.querySelectorAll("#params select option")].some((o) => o.textContent === "載入中…"),
      null, { timeout: 10000 });
    const info = await page.evaluate(() => ({ params: [...document.querySelectorAll("#params [name]")].map((e) => e.name),
      note: document.querySelector("#devNote").textContent, err: document.querySelector("#liveErr").textContent }));
    return `params=${info.params.join(",")}; devNote="${info.note}"${info.err ? `; liveErr="${info.err}"` : ""}`;
  });
  await check(results, "no horizontal overflow (Live)", () => overflow("Live"));
  await shot("live");

  await check(results, "no console errors", async () => {
    assert(!errors.length, errors.join(" | "));
  });
  await ctx.close();
  return results;
}

// /api/v1/devices failing must leave a usable form (system-default devices) and a message.
async function testDevicesError(browser) {
  const results = [];
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  await page.route("**/api/v1/devices", (r) => r.fulfill({ status: 500, contentType: "application/json",
    body: JSON.stringify({ error: { code: 500, message: "no live engine is built" } }) }));
  await check(results, "devices API error handled gracefully", async () => {
    await page.goto(BASE);
    await page.waitForFunction(() => document.querySelector("#conn").classList.contains("ok"));
    await page.waitForFunction(() => document.querySelector("#devNote").textContent.includes("無法列出裝置"), null, { timeout: 10000 });
    const opts = await page.$$eval("#params select option", (o) => o.map((x) => x.textContent));
    assert(opts.length && !opts.includes("載入中…"), `options=${JSON.stringify(opts)}`);
    return await page.textContent("#devNote");
  });
  await ctx.close();
  return results;
}

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const report = { url: BASE, date: new Date().toISOString(), os: `${process.platform} ${require("os").release()}`, runs: [] };
  let failed = 0;
  for (const key of WANT) {
    const e = ENGINES[key];
    if (!e) throw new Error(`unknown browser ${key}`);
    let browser;
    try { browser = await e.type.launch(e.opts); }
    catch (err) { report.runs.push({ browser: key, label: e.label, skipped: String(err.message).split("\n")[0] }); continue; }
    const version = browser.version();
    for (const vp of VIEWPORTS) {
      const checks = await testViewport(browser, key, vp);
      failed += checks.filter((c) => !c.ok).length;
      report.runs.push({ browser: key, label: e.label, version, viewport: `${vp[0]}x${vp[1]}`, checks });
      console.log(`${key} ${version} ${vp[0]}x${vp[1]}: ${checks.filter((c) => c.ok).length}/${checks.length}`,
        checks.filter((c) => !c.ok).map((c) => `FAIL ${c.name}: ${c.note}`).join("; "));
    }
    const checks = await testDevicesError(browser);
    failed += checks.filter((c) => !c.ok).length;
    report.runs.push({ browser: key, label: e.label, version, viewport: "1280x800 (devices API forced to 500)", checks });
    await browser.close();
  }
  fs.writeFileSync(path.join(OUT, "results.json"), JSON.stringify(report, null, 2) + "\n");
  console.log(failed ? `${failed} check(s) failed` : "all checks passed");
  process.exit(failed ? 1 : 0);
})();
