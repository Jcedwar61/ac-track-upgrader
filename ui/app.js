"use strict";

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const ICONS = {
  grass: '<path d="M4 20c1-5 1-9 0-13M9 20c0-4 1-8 3-11M14 20c0-5-1-8-3-12M19 20c-1-4 0-8 2-10M2 20h20"/>',
  rain: '<path d="M7 15a4 4 0 0 1 .5-8A5.5 5.5 0 0 1 18 8.5a3.5 3.5 0 0 1-.5 6.5M8 18l-1 2M12 18l-1 2M16 18l-1 2"/>',
  tree: '<path d="M12 3l5 7h-3l4 6H6l4-6H7zM12 16v5"/>',
  crowd: '<circle cx="8" cy="8" r="2.5"/><circle cx="16" cy="8" r="2.5"/><path d="M3 19c0-3 2-5 5-5s5 2 5 5M11 19c0-3 2-5 5-5s5 2 5 5"/>',
  stand: '<path d="M3 20h18M5 20v-4h4v-4h4V8h4v12M5 16h14M9 12h10"/>',
  board: '<rect x="3" y="5" width="18" height="10" rx="1.5"/><path d="M8 15v5M16 15v5M7 9h6M7 12h10"/>',
  screen: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4M7 8h1M10 8h1M13 8h1M7 11h1M10 11h1M13 11h1"/>',
  building: '<path d="M4 21V5l8-2v18M12 21V9l8 2v10M7 8h2M7 12h2M7 16h2M15 13h2M15 17h2M2 21h20"/>',
  window: '<rect x="4" y="3" width="16" height="18" rx="1.5"/><path d="M12 3v18M4 12h16"/>',
  water: '<path d="M2 15c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M2 19c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2M12 3s5 5 5 8a5 5 0 0 1-10 0c0-3 5-8 5-8z"/>',
  sand: '<path d="M3 18c3-3 6-3 9 0s6 3 9 0M5 13h.5M9 11h.5M14 12h.5M18 10h.5M11 15h.5"/>',
  rock: '<path d="M3 19l4-8 4 3 3-6 7 11z"/>',
  wall: '<path d="M3 6h18v13H3zM3 10.5h18M3 15h18M9 6v4.5M15 10.5V15M9 15v4"/>',
  tyre: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5"/>',
  fence: '<path d="M4 4v16M10 4v16M16 4v16M22 4v16M2 8h22M2 16h22"/>',
  horizon: '<path d="M2 18h20M4 18l5-7 3 4 3-5 5 8M17 6a2 2 0 1 0 0 .1"/>',
  bale: '<path d="M4 9h16v10H4zM4 9l3-4h10l3 4M8 13h8M8 16h8"/>',
  glass: '<path d="M6 3h12l-1 18H7zM9 7l-1 9"/>',
  spark: '<path d="M12 3l2.4 5.6L20 11l-5.6 2.4L12 19l-2.4-5.6L4 11l5.6-2.4z"/>',
};
const svg = k => `<svg viewBox="0 0 24 24">${ICONS[k] || ICONS.spark}</svg>`;

const FEATURES = [
  ["grass", "3D grass", "Dense, wind-blown GrassFX on every lawn and verge"],
  ["rain", "Rain FX", "Puddles, soaking asphalt, wet paint lines and metal"],
  ["tree", "Trees & bushes", "Real foliage shading, solid leaves, no glowing billboards"],
  ["crowd", "Crowds", "Spectators shaded naturally instead of glowing cut-outs"],
  ["stand", "Grandstands", "Depth instead of flat ambient glow, solid shadows"],
  ["board", "Billboards", "Matte printed look, softly floodlit at night"],
  ["screen", "LED screens", "Pixel-matrix look on video walls and displays"],
  ["building", "Buildings", "No plastic shine or flat glow, proper shadows"],
  ["water", "Water", "Animated lake, sea and pool shaders"],
  ["sand", "Sand, gravel & dirt", "No wet shine when dry; 3D relief where the texture has height data"],
  ["rock", "Rocks & cliffs", "Natural matte surfaces; 3D relief where the texture has height data"],
  ["wall", "Walls & barriers", "Concrete without plastic shine"],
  ["tyre", "Tyre walls", "Matte rubber instead of glossy plastic"],
  ["fence", "Fences & glass", "See-through catch fences with real shadows"],
  ["horizon", "Horizon", "Distant scenery that blends with fog and weather"],
  ["bale", "Hay bales", "Fluffy 3D straw surfaces"],
];

const UPGRADE_LABEL = {
  baseline: ["spark", "CSP baseline"], grassfx: ["grass", "3D grass"], rainfx: ["rain", "Rain FX"],
  trees: ["tree", "Trees"], fences: ["fence", "Fences"], glass: ["glass", "Glass"], crowd: ["crowd", "Crowd"],
  stands: ["stand", "Grandstands"], buildings: ["building", "Buildings"], windows: ["window", "Window interiors"],
  billboards: ["board", "Billboards"], screens: ["screen", "LED screens"], water: ["water", "Water"],
  bales: ["bale", "Hay bales"], horizon: ["horizon", "Horizon"], gravel: ["sand", "Sand & gravel"],
  rock: ["rock", "Rocks"], wall: ["wall", "Walls"], tyre: ["tyre", "Tyre walls"],
};
const label = u => (UPGRADE_LABEL[u.replace(/\(.*$/, "")] || ["spark", u])[1];

let api = null;
let S = { tracks: [], installs: [], busy: false, scanning: false };
const PREF = (() => { try { return JSON.parse(localStorage.getItem("prefs") || "{}"); } catch (e) { return {}; } })();
const savePref = (k, v) => { PREF[k] = v; try { localStorage.setItem("prefs", JSON.stringify(PREF)); } catch (e) { /* ignore */ } };
let filter = PREF.filter || "all";
let selected = new Set();
let anchor = null; // last clicked row, for Shift+click ranges
let previewRow = null;
let jobKind = null;

/* ---------- boot */
let booted = false;
async function boot() {
  if (booted || !(window.pywebview && window.pywebview.api && window.pywebview.api.state)) return;
  booted = true;
  api = window.pywebview.api;
  $("#ver").textContent = await api.version();
  renderFeatures();
  restorePrefs();
  await refresh();
  api.scan(false);
  loadPacks(true);
  api.check_update().then(u => {
    if (!u || !u.version) return;
    $("#updTitle").textContent = `Version ${u.version} is available`;
    $("#updCard").hidden = false;
    $("#updCard").onclick = () => api.open_url(u.url);
  });
}

function restorePrefs() {
  $$("#seg button").forEach(x => x.classList.toggle("on", x.dataset.f === filter));
  $("#sortSel").value = PREF.sort || "name";
  if (PREF.page && $("#page-" + PREF.page)) go(PREF.page);
}
window.addEventListener("pywebviewready", boot);
const bootTimer = setInterval(() => { boot(); if (booted) clearInterval(bootTimer); }, 150);

async function refresh() {
  S = await api.state();
  render();
}

/* ---------- navigation */
$$(".nav").forEach(b => b.addEventListener("click", () => go(b.dataset.page)));
function go(page) {
  $$(".nav").forEach(b => b.classList.toggle("active", b.dataset.page === page));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + page));
  $("main").scrollTop = 0;
  savePref("page", page);
  if (page === "packs") loadPacks(false);
}

/* ---------- render */
function render() {
  const t = S.tracks;
  const up = t.filter(x => x.state).length;
  const fresh = t.filter(x => x.state === "new").length;
  $("#navTracks").textContent = t.length;
  $("#navLibs").textContent = S.installs.length;
  $("#sTracks").textContent = t.length;
  $("#sLibs").textContent = `in ${S.installs.length} ${S.installs.length === 1 ? "library" : "libraries"}`;
  $("#sUp").textContent = up;
  $("#sPending").textContent = t.length - up;
  $("#sNew").textContent = fresh;
  const pct = t.length ? Math.round(up / t.length * 100) : 0;
  $("#ringPct").textContent = pct + "%";
  $("#ringFg").style.strokeDashoffset = 326.7 * (1 - pct / 100);
  $("#tracksSub").textContent = `${t.length} tracks across ${S.installs.length} ${S.installs.length === 1 ? "library" : "libraries"}`;
  setBusy(S.busy);
  renderLibSel();
  renderTracks();
  renderLibs();
  renderBanners();
}

function renderLibSel() {
  const sel = $("#libSel");
  const want = sel.value || PREF.lib || "";
  sel.innerHTML = `<option value="">All libraries</option>` +
    S.installs.map(l => `<option value="${esc(l.path)}">${esc(l.lib)} (${l.tracks})</option>`).join("");
  sel.value = S.installs.some(l => l.path === want) ? want : "";
  sel.hidden = S.installs.length < 2;
}

/* tracks that have never been through the upgrader: usually ones installed since the last run */
function renderBanners() {
  const waiting = S.tracks.filter(x => !x.seen);
  const show = !S.busy && waiting.length > 0 && waiting.length < S.tracks.length;
  const html = show ? `${svg("spark")}<div style="flex:1;min-width:0">
      <div class="b-t">${waiting.length.toLocaleString()} new ${waiting.length === 1 ? "track hasn't" : "tracks haven't"} been upgraded yet</div>
      <div class="b-s">${esc(waiting.slice(0, 3).map(x => x.name || x.tid).join(", "))}${waiting.length > 3 ? ` and ${(waiting.length - 3).toLocaleString()} more` : ""}</div></div>
      <button class="btn primary sm" data-a="upnew">Upgrade ${waiting.length === 1 ? "it" : "them"}</button>` : "";
  ["#newBanner", "#newBanner2"].forEach(id => { $(id).hidden = !show; $(id).innerHTML = html; });
}
["#newBanner", "#newBanner2"].forEach(id => $(id).addEventListener("click", e => {
  if (e.target.closest("[data-a=upnew]")) startJob("apply", S.tracks.filter(x => !x.seen).map(x => x.id));
}));

function renderFeatures() {
  $("#features").innerHTML = FEATURES.map(([ic, t, s]) =>
    `<div class="feature"><div class="f-ic">${svg(ic)}</div><div><div class="f-t">${t}</div><div class="f-s">${s}</div></div></div>`).join("");
}

const display = x => x.name || x.tid;
function visibleTracks() {
  const q = $("#q").value.trim().toLowerCase();
  const lib = $("#libSel").value;
  const rows = S.tracks.filter(x => {
    if (lib && x.ac !== lib) return false;
    if (q && !x.tid.toLowerCase().includes(q) && !(x.name || "").toLowerCase().includes(q)) return false;
    if (filter === "up") return !!x.state;
    if (filter === "todo") return !x.state;
    if (filter === "new") return x.state === "new";
    return true;
  });
  const sort = $("#sortSel").value;
  const byName = (a, b) => display(a).localeCompare(display(b), undefined, { sensitivity: "base", numeric: true });
  if (sort === "added") rows.sort((a, b) => (b.added - a.added) || byName(a, b));
  else if (sort === "lib") rows.sort((a, b) => a.lib.localeCompare(b.lib) || byName(a, b));
  else rows.sort(byName);
  return rows;
}
const fmtDate = t => {
  if (!t) return "";
  const d = new Date(t * 1000);
  return d.toLocaleDateString([], d.getFullYear() === new Date().getFullYear() ? { day: "numeric", month: "short" } : { month: "short", year: "numeric" });
};

function rowHtml(x) {
      const st = x.state === "new" ? `<span class="pill new">Built from scratch</span>`
        : x.state ? `<span class="pill up">Upgraded</span>` : `<span class="pill todo">Not upgraded</span>`;
      const ups = (x.upgrades || []);
      const chips = ups.slice(0, 5).map(u => `<span class="chip">${esc(label(u))}</span>`).join("")
        + (ups.length > 5 ? `<span class="chip more">+${ups.length - 5}</span>` : "");
      const sel = selected.has(x.id);
      return `<div class="row${sel ? " sel" : ""}" data-id="${esc(x.id)}">
        <label class="chk"><input type="checkbox" ${sel ? "checked" : ""}><span></span></label>
        <div style="min-width:0" title="${esc(x.tid)}"><div class="t-name">${esc(display(x))}</div><div class="t-lib">${x.name ? esc(x.tid) + " · " : ""}${esc(x.lib)}${$("#sortSel").value === "added" && x.added ? " · added " + esc(fmtDate(x.added)) : ""}</div>${x.last ? `<div class="t-last">${esc(x.last)}</div>` : ""}</div>
        <div>${st}</div>
        <div class="chips">${chips || `<span class="muted" style="font-size:12px">${x.config ? "Has its own config" : "No config yet"}</span>`}</div>
        <div class="acts">
          <button class="icon-btn" data-a="preview" title="Preview upgrade"><svg viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg></button>
          <button class="icon-btn" data-a="apply" title="Upgrade this track">${svg("spark")}</button>
          <button class="icon-btn" data-a="undo" title="Undo" ${x.state || x.community ? "" : "disabled style='opacity:.3'"}><svg viewBox="0 0 24 24"><path d="M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3"/></svg></button>
          <button class="icon-btn" data-a="folder" title="Open track folder"><svg viewBox="0 0 24 24"><path d="M3 7h6l2 2h10v10H3z"/></svg></button>
        </div>
      </div>`;
}

function renderTracks() {
  const rows = visibleTracks();
  const body = $("#tbody");
  if (!rows.length) {
    body.innerHTML = `<div class="empty">${S.tracks.length ? "No tracks match this filter." : "No tracks yet. Add a library or scan your PC."}</div>`;
  } else {
    body.innerHTML = rows.map(rowHtml).join("");
  }
  const vis = rows.map(r => r.id);
  $("#chkAll").checked = vis.length > 0 && vis.every(id => selected.has(id));
  $("#bulk").hidden = selected.size === 0;
  $("#selCount").textContent = `${selected.size} selected`;
}

function renderLibs() {
  if (!S.installs.length) {
    $("#libs").innerHTML = `<div class="card empty" style="grid-column:1/-1">No Assetto Corsa installs found yet. Scan your PC or add a folder.</div>`;
    return;
  }
  $("#libs").innerHTML = S.installs.map(l => {
    const pct = l.tracks ? Math.round(l.upgraded / l.tracks * 100) : 0;
    return `<div class="card lib" data-path="${esc(l.path)}">
      <div class="lib-top"><div class="lib-ic">${svg("horizon")}</div>
        <div style="min-width:0"><div class="lib-name">${esc(l.lib)}</div><div class="lib-path">${esc(l.path)}</div></div></div>
      <div class="lib-stats"><div><b>${l.tracks}</b><span>tracks</span></div><div><b>${l.upgraded}</b><span>upgraded</span></div><div><b>${pct}%</b><span>complete</span></div></div>
      <div class="bar"><div class="bar-fill" style="width:${pct}%"></div></div>
      <div class="lib-acts">
        <button class="btn subtle sm" data-a="open">Open folder</button>
        <button class="btn subtle sm" data-a="upgrade">Upgrade this library</button>
        <div class="spacer"></div>
        <button class="btn subtle sm" data-a="remove">Remove from list</button>
      </div></div>`;
  }).join("");
}

/* ---------- table interactions */
$("#q").addEventListener("input", renderTracks);
$("#sortSel").addEventListener("change", e => { savePref("sort", e.target.value); renderTracks(); });
$("#libSel").addEventListener("change", e => { savePref("lib", e.target.value); renderTracks(); });
$$("#seg button").forEach(b => b.addEventListener("click", () => {
  $$("#seg button").forEach(x => x.classList.toggle("on", x === b));
  filter = b.dataset.f;
  savePref("filter", filter);
  renderTracks();
}));
$("#chkAll").addEventListener("change", e => {
  visibleTracks().forEach(x => e.target.checked ? selected.add(x.id) : selected.delete(x.id));
  renderTracks();
});
$("#tbody").addEventListener("click", e => {
  const row = e.target.closest(".row");
  if (!row) return;
  const id = row.dataset.id;
  const x = S.tracks.find(t => t.id === id);
  const btn = e.target.closest("[data-a]");
  if (btn) {
    if (btn.disabled) return;
    const a = btn.dataset.a;
    if (a === "preview") openPreview(x);
    if (a === "apply") startJob("apply", [id], true);
    if (a === "undo") startJob("revert", [id]);
    if (a === "folder") api.open_track(x.ac, x.tid);
    return;
  }
  if (e.target.closest(".chk") || e.target.closest(".row")) {
    if (e.target.tagName === "SPAN" && e.target.parentElement.classList.contains("chk")) return;
    const vis = visibleTracks().map(r => r.id);
    if (e.shiftKey && anchor && vis.includes(anchor)) {
      const [a, b] = [vis.indexOf(anchor), vis.indexOf(id)].sort((p, q) => p - q);
      const on = selected.has(anchor);
      vis.slice(a, b + 1).forEach(v => on ? selected.add(v) : selected.delete(v));
      window.getSelection().removeAllRanges();
    } else {
      selected.has(id) ? selected.delete(id) : selected.add(id);
      anchor = id;
    }
    renderTracks();
  }
});

/* ---------- right-click menu */
const MI = {
  eye: '<svg viewBox="0 0 24 24"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>',
  undo: '<svg viewBox="0 0 24 24"><path d="M9 14L4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3"/></svg>',
  folder: '<svg viewBox="0 0 24 24"><path d="M3 7h6l2 2h10v10H3z"/></svg>',
  file: '<svg viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6zM14 3v4h4M9 13h6M9 17h6"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  copy: '<svg viewBox="0 0 24 24"><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/></svg>',
};
let ctxActions = {};
function openCtx(x, px, py) {
  const many = selected.has(x.id) && selected.size > 1;
  const sel = many ? S.tracks.filter(t => selected.has(t.id)) : [];
  const items = many ? [
    ["head", `${selected.size} tracks selected`],
    ["upsel", svg("spark"), `Upgrade ${selected.size} tracks`, S.busy],
    ["undosel", MI.undo, `Undo ${selected.size} tracks`, S.busy || !sel.some(t => t.state || t.community)],
    ["hr"],
    ["clear", MI.x, "Clear selection"],
  ] : [
    ["head", display(x)],
    ["preview", MI.eye, "Preview upgrade"],
    ["apply", svg("spark"), "Upgrade this track", S.busy],
    ["undo", MI.undo, "Undo", S.busy || !(x.state || x.community)],
    ["hr"],
    ["folder", MI.folder, "Open track folder"],
    ["config", MI.file, "Open config file", !x.config && !x.state],
    ["copy", MI.copy, "Copy folder name"],
  ];
  ctxActions = {
    upsel: () => startJob("apply", [...selected]),
    undosel: () => startJob("revert", [...selected]),
    clear: () => { selected.clear(); renderTracks(); },
    preview: () => openPreview(x),
    apply: () => startJob("apply", [x.id], true),
    undo: () => startJob("revert", [x.id]),
    folder: () => api.open_track(x.ac, x.tid),
    config: async () => { if (!(await api.open_config(x.ac, x.tid))) toast("No config file yet", "This track has no ext_config.ini of its own."); },
    copy: () => copyText(x.tid),
  };
  const m = $("#ctx");
  m.innerHTML = items.map(([k, ic, t, dis]) => k === "hr" ? "<hr>" : k === "head" ? `<div class="ctx-h">${esc(ic)}</div>`
    : `<button data-k="${k}" ${dis ? "disabled" : ""}>${ic}<span>${esc(t)}</span></button>`).join("");
  m.hidden = false;
  const r = m.getBoundingClientRect();
  m.style.left = Math.min(px, innerWidth - r.width - 8) + "px";
  m.style.top = Math.min(py, innerHeight - r.height - 8) + "px";
}
const closeCtx = () => { $("#ctx").hidden = true; };
$("#ctx").addEventListener("click", e => {
  const b = e.target.closest("button[data-k]");
  if (!b || b.disabled) return;
  closeCtx();
  ctxActions[b.dataset.k]();
});
$("#tbody").addEventListener("contextmenu", e => {
  const row = e.target.closest(".row");
  if (!row) return;
  e.preventDefault();
  openCtx(S.tracks.find(t => t.id === row.dataset.id), e.clientX, e.clientY);
});
document.addEventListener("contextmenu", e => { if (!e.target.closest("input, textarea, .code, .lib-path")) e.preventDefault(); });
document.addEventListener("mousedown", e => { if (!e.target.closest("#ctx")) closeCtx(); });
$("main").addEventListener("scroll", closeCtx, true);
window.addEventListener("blur", closeCtx);
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); }
  catch (e) {
    const ta = document.createElement("textarea"); ta.value = t; document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
  }
  toast("Copied", t);
}
$("#tbody").addEventListener("dblclick", e => {
  const row = e.target.closest(".row");
  if (row) openPreview(S.tracks.find(t => t.id === row.dataset.id));
});
$("#btnSelUp").onclick = () => startJob("apply", [...selected]);
$("#btnSelUndo").onclick = () => startJob("revert", [...selected]);
$("#btnSelClear").onclick = () => { selected.clear(); renderTracks(); };

/* ---------- libraries */
$("#libs").addEventListener("click", async e => {
  const b = e.target.closest("[data-a]");
  if (!b) return;
  const path = b.closest(".lib").dataset.path;
  if (b.dataset.a === "open") api.open_folder(path);
  if (b.dataset.a === "upgrade") startJob("apply", S.tracks.filter(t => t.ac === path).map(t => t.id));
  if (b.dataset.a === "remove") { await api.remove_install(path); toast("Library removed from the list", "Its tracks are unchanged."); refresh(); }
});
$("#btnAdd").onclick = async () => {
  const r = await api.add_install();
  if (r.error) toast("Not an Assetto Corsa folder", r.error, true);
  if (r.ok) { toast("Library added"); refresh(); }
};
$("#btnScan").onclick = () => api.scan(true);

/* ---------- jobs */
$("#btnUpgradeAll").onclick = $("#btnUpgradeAll2").onclick = () => startJob("apply", S.tracks.map(t => t.id));
$("#btnCommunity").onclick = () => startJob("community", S.tracks.map(t => t.id));
$("#btnUndoAll").onclick = () => {
  const ids = S.tracks.filter(t => t.state || t.community).map(t => t.id);
  if (!ids.length) { toast("Nothing to undo", "No track has been upgraded by this app."); return; }
  startJob("revert", ids);
};
$("#btnStop").onclick = () => { api.stop(); stopping(false); };
function stopping(closing) {
  $("#jobTitle").textContent = "Stopping…";
  $("#jobSub").textContent = closing ? "Finishing the current step, then the app closes" : "Finishing the current step";
  $("#btnStop").disabled = true;
}
$("#btnClearLog").onclick = () => { $("#log").innerHTML = `<div class="empty-log">Nothing yet.</div>`; };

async function startJob(kind, ids, force = false) {
  if (!ids.length) return;
  if (S.busy) { toast("Already working", "Wait for the current job to finish, or press Stop.", true); return; }
  if (kind === "revert" && ids.length > 1) {
    const ok = await confirmBox("Undo upgrades?", `Remove this app's changes from ${ids.length} tracks. Everything else in their configs stays as it is, and tracks this app built from scratch go back to having no config.`, "Undo upgrades");
    if (!ok) return;
  }
  showJob(JOB_TITLE[kind] || "Working", `Preparing ${ids.length} track${ids.length === 1 ? "" : "s"}…`);
  const started = await api.run(kind, ids, force);
  if (!started) { hideJob(); toast("Couldn't start", "Another job is running, or those tracks are no longer there.", true); }
}

function showJob(title, sub) {
  setBusy(true);
  $("#btnStop").disabled = false;
  $("#jobCard").hidden = false;
  $("#jobTitle").textContent = title;
  $("#jobSub").textContent = sub;
  $("#jobBar").style.width = "0";
}
function hideJob() { setBusy(false); $("#jobCard").hidden = true; }

function setBusy(b) {
  S.busy = b;
  if (b) ["#newBanner", "#newBanner2"].forEach(id => { $(id).hidden = true; });
  ["#btnUpgradeAll", "#btnUpgradeAll2", "#btnUndoAll", "#btnCommunity", "#btnSelUp", "#btnSelUndo"].forEach(s => $(s).disabled = b);
  if (!b) $("#jobCard").hidden = true;
}

const JOB_TITLE = { apply: "Upgrading tracks", revert: "Undoing upgrades", community: "Installing community configs", sync: "Updating graphics packs", restore: "Restoring graphics packs" };
window.onEvent = ev => {
  if (ev.kind === "job") {
    if (ev.status === "start") {
      jobKind = ev.job;
      showJob(JOB_TITLE[ev.job] || "Working", `0 of ${ev.total}`);
    } else if (ev.status === "progress") {
      if ($("#btnStop").disabled) return;
      $("#jobBar").style.width = (ev.total ? ev.done / ev.total * 100 : 100) + "%";
      $("#jobSub").textContent = ev.track ? `${(ev.done + 1).toLocaleString()} of ${ev.total.toLocaleString()} · ${ev.track}` : `${ev.done.toLocaleString()} of ${ev.total.toLocaleString()}`;
    } else if (ev.status === "stopping") {
      stopping(ev.closing);
    } else if (ev.status === "log") {
      log(ev.text);
    } else if (ev.status === "done") {
      hideJob();
      const c = ev.counts || {};
      const parts = Object.entries(c).map(([k, v]) => `${v} ${k}`);
      toast(`${JOB_TITLE[ev.job] || "Job"} finished`, parts.join(" · ") || "Nothing to do");
      log(`<b>Done</b>: ${esc(parts.join(", ") || "nothing to do")}`, true);
      refresh();
      loadPacks(false);
      if (previewRow) { $("#modal").hidden = true; previewRow = null; }
    }
  } else if (ev.kind === "track") {
    updateRow(ev.row);
  } else if (ev.kind === "scan") {
    const btn = $("#btnScan");
    if (ev.status === "start") {
      $("#scanCard").hidden = false; btn.disabled = true; btn.querySelector("span").textContent = "Scanning…";
    } else if (ev.status === "progress") {
      $("#scanPath").textContent = ev.path;
    } else if (ev.status === "done") {
      $("#scanCard").hidden = true; btn.disabled = false; btn.querySelector("span").textContent = "Scan PC";
      if (ev.new && ev.new.length) {
        toast(`Found ${ev.new.length} new ${ev.new.length === 1 ? "library" : "libraries"}`, ev.new.join(", "));
        log(`Scan found: ${esc(ev.new.join(", "))}`, true);
      } else {
        log(`Scan finished: ${ev.total} ${ev.total === 1 ? "library" : "libraries"} on this PC`, true);
      }
      refresh();
    }
  }
};

function updateRow(row) {
  const i = S.tracks.findIndex(t => t.id === row.id);
  if (i < 0) return;
  S.tracks[i] = row;
  const el = [...document.querySelectorAll("#tbody .row")].find(r => r.dataset.id === row.id);
  if (el) {
    const tmp = document.createElement("div");
    tmp.innerHTML = rowHtml(row);
    const fresh = tmp.firstElementChild;
    fresh.classList.add("flash");
    el.replaceWith(fresh);
  }
  const up = S.tracks.filter(x => x.state).length;
  $("#sUp").textContent = up;
  $("#sPending").textContent = S.tracks.length - up;
}

/* ---------- preview */
async function openPreview(x) {
  previewRow = x;
  $("#mTitle").textContent = x.tid;
  $("#mSub").textContent = "Analyzing models…";
  $("#mChips").innerHTML = "";
  $("#mCode").textContent = "";
  $("#mApply").disabled = true;
  $("#modal").hidden = false;
  const r = await api.preview(x.ac, x.tid);
  if (previewRow !== x) return;
  $("#mSub").textContent = r.path;
  if (!r.ok) {
    $("#mCode").textContent = "This track's models can't be read (most likely a protected/encrypted track).\n\n" + r.errors.join("\n");
    return;
  }
  if (!r.did.length) {
    $("#mCode").textContent = "Nothing missing: this track's configs already cover everything Track Upgrader can add.";
    return;
  }
  $("#mChips").innerHTML = r.did.map(u => `<span class="chip">${esc(label(u))}</span>`).join("");
  $("#mCode").innerHTML = highlight(r.block);
  $("#mApply").disabled = S.busy;
}
function highlight(t) {
  return t.split("\n").map(l => {
    if (/^\s*;/.test(l)) return `<span class="c-com">${esc(l)}</span>`;
    if (/^\s*\[/.test(l)) return `<span class="c-sec">${esc(l)}</span>`;
    const m = l.match(/^([^=]+)=(.*)$/);
    return m ? `<span class="c-key">${esc(m[1])}</span>=<span class="c-val">${esc(m[2])}</span>` : esc(l);
  }).join("\n");
}
$("#mClose").onclick = $("#mCancel").onclick = () => { $("#modal").hidden = true; previewRow = null; };
$("#mApply").onclick = () => { if (previewRow) startJob("apply", [previewRow.id], true); };
$("#mOpen").onclick = async () => {
  if (previewRow && !(await api.open_config(previewRow.ac, previewRow.tid)))
    toast("No config file yet", "This track has no ext_config.ini until it's upgraded.");
};

/* ---------- confirm, toast, log */
function confirmBox(title, text, yes) {
  return new Promise(res => {
    $("#cTitle").textContent = title; $("#cText").textContent = text; $("#cYes").textContent = yes || "Confirm";
    $("#confirm").hidden = false;
    const done = v => { $("#confirm").hidden = true; res(v); };
    $("#cYes").onclick = () => done(true);
    $("#cNo").onclick = () => done(false);
  });
}
function toast(title, sub = "", err = false) {
  const el = document.createElement("div");
  el.className = "toast" + (err ? " err" : "");
  el.innerHTML = `<div class="dot"></div><div><div class="toast-t">${esc(title)}</div>${sub ? `<div class="toast-s">${esc(sub)}</div>` : ""}</div>`;
  $("#toasts").appendChild(el);
  setTimeout(() => { el.style.transition = "opacity .3s"; el.style.opacity = 0; setTimeout(() => el.remove(), 300); }, 4200);
}
function log(html, raw = false) {
  const box = $("#log");
  const empty = box.querySelector(".empty-log");
  if (empty) empty.remove();
  const now = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  const row = document.createElement("div");
  row.className = "log-row";
  row.innerHTML = `<time>${now}</time><div>${raw ? html : esc(html)}</div>`;
  box.appendChild(row);
  box.scrollTop = box.scrollHeight;
  while (box.children.length > 400) box.firstChild.remove();
}
const PAGES = ["overview", "tracks", "packs", "libraries", "about"];
document.addEventListener("keydown", e => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement && document.activeElement.tagName);
  if (e.key === "Escape") {
    if (!$("#ctx").hidden) { closeCtx(); return; }
    if (!$("#modal").hidden || !$("#confirm").hidden) {
      if (!$("#confirm").hidden) $("#cNo").click();
      $("#modal").hidden = true; previewRow = null; return;
    }
    if (typing && $("#q").value) { $("#q").value = ""; renderTracks(); return; }
    if (selected.size) { selected.clear(); renderTracks(); }
    return;
  }
  if (!e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (k === "f") { e.preventDefault(); go("tracks"); $("#q").focus(); $("#q").select(); }
  else if (/^[1-5]$/.test(k)) { e.preventDefault(); go(PAGES[+k - 1]); }
  else if (k === "a" && !typing && $("#page-tracks").classList.contains("active")) {
    e.preventDefault();
    visibleTracks().forEach(x => selected.add(x.id));
    renderTracks();
  }
});

/* ---------- graphics packs */
let P = null;
const vt = v => (String(v || "").match(/\d+/g) || [0]).map(Number);
const vcmp = (a, b) => { const x = vt(a), y = vt(b); for (let i = 0; i < Math.max(x.length, y.length); i++) { const d = (x[i] || 0) - (y[i] || 0); if (d) return d; } return 0; };
const PACK_ICON = '<svg viewBox="0 0 24 24"><path d="M12 2l9 5-9 5-9-5zM3 12l9 5 9-5M3 17l9 5 9-5"/></svg>';
const CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12l5 5L20 7"/></svg>';
const ARROW = '<svg viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
const WARN = '<svg viewBox="0 0 24 24"><path d="M12 9v4M12 17h.01M10.3 3.9L2 18a2 2 0 0 0 1.7 3h16.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/></svg>';

async function loadPacks(online = true) {
  if (!api) return;
  P = await api.packs_state(online);
  renderPacks();
}

function packCard(icon, name, desc, rows, foot, legacy) {
  return `<div class="card pack"><div class="pack-top"><div class="pack-ic${legacy ? " muted-ic" : ""}">${icon}</div>
    <div><div class="pack-name">${name}${legacy ? '<span class="tag">Legacy</span>' : ""}</div><div class="pack-desc">${desc}</div></div></div>
    <div class="vers">${rows}</div><div class="pack-foot">${foot}</div></div>`;
}

function verRows(get, best, opts = {}) {
  return P.installs.map(i => {
    const v = get(i);
    let pill;
    if (!v) pill = `<span class="pill off">${opts.missing || "Not installed"}</span>`;
    else if (best && vcmp(v, best) < 0) pill = `<span class="pill warn">Behind</span>`;
    else pill = `<span class="pill up">${opts.okText || "Newest on this PC"}</span>`;
    return `<div class="ver-row"><span class="ver-lib">${esc(i.lib)}</span><span class="ver-v">${esc(v || "-")}</span>${pill}</div>`;
  }).join("");
}

function renderPacks() {
  if (!P) return;
  const ins = P.installs;
  const bestCsp = ins.map(i => i.csp && i.csp.version).filter(Boolean).sort(vcmp).pop();
  const bestPure = ins.map(i => i.pure).filter(Boolean).sort(vcmp).pop();
  const pending = ins.reduce((n, i) => n + i.steps.length, 0);
  $("#navPacks").hidden = pending === 0;
  $("#btnPacksAll").disabled = pending === 0 || S.busy;

  const running = ins.filter(i => i.acs_running).map(i => i.lib);
  $("#packsNotice").hidden = running.length === 0;
  $("#packsNotice").innerHTML = running.length ? `${WARN} Assetto Corsa is running from ${esc(running.join(", "))}. That install can't be updated until the game is closed; others can.` : "";

  const cspFoot = P.csp_latest
    ? `Latest public release: <b style="color:var(--text)">${esc(P.csp_latest)}</b>${P.csp_recommended ? ` · recommended ${esc(P.csp_recommended)}` : ""}<span class="spacer"></span><button class="link" data-url="csp">acstuff.club</button>`
    : `Couldn't check online<span class="spacer"></span><button class="link" data-url="csp">acstuff.club</button>`;
  const pureNewer = bestPure && vcmp(P.pure_latest, bestPure) > 0;
  const pureFoot = (pureNewer ? `Pure ${esc(P.pure_latest)} is out for supporters (you have ${esc(bestPure)})` : `Latest known release: ${esc(P.pure_latest)}`)
    + `<span class="spacer"></span><button class="link" data-url="pure">Get it from Peter Boese</button>`;
  const fRows = ins.map(i => {
    const miss = i.filters_missing || 0;
    return `<div class="ver-row"><span class="ver-lib">${esc(i.lib)}</span><span class="ver-v">${i.filters.length} filters</span>${miss ? `<span class="pill warn">${miss} missing</span>` : `<span class="pill up">Complete</span>`}</div>`;
  }).join("");
  const vaoBest = Math.max(...ins.map(i => i.vao), 0);
  const vRows = ins.map(i => `<div class="ver-row"><span class="ver-lib">${esc(i.lib)}</span><span class="ver-v">${i.vao} patches</span>${i.vao < vaoBest ? `<span class="pill warn">Fewer</span>` : `<span class="pill up">Most on this PC</span>`}</div>`).join("");

  $("#packGrid").innerHTML = [
    packCard(PACK_ICON, "Custom Shaders Patch", "The graphics engine everything else builds on",
      verRows(i => i.csp && i.csp.version, bestCsp), cspFoot),
    packCard(svg("horizon"), "Pure", "Physically based sky, lighting and weather",
      verRows(i => i.pure, bestPure), pureFoot),
    packCard(svg("spark"), "Pure LCS", "Pure's light-calibrated sky and tone mapping",
      verRows(i => i.pure_lcs, ins.map(i => i.pure_lcs).filter(Boolean).sort(vcmp).pop()),
      `Comes with Pure<span class="spacer"></span>`),
    packCard(svg("board"), "Post-processing filters", "Colour grading and tone mapping presets",
      fRows, `Missing filters are copied from your other installs<span class="spacer"></span>`),
    packCard(svg("wall"), "VAO patches", "Baked ambient occlusion for tracks and cars",
      vRows, `Comes with Custom Shaders Patch<span class="spacer"></span>`),
    packCard(svg("rain"), "Sol", "Earlier weather system by the author of Pure",
      verRows(i => i.sol, null, { okText: "Installed" }), `Superseded by Pure; kept where installed<span class="spacer"></span><button class="link" data-url="sol">OverTake</button>`, true),
  ].join("");

  $("#packInstalls").innerHTML = ins.map(i => {
    const body = i.steps.length
      ? `<div class="steps">${i.steps.map(s => `<div class="step">${ARROW}<span>${esc(s.text)}</span></div>`).join("")}</div>`
      : `<div class="ok-line">${CHECK}Up to date with the best packs on this PC</div>`;
    const last = i.backups && i.backups[0];
    const bk = last ? `<div class="bk">Last update ${esc(fmtStamp(last.stamp))}: ${esc(last.summary.join("; ") || "no changes")}</div>` : "";
    return `<div class="card lib" data-path="${esc(i.path)}">
      <div class="lib-top"><div class="lib-ic">${PACK_ICON}</div><div style="min-width:0"><div class="lib-name">${esc(i.lib)}</div><div class="lib-path">${esc(i.path)}</div></div></div>
      ${body}${bk}
      <div class="lib-acts">
        ${i.steps.length ? `<button class="btn primary sm" data-a="sync" ${i.acs_running || S.busy ? "disabled" : ""}>Update this install</button>` : ""}
        <div class="spacer"></div>
        ${last ? `<button class="btn subtle sm" data-a="restore" ${i.acs_running || S.busy ? "disabled" : ""}>Restore previous</button>` : ""}
      </div></div>`;
  }).join("");
}

function fmtStamp(s) {
  const m = String(s).match(/(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/);
  return m ? new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : s;
}

$("#packGrid").addEventListener("click", e => {
  const b = e.target.closest("[data-url]");
  if (b && P) api.open_url(P.links[b.dataset.url]);
});
$("#packInstalls").addEventListener("click", async e => {
  const b = e.target.closest("[data-a]");
  if (!b || b.disabled) return;
  const path = b.closest(".lib").dataset.path;
  const inst = P.installs.find(i => i.path === path);
  if (b.dataset.a === "sync") {
    const ok = await confirmBox(`Update ${inst.lib}?`, inst.steps.map(s => "• " + s.text).join("\n") + "\n\nThe current files are kept as a backup, and Restore previous puts them back.", "Update");
    if (ok && !(await api.packs_sync([path]))) toast("Already working", "Wait for the current job to finish.", true);
  } else if (b.dataset.a === "restore") {
    const ok = await confirmBox(`Restore ${inst.lib}?`, "Put this install's graphics packs back exactly as they were before the last update.", "Restore");
    if (!ok) return;
    if (!(await api.packs_restore(path))) toast("Already working", "Wait for the current job to finish.", true);
  }
});
$("#btnPacksAll").onclick = async () => {
  if (!P) return;
  const targets = P.installs.filter(i => i.steps.length && !i.acs_running);
  if (!targets.length) { toast("Nothing to update", "Close Assetto Corsa if an install is waiting on it."); return; }
  const ok = await confirmBox("Update all installs?", targets.map(i => `${i.lib}:\n` + i.steps.map(s => "  • " + s.text).join("\n")).join("\n\n") + "\n\nCurrent files are backed up first.", "Update");
  if (ok) api.packs_sync(targets.map(i => i.path));
};
$("#btnPacksRefresh").onclick = () => { if (api) { api.packs_state(true).then(p => { P = p; renderPacks(); toast("Checked", "Versions and online releases refreshed"); }); } };
