// Quencher console. Talks only to /api/v1 (docs/API.md); knows nothing about specific
// systems: forms, release lists and stat cards are all built from GET /api/v1/systems.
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

const state = { systems: [], sys: null, tab: "offline", devices: null, tracks: [], marker: null,
                active: -1, prevStats: null, rates: {} };
const audio = new Audio();
audio.preload = "auto";

async function api(path, body) {
  const opt = body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const r = await fetch("/api/v1" + path, opt);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error?.message || `${r.status} ${r.statusText}`);
  return j;
}
const sys = () => state.systems.find((s) => s.id === state.sys);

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
  $("#sysDesc").textContent = sys().description;
  stopAudio(); state.tracks = []; renderTracks(); $("#offErr").textContent = "";
  renderOfflineForm(); renderLiveForm();
}
function setTab(tab) {
  state.tab = tab;
  for (const t of ["offline", "live"]) {
    const b = $(`#tab-${t}`), on = t === tab;
    b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1;
    $(`#${t}`).classList.toggle("hidden", !on);
  }
  if (tab === "live" && !state.devices) loadDevices();
  if (tab === "offline") requestAnimationFrame(drawAll);
}

// ---------- offline A/B ----------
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
  $("#empty").classList.toggle("hidden", has);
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
      h("div", {}, h("div", { class: "name" }, t.label), h("div", { class: "stats" }, stats)),
      cv);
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

function fmt(s) { s = Math.max(0, s || 0); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; }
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
  if (state.tab !== "offline" || !state.tracks.length || e.target.closest("input,select,textarea,button") || e.metaKey || e.ctrlKey || e.altKey) return;
  const n = parseInt(e.key, 10);
  if (n >= 1 && n <= state.tracks.length) { e.preventDefault(); select(n - 1, audio.currentTime || 0, !audio.paused || state.active < 0); }
  else if (e.key === " ") { e.preventDefault(); playPause(); }
});

function css(v) { return getComputedStyle(document.documentElement).getPropertyValue(v).trim(); }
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
  const on = css("--wave"), dim = css("--wave-dim");
  for (let k = 0; k < n; k++) {
    const x = k / n * span, y = Math.max(0, (env[k] - floor) / -floor) * (hgt - 4);
    g.fillStyle = active ? on : dim; g.globalAlpha = active && k / n > cur ? .4 : 1;
    g.fillRect(x, (hgt - y) / 2, Math.max(1, span / n), Math.max(1, y));
  }
  g.globalAlpha = 1;
  if (state.marker != null) { g.fillStyle = css("--marker"); g.fillRect(state.marker / maxS * w, 0, 1, hgt); }
  if (active) { g.fillStyle = css("--ink"); g.fillRect(cur * span - 1, 0, 2, hgt); }
}
function drawAll() { state.tracks.forEach((_, i) => draw(i)); }
(function loop() { if (state.active >= 0 && !audio.paused) draw(state.active); requestAnimationFrame(loop); })();
addEventListener("resize", drawAll);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawAll);

// ---------- live ----------
// A failed or empty device list must not block the form: fall back to the system default
// devices and say why in #devNote (kept apart from #liveErr, which start/stop errors reuse).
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
function renderLiveForm() {
  const s = sys();
  $("#liveRel").replaceChildren(...s.releases.map((n) => h("option", { value: n }, n)));
  $("#liveRel").value = s.releases[s.releases.length - 1];
  renderParams();
  $("#liveErr").textContent = s.live_ready ? "" : "即時引擎尚未建置：在 rt-audio/ 執行 make live";
  if (!state.liveRunning) $("#start").disabled = !s.live_ready;
}
function renderParams() {
  const s = sys(), params = s.live_params[$("#liveRel").value] || [];
  const prev = Object.fromEntries($$("#params [name]").map((el) => [el.name, el.value]));
  $("#params").replaceChildren(...params.map((p) => {
    let input;
    if (p.kind.startsWith("device")) {
      const want = p.kind === "device_in" ? "inputs" : "outputs", def = p.kind === "device_in" ? "default_input" : "default_output";
      const devs = (state.devices || []).filter((d) => d[want] > 0);
      input = h("select", { name: p.key },
        h("option", { value: "" }, state.devices ? "系統預設" : "載入中…"),
        devs.map((d) => h("option", { value: String(d.index) }, `${d.index}: ${d.name}${d[def] ? "（預設）" : ""}`)));
    } else {
      input = h("input", { type: "number", name: p.key, inputmode: p.kind === "int" ? "numeric" : "decimal",
        min: p.lo != null ? String(p.lo) : null, max: p.hi != null ? String(p.hi) : null,
        step: p.step != null ? String(p.step) : "any", placeholder: p.default != null ? String(p.default) : "預設" });
      if (p.default != null) input.value = String(p.default);
    }
    if (prev[p.key] != null && prev[p.key] !== "" && [...(input.options || [{ value: prev[p.key] }])].some((o) => o.value === prev[p.key])) input.value = prev[p.key];
    return h("label", { class: "field" + (p.kind.startsWith("device") ? " wide" : "") }, p.label, input, p.help ? h("small", {}, p.help) : null);
  }));
}

async function startLive(ev) {
  ev.preventDefault();
  $("#liveErr").textContent = ""; state.prevStats = null; state.rates = {};
  const params = {};
  for (const el of $$("#params [name]")) if (el.value !== "") params[el.name] = Number(el.value);
  try { renderLive(await api("/live/start", { system: state.sys, release: $("#liveRel").value, params })); poll(); }
  catch (e) { $("#liveErr").textContent = e.message; }
}
async function stopLive() {
  try { renderLive(await api("/live/stop", {})); } catch (e) { $("#liveErr").textContent = e.message; }
}

let pollTimer = null;
function poll() {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(async () => {
    try { const s = await api("/live"); renderLive(s); if (s.running) poll(); } catch { poll(); }
  }, 250);
}

function renderLive(s) {
  state.liveRunning = s.running;
  $("#dot").classList.toggle("on", s.running);
  $("#start").disabled = s.running || !sys().live_ready; $("#stop").disabled = !s.running;
  $("#liveState").textContent = s.running ? (s.stats ? `執行中 ${s.elapsed_s}s` : "開啟裝置中…")
    : s.exit_code == null ? "未執行" : s.exit_code === 0 ? "已結束" : `錯誤結束（${s.exit_code}）`;
  $("#liveMeta").textContent = s.meta.release ? `${s.meta.system.toUpperCase()} · ${s.meta.release}` : "";
  $("#log").textContent = s.log.length ? s.log.join("\n") : "—";
  const sysInfo = state.systems.find((x) => x.id === (s.meta.system || state.sys)), st = s.stats || {}, prev = state.prevStats;
  if (s.stats && (!prev || st.t !== prev.t)) {
    const dt = prev && st.t > prev.t ? st.t - prev.t : 0;
    state.rates = dt ? Object.fromEntries(Object.keys(st).map((k) => [k, Math.round((st[k] - (prev[k] ?? 0)) / dt)])) : {};
    state.prevStats = s.stats;
  }
  $("#cards").replaceChildren(...sysInfo.metrics.map((m) => {
    const v = st[m.key] ?? 0, rate = m.rate !== false ? state.rates[m.key] : null;
    const tone = m.tone === "good" ? "good" : v > 0 && m.tone ? m.tone : "";
    return h("div", { class: `card ${tone}` }, h("div", { class: "k" }, m.label),
      h("div", { class: "v" }, `${Number(v).toLocaleString()}${m.unit || ""}`),
      h("div", { class: "r" }, rate == null ? " " : `(${rate.toLocaleString()}/s)`));
  }));
}

// ---------- boot ----------
function wire() {
  $("#theme").addEventListener("click", toggleTheme);
  $("#tab-offline").addEventListener("click", () => setTab("offline"));
  $("#tab-live").addEventListener("click", () => setTab("live"));
  $(".tabs").addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const next = state.tab === "offline" ? "live" : "offline"; setTab(next); $(`#tab-${next}`).focus();
  });
  $("#offForm").addEventListener("submit", runOffline);
  $("#toggleAll").addEventListener("click", () => {
    const boxes = $$("#rels input"), all = boxes.every((b) => b.checked);
    boxes.forEach((b) => { b.checked = !all; });
  });
  $("#playPause").addEventListener("click", playPause);
  $("#liveForm").addEventListener("submit", startLive);
  $("#stop").addEventListener("click", stopLive);
  $("#liveRel").addEventListener("change", renderParams);
}

document.addEventListener("DOMContentLoaded", async () => {
  wire();
  try {
    const [info, systems] = await Promise.all([api("/info"), api("/systems")]);
    $("#version").textContent = `Quencher ${info.version}`;
    $("#conn").textContent = "已連線"; $("#conn").className = "pill ok";
    state.systems = systems;
    setSystem(systems[0].id);
    const s = await api("/live"); renderLive(s); if (s.running) poll();
  } catch (e) {
    $("#conn").textContent = "無法連線"; $("#conn").className = "pill bad";
    $("#offErr").textContent = "無法連線伺服器：" + e.message;
  }
});
