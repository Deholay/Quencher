// Quencher console. Talks only to /api/v1 (docs/API.md); knows nothing about specific
// systems: modes, device pickers and the A/B drawer are built from GET /api/v1/systems.
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

// DOM builder: text always goes through textContent, never innerHTML (no XSS from names).
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null) el.append(c instanceof Node ? c : String(c));
  return el;
}

const state = {
  systems: [], sys: null, devices: null, mode: {},           // mode: system id -> chosen release
  live: { running: false, busy: false, meta: {} },
  tracks: [], marker: null, note: "", active: -1,             // offline A/B
};
const audio = new Audio();
audio.preload = "auto";

async function api(path, body) {
  const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const r = await fetch("/api/v1" + path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error?.message || `${r.status} ${r.statusText}`);
  return j;
}
const sys = (id = state.sys) => state.systems.find((s) => s.id === id);
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const fmt = (s) => { s = Math.max(0, s || 0); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; };

// ---------- theme ----------
const THEME_KEY = "quencher.theme";
function applyTheme(t) { t ? document.documentElement.setAttribute("data-theme", t) : document.documentElement.removeAttribute("data-theme"); }
applyTheme(localStorage.getItem(THEME_KEY));
function toggleTheme() {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const t = dark ? "light" : "dark";
  localStorage.setItem(THEME_KEY, t); applyTheme(t); drawAll();
}

// ---------- shell ----------
function renderSystems() {
  $("#systems").replaceChildren(...state.systems.map((s) =>
    h("button", { type: "button", "aria-pressed": String(s.id === state.sys), onclick: () => setSystem(s.id) }, s.title)));
}
function setSystem(id) {
  state.sys = id;
  renderSystems();
  stopAudio(); state.tracks = []; renderTracks(); $("#offErr").textContent = "";
  renderOfflineForm(); renderModes(); renderParams(); renderControls();
  $("#liveErr").textContent = sys().live_ready ? "" : "即時引擎尚未建置：在 rt-audio/ 執行 make live";
}

// ---------- live: modes, devices, start/stop ----------
const modeLabel = (s, r) => r === "passthrough" ? "原音"
  : s.releases.filter((x) => x !== "passthrough").length > 1 ? r : "抑制";
function renderModes() {
  const s = sys();
  if (!state.mode[s.id]) state.mode[s.id] = s.releases[s.releases.length - 1];
  $("#modes").replaceChildren(...s.releases.map((r) => h("button", {
    type: "button", role: "radio", "data-release": r, "aria-checked": String(r === state.mode[s.id]),
    onclick: () => chooseMode(r),
  }, modeLabel(s, r))));
}
async function chooseMode(release) {
  if (state.live.busy || release === state.mode[state.sys]) return;
  state.mode[state.sys] = release;
  renderModes();
  if (state.live.running) await restart();  // switch processing on the fly: same devices, new release
}

const DEV_KEY = (k) => `quencher.device.${k}`;  // remembered by name: indices change when devices come and go
async function loadDevices() {
  let note = "";
  try {
    const d = await api("/devices");
    state.devices = Array.isArray(d) ? d : [];
    if (!state.devices.length) note = "找不到音訊裝置，將使用系統預設。";
  } catch (e) {
    state.devices = [];
    note = "無法列出裝置（" + e.message + "），將使用系統預設。";
  }
  $("#devNote").textContent = note;
  renderParams();
}
function renderParams() {
  const s = sys(), params = s.live_params[state.mode[s.id]] || [];
  $("#params").replaceChildren(...params.map((p) => {
    if (!p.kind.startsWith("device")) return null;  // the console exposes devices only
    const want = p.kind === "device_in" ? "inputs" : "outputs", def = p.kind === "device_in" ? "default_input" : "default_output";
    const devs = (state.devices || []).filter((d) => d[want] > 0);
    const sel = h("select", { name: p.key, disabled: state.live.running || state.live.busy,
        onchange: () => localStorage.setItem(DEV_KEY(p.key), sel.selectedOptions[0]?.dataset.name || "") },
      h("option", { value: "" }, state.devices ? "系統預設" : "載入中…"),
      devs.map((d) => h("option", { value: String(d.index), "data-name": d.name }, `${d.name}${d[def] ? "（預設）" : ""}`)));
    const remembered = localStorage.getItem(DEV_KEY(p.key));
    const match = devs.find((d) => d.name === remembered);
    if (match) sel.value = String(match.index);
    return h("label", { class: "param" }, p.kind === "device_in" ? "麥克風" : "喇叭", sel);
  }));
}
function deviceParams() {
  const params = {};
  for (const el of $$("#params [name]")) if (el.value !== "") params[el.name] = Number(el.value);
  return params;
}

async function start() {
  $("#liveErr").textContent = "";
  try {
    renderLive(await api("/live/start", { system: state.sys, release: state.mode[state.sys], params: deviceParams() }));
    poll();
  } catch (e) { $("#liveErr").textContent = e.message; }
}
async function stop() {
  try { renderLive(await api("/live/stop", {})); } catch (e) { $("#liveErr").textContent = e.message; }
}
async function waitStopped() {
  for (let i = 0; i < 60; i++) {
    const s = await api("/live");
    if (!s.running) return renderLive(s);
    await sleep(100);
  }
  throw new Error("引擎沒有停下來");
}
async function restart() {
  setBusy(true);
  try { await stop(); await waitStopped(); await start(); }
  catch (e) { $("#liveErr").textContent = e.message; }
  finally { setBusy(false); }
}
async function toggleRun() {
  if (state.live.busy) return;
  setBusy(true);
  try { if (state.live.running) { await stop(); await waitStopped(); } else await start(); }
  catch (e) { $("#liveErr").textContent = e.message; }
  finally { setBusy(false); }
}
function setBusy(b) { state.live.busy = b; renderControls(); }

let pollTimer = null;
function poll() {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(async () => {
    try { const s = await api("/live"); renderLive(s); if (s.running) poll(); } catch { poll(); }
  }, 100);
}

function renderControls() {
  const { running, busy } = state.live;
  $("#live").classList.toggle("running", running);
  $("#live").classList.toggle("busy", busy);
  const go = $("#go");
  go.disabled = busy || (!running && !sys()?.live_ready);
  go.setAttribute("aria-label", running ? "停止" : "開始");
  $$("#params select").forEach((el) => { el.disabled = running || busy; });
}

// Live status -> stage data, clock, health. The server sends the last 10 s of 20 ms level
// windows of the current run; the stage keeps its own history so a mode switch (a new
// run) continues the same picture instead of starting blank.
const HISTORY = 600;
const scope = { input: [], output: [], count: 0, seen: 0, window: 20, head: -1, cut: 0 };
function renderLive(s) {
  const wasRunning = state.live.running;
  state.live.running = s.running; state.live.meta = s.meta || {};
  renderControls();
  if (s.running !== wasRunning) renderParams();
  const lv = s.levels;
  if (lv) {
    if (lv.count < scope.seen) scope.seen = 0;  // a new run: its counter restarts
    const fresh = Math.min(lv.count - scope.seen, lv.input.length);
    if (fresh > 0) {
      scope.input.push(...lv.input.slice(-fresh)); scope.output.push(...lv.output.slice(-fresh));
      const drop = scope.input.length - HISTORY;
      if (drop > 0) { scope.input.splice(0, drop); scope.output.splice(0, drop); }
      scope.count += fresh;
    }
    scope.seen = lv.count; scope.window = lv.window_ms || 20;
  }
  $("#clock").textContent = s.running || s.exit_code != null ? fmt(s.elapsed_s) : "0:00";
  const info = sys(s.meta?.system), st = s.stats || {};
  const problems = info && s.running ? info.metrics.filter((m) => m.tone === "bad" && st[m.key] > 0).map((m) => `${m.label} ${st[m.key]}`) : [];
  $("#health").textContent = problems.join(" · ");
  if (!s.running && s.exit_code) $("#liveErr").textContent = `引擎錯誤結束（${s.exit_code}）：` + (s.log.slice(-3).join(" ") || "");
  $("#log").textContent = s.log.length ? s.log.join("\n") : "—";
}

// ---------- the stage ----------
const FLOOR_DB = -60, QUIET_DB = -50;
const ampOf = (db) => Math.min(1, Math.max(0, (db - FLOOR_DB) / -FLOOR_DB));
let lastFrame = performance.now();
function frame(now) {
  const dt = Math.min(0.1, (now - lastFrame) / 1000); lastFrame = now;
  const latest = scope.count - 1, rate = 1000 / scope.window;
  if (latest >= 0) {
    // Play the windows back smoothly, a few windows behind the newest (polls arrive in bursts).
    if (scope.head < latest - 15 || scope.head > latest) scope.head = Math.max(0, latest - 3);
    else scope.head = Math.min(latest, scope.head + dt * rate);
  }
  drawScope();
  updateReadout(dt);
  if (state.active >= 0 && !audio.paused) draw(state.active);
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);

function at(arr, abs) { const j = abs - (scope.count - arr.length); return j >= 0 && j < arr.length ? arr[j] : null; }

function drawScope() {
  const cv = $("#scope"), dpr = window.devicePixelRatio || 1, w = cv.clientWidth, hgt = cv.clientHeight;
  if (!w || !hgt) return;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(hgt * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(hgt * dpr); }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, hgt);
  const top = 30, mid = top + (hgt - top) / 2, half = (hgt - top) / 2 - 6;
  const span = w < 600 ? 250 : 400, step = w / span, bar = Math.max(1, step * 0.62);
  const ink = css("--ink"), ghost = css("--in"), heat = css("--heat"), grid = css("--grid");
  g.fillStyle = grid; g.fillRect(0, Math.round(mid), w, 1);
  if (scope.head < 0) return;
  const frac = scope.head - Math.floor(scope.head);
  for (let k = 0; k <= span; k++) {
    const i = Math.floor(scope.head) - k;
    const vi = at(scope.input, i), vo = at(scope.output, i);
    if (vi == null || vo == null) continue;
    const x = w - (k + frac) * step - bar;
    if (x < -bar) break;
    const fade = Math.min(1, (x + bar) / (w * 0.18));  // old windows fade out on the left
    const ai = ampOf(vi) * half, ao = ampOf(vo) * half, cut = vi - vo;
    g.globalAlpha = fade;
    g.fillStyle = ghost; g.fillRect(x, mid - ai, bar, ai * 2);
    const hot = vi > QUIET_DB ? Math.min(1, Math.max(0, (cut - 3) / 9)) : 0;  // what the processor removed
    if (hot > 0) { g.globalAlpha = fade * hot; g.fillStyle = heat; g.fillRect(x, mid - ai, bar, ai - ao); g.fillRect(x, mid + ao, bar, ai - ao); }
    g.globalAlpha = fade; g.fillStyle = ink; g.fillRect(x, mid - ao, bar, Math.max(1, ao * 2));
  }
  g.globalAlpha = 1;
}

// How much the processor takes off right now: mean input-minus-output over the last
// ~240 ms of non-quiet windows, with a slow fall so a short burst stays readable.
function updateReadout(dt) {
  const big = $("#cut");
  if (scope.head < 0 || !state.live.running) {
    scope.cut = 0; big.textContent = "—"; big.classList.remove("hot");
    $("#cutCap").textContent = "壓下"; return;
  }
  let sum = 0, n = 0;
  for (let k = 0; k < 12; k++) {
    const i = Math.floor(scope.head) - k, vi = at(scope.input, i), vo = at(scope.output, i);
    if (vi != null && vo != null && vi > QUIET_DB) { sum += Math.max(0, vi - vo); n++; }
  }
  const now = n ? sum / n : 0;
  scope.cut = Math.max(now, scope.cut - 10 * dt);
  const db = Math.round(scope.cut);
  big.textContent = n || db ? (db ? `−${db} dB` : "0 dB") : "—";
  big.classList.toggle("hot", db >= 6);
  $("#cutCap").textContent = state.live.meta.release === "passthrough" ? "原音・不處理" : n || db ? "壓下" : "安靜";
  $("#scope").setAttribute("aria-label", `即時波形；目前壓下 ${db} dB`);
}

// ---------- drawer: offline A/B ----------
function openDrawer(open) {
  const d = $("#drawer");
  d.classList.toggle("open", open); d.toggleAttribute("inert", !open); d.setAttribute("aria-hidden", String(!open));
  $("#scrim").hidden = !open; $("#abOpen").setAttribute("aria-expanded", String(open));
  if (open) { requestAnimationFrame(drawAll); $("#abClose").focus(); } else { audio.pause(); $("#abOpen").focus(); }
}
const drawerOpen = () => $("#drawer").classList.contains("open");

function renderOfflineForm() {
  const s = sys();
  $("#source").replaceChildren(...s.sources.map((n) => h("option", { value: n }, n)));
  if (s.sources.includes("speech_female")) $("#source").value = "speech_female";
  $("#rels").replaceChildren(...s.releases.map((n) =>
    h("label", {}, h("input", { type: "checkbox", value: n, checked: true }), n)));
  $("#offNote").textContent = s.sources.length ? "" : "找不到輸入案例：請確認資料夾設定（README「設定」）。";
  $("#run").disabled = !s.sources.length;
}

async function runOffline(ev) {
  ev.preventDefault();
  const releases = $$("#rels input:checked").map((i) => i.value);
  $("#offErr").textContent = "";
  if (!releases.length) { $("#offErr").textContent = "請至少選一個版本"; return; }
  const btn = $("#run"); btn.disabled = true; btn.textContent = "處理中…";
  stopAudio();
  try {
    const r = await api("/offline", { system: state.sys, source: $("#source").value, releases });
    state.tracks = r.tracks; state.marker = r.marker_s; state.note = r.note;
    renderTracks();
  } catch (e) { $("#offErr").textContent = e.message; }
  finally { btn.disabled = false; btn.textContent = "執行"; }
}

function renderTracks() {
  const has = state.tracks.length > 0;
  $("#transport").classList.toggle("hidden", !has);
  $("#tracks").replaceChildren(...state.tracks.map((t, i) => {
    const stats = Object.entries(t.stats).filter(([, v]) => v != null).map(([k, v]) => h("span", { class: "stat" }, `${k} ${v}`));
    const cv = h("canvas", { class: "wave", role: "img", "aria-label": `${t.label} 音量包絡` });
    cv.addEventListener("click", (ev) => {
      const r = cv.getBoundingClientRect();
      const maxS = Math.max(...state.tracks.map((x) => x.seconds));
      select(i, (ev.clientX - r.left) / r.width * maxS, true);
    });
    return h("div", { class: "track", "data-i": String(i) },
      h("button", { type: "button", class: "num", "aria-label": `播放 ${t.label}`, onclick: () => toggle(i) }, String(i + 1)),
      h("div", { class: "name" }, t.label), stats.length ? h("div", { class: "stats" }, stats) : null, cv);
  }));
  if (has) $("#nowName").textContent = state.note || "—";
  updateNow(); requestAnimationFrame(drawAll);
}

function toggle(i) {
  if (i === state.active) { audio.paused ? audio.play() : audio.pause(); return; }
  select(i, audio.currentTime || 0, true);
}
function select(i, at, play) {
  const t = state.tracks[i], prev = state.active;
  const go = () => { audio.currentTime = Math.max(0, Math.min(at, t.seconds - 0.01)); if (play) audio.play().catch(() => {}); };
  // Drop a seek still waiting from a previous quick switch, or it would fire for this source.
  if (state.pendingGo) audio.removeEventListener("loadedmetadata", state.pendingGo);
  state.pendingGo = null;
  if (i !== prev) {
    audio.src = t.url; state.active = i;
    state.pendingGo = go;
    audio.addEventListener("loadedmetadata", go, { once: true });
  } else go();
  $$(".track").forEach((r) => r.classList.toggle("active", +r.dataset.i === i));
  $("#nowName").textContent = t.label;
  drawAll();
}
function stopAudio() { audio.pause(); audio.removeAttribute("src"); audio.load(); state.active = -1; }

function updateNow() {
  const t = state.tracks[state.active];
  $("#nowTime").textContent = t ? `${fmt(audio.currentTime)} / ${fmt(t.seconds)}` : "0:00 / 0:00";
  const playing = t && !audio.paused;
  $("#playPause").textContent = playing ? "❚❚" : "▶";
  $("#playPause").setAttribute("aria-label", playing ? "暫停" : "播放");
}
["play", "pause", "ended", "timeupdate"].forEach((e) => audio.addEventListener(e, () => { updateNow(); if (e !== "timeupdate") drawAll(); }));

function playPause() {
  if (!state.tracks.length) return;
  if (state.active < 0) select(0, 0, true); else audio.paused ? audio.play() : audio.pause();
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && drawerOpen()) { openDrawer(false); return; }
  if (!drawerOpen() || !state.tracks.length || e.target.closest("input,select,textarea,button") || e.metaKey || e.ctrlKey || e.altKey) return;
  const n = parseInt(e.key, 10);
  if (n >= 1 && n <= state.tracks.length) { e.preventDefault(); select(n - 1, audio.currentTime || 0, !audio.paused || state.active < 0); }
  else if (e.key === " ") { e.preventDefault(); playPause(); }
});

function draw(i) {
  const row = document.querySelector(`.track[data-i="${i}"]`); if (!row) return;
  const cv = row.querySelector("canvas"), t = state.tracks[i];
  const dpr = window.devicePixelRatio || 1, w = cv.clientWidth, hgt = cv.clientHeight;
  if (!w) return;
  if (cv.width !== Math.round(w * dpr)) { cv.width = Math.round(w * dpr); cv.height = Math.round(hgt * dpr); }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, hgt);
  const env = t.envelope_db, n = env.length, floor = -80;
  const maxS = Math.max(...state.tracks.map((x) => x.seconds)), span = w * t.seconds / maxS;
  const active = i === state.active, cur = active ? audio.currentTime / t.seconds : 0;
  const on = css("--ink"), dim = css("--in");
  g.fillStyle = css("--grid"); g.fillRect(0, Math.round(hgt / 2), w, 1);
  for (let k = 0; k < n; k++) {
    const x = k / n * span, y = Math.max(0, (env[k] - floor) / -floor) * (hgt - 4);
    g.fillStyle = active && k / n <= cur ? on : dim;
    g.fillRect(x, (hgt - y) / 2, Math.max(1, span / n - 0.5), Math.max(1, y));
  }
  if (state.marker != null) { g.fillStyle = css("--heat"); g.fillRect(state.marker / maxS * w, 0, 1, hgt); }
  if (active) { g.fillStyle = css("--heat"); g.fillRect(cur * span - 1, 0, 2, hgt); }
}
function drawAll() { state.tracks.forEach((_, i) => draw(i)); }
addEventListener("resize", drawAll);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawAll);

// ---------- boot ----------
function wire() {
  $("#theme").addEventListener("click", toggleTheme);
  $("#go").addEventListener("click", toggleRun);
  $("#abOpen").addEventListener("click", () => openDrawer(!drawerOpen()));
  $("#abClose").addEventListener("click", () => openDrawer(false));
  $("#scrim").addEventListener("click", () => openDrawer(false));
  $("#offForm").addEventListener("submit", runOffline);
  $("#playPause").addEventListener("click", playPause);
}

document.addEventListener("DOMContentLoaded", async () => {
  wire();
  try {
    const [info, systems] = await Promise.all([api("/info"), api("/systems")]);
    $("#version").textContent = `Quencher ${info.version} · 僅在本機 127.0.0.1 提供服務`;
    $("#conn").className = "conn ok"; $("#conn").title = "已連線";
    state.systems = systems;
    const s = await api("/live");
    setSystem(s.running && s.meta.system ? s.meta.system : systems[0].id);
    if (s.running) state.mode[s.meta.system] = s.meta.release;
    renderModes(); renderLive(s); if (s.running) poll();
    loadDevices();
  } catch (e) {
    $("#conn").className = "conn bad"; $("#conn").title = "無法連線";
    $("#liveErr").textContent = "無法連線伺服器：" + e.message;
  }
});
