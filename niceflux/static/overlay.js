// niceflux overlay: adds niceflux to stock Nextflux (decisions 021–029). Plain JavaScript, no build
// step (014). It only ever adds elements next to Nextflux's own, and stays out of the way (pauses)
// if the parts of Nextflux's page it relies on aren't there.
//
//   O1  boot, server/device switches, self-pause, borrowed sign-in (026, 028)
//   O2  the sidebar item, the panel over Nextflux's article column: Home, Digests, Stream (024),
//       dismissing with a menu, swipe and Undo (029)
//   O3  reader controls (025) and the feed strip (023)
//   O4  the settings window: Feeds, Setup, Account (027)
"use strict";

const NF = "/niceflux";
const API = `${NF}/api`;
const OFF_KEY = "niceflux:off";
const MODE_KEY = "niceflux:mode";
const LAST_MODE_KEY = "niceflux:last-mode";   // the niceflux view to return to from the Nextflux tab (034)
const HISTORY_OPEN_KEY = "niceflux:history-open";
const FEEDS_VIEW_KEY = "niceflux:feeds-view";  // Tiers or List on the settings window's Feeds page (036)
const TIERS = [["faves", "Faves", "Every post on Home"], ["following", "Following", "One line on Home"],
  ["background", "Background", "Digests only"], ["stream", "Stream", "Busy feeds, by day"], ["paused", "Paused", "Not fetched in Miniflux"]];
const NAV = [["home", "Home", "home"], ["digests", "Digests", "digest"], ["stream", "Stream", "stream"]];
const UNDO_MS = 5000;
const LONG_PRESS_MS = 500;
const SWIPE_DISMISS_PX = 90;
const SYNC_WAIT_MS = 10000;
const LANDMARK_WAIT_MS = 15000;
const LAYERS = [["faves", "Faves"], ["following", "Following"], ["background", "Background"], ["stream", "Stream"]];
const LAYER_NAMES = { faves: "Faves", following: "Following", background: "Background", stream: "Stream", paused: "Paused" };

const state = {
  signedIn: false,
  mode: null,            // null, or the niceflux view shown over Nextflux's column: home | digests | digest:<cat>:<week> | stream | stream:<cat>
  data: {},              // last response per view
  pending: new Map(),    // dismisses waiting for Undo
  postMeta: new Map(),   // entry id -> {feed_id, layer, rating, feed_title}
  opened: new Map(),     // entry id -> when it was opened here; counts as read until a later fetch (031)
  lastOpenAt: 0,         // views fetched before this are fetched again when shown (031)
  kept: null,            // {post, blog}: the Faves post open in the reader keeps its card until you move on (031)
  history: { posts: [], more: false, loaded: false },  // the sidebar's History (034)
  openLine: null,        // the Following line opened to show its blog's newest posts (035)
  openDigestCat: null,   // the Digests row opened to its recent weeks (039)
  digestMore: false,     // ...and whether "See more" was pressed
  openStory: null,       // the digest story opened to its preview (040)
  openStreamFeeds: new Set(),  // feeds opened on a Stream category's page (041), kept within the Stream
  streamMore: new Set(),       // ...and those showing their older posts too
  readeck: false,        // Readeck is set up: show its view (038)
  paused: false,
  stripOpen: false,
  lastPath: location.pathname,
};

// ---------------------------------------------------------------- helpers

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else if (key === "html") el.innerHTML = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

function fill(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

const ICONS = {
  bookmark: '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>',
  external: '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
  gear: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  sync: '<path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/>',
  panel: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M9 3v18"/>',
  up: '<path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/>',
  frown: '<circle cx="12" cy="12" r="10"/><path d="M16 16s-1.5-2-4-2-4 2-4 2"/><line x1="9" x2="9.01" y1="9" y2="9"/><line x1="15" x2="15.01" y1="9" y2="9"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  rss: '<path d="M4 11a9 9 0 0 1 9 9"/><path d="M4 4a16 16 0 0 1 16 16"/><circle cx="5" cy="19" r="1"/>',
  home: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8"/><path d="M3 10a2 2 0 0 1 .709-1.528l7-5.999a2 2 0 0 1 2.582 0l7 5.999A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  digest: '<path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2"/><path d="M18 14h-8"/><path d="M15 18h-5"/><path d="M10 6h8v4h-8V6Z"/>',
  stream: '<path d="M2 6c.6.5 1.2 1 2.5 1C7 7 7 5 9.5 5c2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/><path d="M2 12c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/><path d="M2 18c.6.5 1.2 1 2.5 1 2.5 0 2.5-2 5-2 2.6 0 2.4 2 5 2 2.5 0 2.5-2 5-2 1.3 0 1.9.5 2.5 1"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  back: '<path d="m15 18-6-6 6-6"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
};

function icon(name, cls = "size-4") {
  return h("span", {
    class: "nf-icon",
    html: `<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="${cls}">${ICONS[name]}</svg>`,
  });
}

// Nextflux shows ages like "2 hours", "a day".
function ago(iso) {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  const units = [[60, "a minute", "minutes", 60], [3600, "an hour", "hours", 3600], [86400, "a day", "days", 86400],
    [2592000, "a month", "months", 2592000], [31536000, "a year", "years", 31536000]];
  if (s < 45) return "just now";
  let label = "";
  for (const [limit, one, many, size] of units) {
    const n = Math.round(s / size);
    if (s >= limit * 0.75 || label === "") label = n <= 1 ? one : `${n} ${many}`;
  }
  return label;
}

function shortAgo(iso) {
  const minutes = Math.max(0, (Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 60) return `${Math.max(1, Math.floor(minutes))}m`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)}h`;
  if (minutes < 20160) return `${Math.floor(minutes / 1440)}d`;
  return `${Math.floor(minutes / 10080)}w`;
}

const isPhone = () => !document.querySelector("#feeds");

class SignedOut extends Error {}

async function api(path, { method = "GET", body } = {}) {
  const resp = await fetch(API + path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (resp.status === 401) {
    state.signedIn = false;
    throw new SignedOut();
  }
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `${resp.status}`);
  return data;
}

function report(error) {
  if (error instanceof SignedOut) { renderPanel(); return; }
  console.warn("niceflux:", error);
  toast(error.message || String(error));
}

let toastTimer = null;
function toast(message, action = null, ms = 4000) {
  let el = document.querySelector(".nf-toast");
  if (!el) { el = h("div", { class: "nf-toast", role: "status" }); document.body.append(el); }
  fill(el, h("span", {}, message),
    action ? h("button", { class: "nf-toast-action", onclick: () => { el.hidden = true; action.run(); } }, action.label) : null);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, ms);
}

// ---------------------------------------------------------------- O1: boot, switches, sign-in

function nextfluxAccount() {
  try {
    const store = JSON.parse(localStorage.getItem("accounts:v1") || "{}");
    return (store.accounts || []).find((a) => a.id === store.activeAccountId) || null;
  } catch {
    return null;
  }
}

async function signIn(credentials) {
  const resp = await fetch(`${NF}/login`, {
    method: "POST", credentials: "same-origin",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify(credentials),
  });
  if (!resp.ok) {
    const data = await resp.json().catch(() => ({}));
    throw new Error(data.detail || `Sign-in failed (${resp.status})`);
  }
  state.signedIn = true;
}

// Borrow Nextflux's sign-in (026): its stored Miniflux account, sent to niceflux once.
async function ensureSession() {
  try {
    const resp = await fetch(`${API}/session`, { credentials: "same-origin" });
    if (resp.ok) { state.signedIn = true; return; }
  } catch { return; }
  const account = nextfluxAccount();
  if (!account) return;
  try {
    if (account.token) await signIn({ token: account.token });
    else if (account.username && account.password) await signIn({ username: account.username, password: account.password });
  } catch (e) {
    console.info("niceflux: couldn't borrow Nextflux's sign-in:", e.message);
  }
}

addEventListener("nextflux:logout", () => {
  fetch(`${NF}/logout`, { method: "POST", credentials: "same-origin" }).catch(() => {});
  state.signedIn = false;
});

function landmarksPresent() {
  return !!document.querySelector("#articles .article-list-panel")
    && !!document.querySelector('.article-list-header [data-sidebar="trigger"]');
}

function checkLandmarks() {
  if (location.pathname.startsWith("/login") || !nextfluxAccount()) return;  // Nextflux's sign-in page
  if (landmarksPresent()) return;
  state.paused = true;
  setMode(null);
  document.querySelectorAll(".nf-group, .nf-panel, .nf-strip, .nf-rate, .nf-reader-chip").forEach((el) => el.remove());
  document.body.append(h("div", { class: "nf-paused", role: "status" },
    "niceflux paused: Nextflux changed",
    h("button", { "aria-label": "Close", onclick: (e) => e.currentTarget.parentElement.remove() }, icon("x"))));
}

// Watch Nextflux redraw and navigate; re-add niceflux's pieces as needed.
function watch(fn) {
  let queued = false;
  const run = () => { queued = false; try { fn(); } catch (e) { console.warn("niceflux:", e); } };
  const schedule = () => { if (!queued) { queued = true; requestAnimationFrame(run); } };
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  for (const name of ["pushState", "replaceState"]) {
    const original = history[name];
    history[name] = function (...args) {
      const result = original.apply(this, args);
      dispatchEvent(new Event("nf:route"));
      return result;
    };
  }
  addEventListener("popstate", schedule);
  addEventListener("nf:route", schedule);
  schedule();
}

function navigate(path) {
  history.pushState(null, "", path);
  dispatchEvent(new PopStateEvent("popstate", { state: null }));
}

function tick() {
  if (state.paused) return;
  const off = localStorage.getItem(OFF_KEY) === "1";
  ensureSidebarItem(off);
  if (off) return;
  if (location.pathname !== state.lastPath) onRouteChange(state.lastPath, location.pathname);
  ensurePanel();
  ensureDigestPage();
  if (state.signedIn) {
    ensureReaderControls();
    ensureStrip();
  }
}

function onRouteChange(from, to) {
  state.lastPath = to;
  // Back to an entry a post was opened from: return to that niceflux view (see openPost), even if
  // the address underneath is one of Nextflux's feed or category pages.
  const openedFrom = history.state?.nfMode;
  if (openedFrom && openedFrom !== state.mode) setMode(openedFrom);
  else if (!openedFrom && state.mode && /^\/(feed|category)\//.test(to)) setMode(null);
  // A post opened anywhere (here or in Nextflux's lists) is read: Nextflux marks it on open (031).
  const opened = to.match(/\/article\/(\d+)/);
  if (opened) noteOpened(Number(opened[1]));
  // Moving on from a post (to the next one, or back to the list): refresh niceflux's view, so read
  // posts leave Faves and their blogs take their place in Following (031).
  if (state.mode && /\/article\//.test(from)) loadView(true);
  if (opened) refreshHistorySoon();
  markSelected();
  renderSidebar();
}

async function boot() {
  try {
    const cfg = await fetch(`${NF}/config`, { credentials: "same-origin" }).then((r) => r.json());
    if (!cfg.overlay) return;  // NICEFLUX_OVERLAY=off: stock Nextflux (028)
    state.readeck = !!cfg.readeck;  // the Readeck view, when it's set up (038)
  } catch {
    return;
  }
  document.documentElement.classList.add("nf");
  watchEntryStatus();
  if (localStorage.getItem(OFF_KEY) !== "1") {
    await ensureSession();
    state.mode = sessionStorage.getItem(MODE_KEY) || null;
  }
  watch(tick);
  setTimeout(checkLandmarks, LANDMARK_WAIT_MS);
  if (state.signedIn && localStorage.getItem(OFF_KEY) !== "1") {
    try {
      const at = Date.now();
      const home = await api("/home");
      home._at = at;
      state.data.home = home;
      if (home.needs_setup) openSettings("setup", { firstRun: true });  // first run (027)
    } catch (e) { report(e); }
    if (historyOpen()) loadHistory();
  }
}

// ---------------------------------------------------------------- O2: sidebar item

function setMode(mode) {
  if (mode !== state.mode) state.openLine = null;  // an opened Following line isn't kept (035)
  if (!(mode === "digests" || mode?.startsWith("digest:"))) { state.openDigestCat = null; state.digestMore = false; }  // kept within Digests (039)
  if (!mode?.startsWith("stream")) { state.openStreamFeeds.clear(); state.streamMore.clear(); }  // kept within the Stream (041)
  state.mode = mode;
  if (mode) { sessionStorage.setItem(MODE_KEY, mode); sessionStorage.setItem(LAST_MODE_KEY, mode); }
  else sessionStorage.removeItem(MODE_KEY);
  document.documentElement.classList.toggle("nf-mode", !!mode);
  renderPanel();
  ensurePanel();  // the panel may not exist yet (entering niceflux); don't wait for the page to change
  updateSidebarActive();
  renderSidebar();
}

function ensureSidebarItem(off) {
  const scopes = [document.querySelector("#feeds"), ...document.querySelectorAll('[data-slot="sheet-content"]')];
  for (const scope of scopes) {
    if (!scope) continue;
    if (!off) { scope.querySelector(".nf-group")?.remove(); ensureTabs(scope); continue; }
    scope.querySelectorAll(".nf-tabs, .nf-nav").forEach((el) => el.remove());
    const existing = scope.querySelector(".nf-group");
    if (existing) {
      if (existing.dataset.off !== String(off)) existing.remove();
      else continue;
    }
    const first = scope.querySelector('[data-sidebar="group"]:not(.nf-group)');
    const menu = first?.querySelector('[data-sidebar="menu"]');
    const item = first?.querySelector('[data-sidebar="menu-item"]');
    const button = first?.querySelector('[data-sidebar="menu-button"]');
    if (!first || !menu || !item || !button) continue;
    const link = h("a", {
      role: "button", tabindex: 0, class: `${button.className} nf-item${off ? " nf-off" : ""}`,
      "data-sidebar": "menu-button", "data-active": String(!!state.mode && !off),
      onclick: (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (off) { localStorage.removeItem(OFF_KEY); location.reload(); return; }
        setMode("home");
        closeSheet();
      },
    },
      icon("layers"),
      h("span", {}, off ? "niceflux · off" : "niceflux"),
      off ? null : h("span", {
        class: "nf-gear", role: "button", tabindex: 0, title: "niceflux settings", "aria-label": "niceflux settings",
        onclick: (e) => { e.preventDefault(); e.stopPropagation(); closeSheet(); openSettings("feeds"); },
      }, icon("gear")),
    );
    const group = h("div", { class: `${first.className} nf-group`, "data-sidebar": "group", "data-off": String(off) },
      h("ul", { class: menu.className, "data-sidebar": "menu" },
        h("li", { class: item.className, "data-sidebar": "menu-item" }, link)));
    first.parentNode.insertBefore(group, first);
  }
}

function updateSidebarActive() {
  document.querySelectorAll(".nf-item").forEach((el) => { el.dataset.active = String(!!state.mode); });
}

// Leaving niceflux: any of Nextflux's own sidebar items.
document.addEventListener("click", (e) => {
  if (!state.mode) return;
  const target = e.target.closest?.('[data-sidebar="menu-button"], [data-sidebar="menu-sub-button"], [data-sidebar="menu-action"]');
  if (target && !target.classList.contains("nf-item") && !target.closest(".nf-group")) setMode(null);
}, true);

// ---- the sidebar's tabs, niceflux's views and History (034)

// Two tabs between Nextflux's sidebar header and its content: niceflux and Nextflux. On the niceflux
// tab, niceflux's own group (views, then History) shows and Nextflux's groups are hidden (CSS).
function ensureTabs(scope) {
  const header = scope.querySelector('[data-sidebar="header"]');
  const first = scope.querySelector('[data-sidebar="group"]:not(.nf-nav):not(.nf-group)');
  const menu = first?.querySelector('[data-sidebar="menu"]');
  const item = first?.querySelector('[data-sidebar="menu-item"]');
  const button = first?.querySelector('[data-sidebar="menu-button"]');
  if (!header || !first || !menu || !item || !button) return;
  if (!scope.querySelector(".nf-tabs")) {
    const tabs = h("div", { class: "nf-tabs", role: "tablist", "aria-label": "niceflux or Nextflux" });
    header.after(tabs);
    renderTabs(tabs);
  }
  if (!scope.querySelector(".nf-nav")) {
    const nav = h("div", { class: `${first.className} nf-nav`, "data-sidebar": "group" });
    Object.assign(nav.dataset, { menu: menu.className, item: item.className, button: button.className.replace(/\bnf-\S+/g, "") });
    first.before(nav);
    renderNav(nav);
  }
}

function renderSidebar() {
  document.querySelectorAll(".nf-tabs").forEach(renderTabs);
  document.querySelectorAll(".nf-nav").forEach(renderNav);
}

function renderTabs(el) {
  const on = !!state.mode;
  fill(el,
    h("button", {
      class: "nf-stab", role: "tab", "aria-selected": String(on),
      onclick: () => { if (!state.mode) setMode(sessionStorage.getItem(LAST_MODE_KEY) || "home"); },
    }, icon("layers", "size-3.5"), "niceflux"),
    h("button", {
      class: "nf-stab", role: "tab", "aria-selected": String(!on),
      onclick: () => { if (state.mode) setMode(null); },
    }, icon("rss", "size-3.5"), "Nextflux"),
    h("button", {
      class: "nf-stab-gear", title: "niceflux settings", "aria-label": "niceflux settings",
      onclick: () => { closeSheet(); openSettings("feeds"); },
    }, icon("gear")));
}

function renderNav(nav) {
  const view = state.mode ? viewName() : null;
  const items = NAV.map(([mode, label, ic]) => h("li", { class: nav.dataset.item, "data-sidebar": "menu-item" },
    h("a", {
      role: "button", tabindex: 0, class: `${nav.dataset.button} nf-navitem`, "data-sidebar": "menu-button",
      "data-active": String(view === mode || (mode === "digests" && view === "digest")),
      onclick: (e) => { e.preventDefault(); setMode(mode); closeSheet(); },
      onkeydown: (e) => { if (e.key === "Enter") { setMode(mode); closeSheet(); } },
    }, icon(ic), h("span", {}, label))));
  const open = historyOpen();
  const readeckItem = !state.readeck ? null : h("ul", { class: `${nav.dataset.menu} nf-nav-readeck`, "data-sidebar": "menu" },
    h("li", { class: nav.dataset.item, "data-sidebar": "menu-item" },
      h("a", {
        role: "button", tabindex: 0, class: `${nav.dataset.button} nf-navitem`, "data-sidebar": "menu-button",
        "data-active": String(view === "readeck"),
        onclick: (e) => { e.preventDefault(); setMode("readeck"); closeSheet(); },
        onkeydown: (e) => { if (e.key === "Enter") { setMode("readeck"); closeSheet(); } },
      }, icon("bookmark"), h("span", {}, "Readeck"))));
  fill(nav,
    h("ul", { class: nav.dataset.menu, "data-sidebar": "menu" }, items),
    readeckItem,
    h("div", { class: "nf-hist" },
      h("button", { class: "nf-hist-head", "aria-expanded": String(open), onclick: toggleHistory },
        h("span", {}, "History"), icon("chevron", "nf-hist-chev")),
      open ? historyList() : null));
}

function historyOpen() {
  try { return localStorage.getItem(HISTORY_OPEN_KEY) !== "0"; } catch { return true; }
}

function toggleHistory() {
  const open = !historyOpen();
  try { localStorage.setItem(HISTORY_OPEN_KEY, open ? "1" : "0"); } catch { /* not remembered */ }
  if (open && !state.history.loaded) loadHistory();
  renderSidebar();
}

function historyList() {
  const hist = state.history;
  if (!hist.loaded) return h("div", { class: "nf-hist-note" }, "Loading…");
  if (!hist.posts.length) return h("div", { class: "nf-hist-note" }, "Posts you read show up here.");
  const openId = location.pathname.match(/\/article\/(\d+)/)?.[1];
  return [
    hist.posts.map((p) => h("a", {
      class: `nf-hist-row${String(p.id) === openId ? " nf-selected" : ""}`, tabindex: 0,
      onclick: () => { openPost(p, "history"); closeSheet(); },
      onkeydown: (e) => { if (e.key === "Enter") { openPost(p, "history"); closeSheet(); } },
    }, h("span", { class: "nf-hist-title" }, p.title || "(untitled)"),
      h("span", { class: "nf-hist-meta" }, `${p.feed_title} · ${ago(p.read_at)}`))),
    hist.more ? h("button", { class: "nf-hist-more", onclick: () => loadHistory(hist.posts.length) }, "Show more") : null,
  ];
}

// The newest page, or the next one for "Show more". A refresh keeps however many were shown.
async function loadHistory(offset = 0) {
  if (!state.signedIn) return;
  try {
    if (offset) {
      const page = await api(`/history?offset=${offset}`);
      state.history = { posts: [...state.history.posts, ...page.posts], more: page.more, loaded: true };
    } else {
      const shown = Math.max(state.history.posts.length, 1);
      let posts = [], more = true;
      while (more && posts.length < shown) {
        const page = await api(`/history?offset=${posts.length}`);
        posts = [...posts, ...page.posts];
        more = page.more;
      }
      state.history = { posts, more, loaded: true };
    }
  } catch (e) {
    if (!(e instanceof SignedOut)) report(e);
  }
  renderSidebar();
}

// Nextflux changes a post's read state with PUT /v1/entries to Miniflux, from the browser (its
// Unread button, or clicks in its own lists). Watch for those so History and niceflux's views
// follow at once: a post marked unread leaves History and shows as unread again (034).
function watchEntryStatus() {
  const { open, send } = XMLHttpRequest.prototype;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    this.nfRequest = { method: String(method).toUpperCase(), url: String(url) };
    return open.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function (body) {
    const req = this.nfRequest;
    if (req?.method === "PUT" && /\/v1\/entries\/?(\?|$)/.test(req.url) && typeof body === "string") {
      this.addEventListener("loadend", () => { if (this.status >= 200 && this.status < 300) entryStatusChanged(body); });
    }
    return send.call(this, body);
  };
}

function entryStatusChanged(body) {
  let change;
  try { change = JSON.parse(body); } catch { return; }
  if (!Array.isArray(change.entry_ids)) return;
  if (change.status === "unread") for (const id of change.entry_ids) state.opened.delete(id);
  state.lastOpenAt = Date.now();  // views fetched before this are fetched again when shown (031)
  if (historyOpen()) loadHistory();
  rerender();
}

let historyTimer = null;
function refreshHistorySoon() {
  if (!historyOpen() || !state.signedIn) return;
  clearTimeout(historyTimer);
  historyTimer = setTimeout(() => loadHistory(), 1500);  // after Miniflux has the read
}

// A feed's favicon from Miniflux, through niceflux (036); the RSS icon if it has none.
const noIcon = new Set();
function feedIcon(feedId) {
  const box = h("span", { class: "nf-feed-icon flex items-center shrink-0 justify-center w-5 h-5 p-0.5 bg-white shadow-custom rounded-sm" });
  if (!feedId || noIcon.has(feedId)) { box.append(icon("rss", "size-3")); return box; }
  box.append(h("img", {
    class: "nf-favicon", src: `${API}/feeds/${feedId}/icon`, alt: "", loading: "lazy",
    onerror: (e) => { noIcon.add(feedId); e.target.replaceWith(icon("rss", "size-3")); },
  }));
  return box;
}

function closeSheet() {
  const sheet = document.querySelector('[data-slot="sheet-content"]');
  if (sheet) document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
}

// ---------------------------------------------------------------- O2: the panel over Nextflux's column

function panelBackground(host) {
  for (let el = host; el; el = el.parentElement) {
    const bg = getComputedStyle(el).backgroundColor;
    if (bg && bg !== "transparent" && !/rgba\(0, 0, 0, 0\)/.test(bg)) return bg;
  }
  return "var(--background)";
}

function ensurePanel() {
  const host = document.querySelector("#articles .article-list-panel");
  const panel = host?.querySelector(":scope > .nf-panel");
  document.documentElement.classList.toggle("nf-mode", !!state.mode);
  if (!state.mode) { panel?.remove(); return; }
  if (!host || panel) return;
  const created = h("div", { class: "nf-panel" });
  created.style.background = panelBackground(host);
  created.style.setProperty("--nf-bg", created.style.background);  // behind the digest page's sticky blog names (033)
  host.append(created);
  renderPanel();
}

function viewName() {
  return (state.mode || "home").split(":")[0];
}

function renderPanel() {
  const panel = document.querySelector("#articles .article-list-panel > .nf-panel");
  if (!state.mode) { panel?.remove(); return; }
  if (!panel) return;
  const trigger = document.querySelector('.article-list-header [data-sidebar="trigger"]');
  const titles = { home: "Home", digests: "Digests", digest: "Digest", stream: "Stream", readeck: "Readeck" };
  const subtitle = h("span", { class: "nf-sub" }, "niceflux");
  const header = h("div", { class: "nf-header" },
    h("button", { class: `${trigger?.className || ""} nf-btn`, "aria-label": "Toggle Sidebar", onclick: () => trigger?.click() }, icon("panel")),
    h("div", { class: "nf-titles" }, h("span", { class: "nf-title" }, titles[viewName()]), subtitle),
    viewName() === "home" ? h("button", { class: "nf-btn", title: "Fetch new posts", "aria-label": "Sync", onclick: (e) => manualSync(e, subtitle) }, icon("sync")) : null,
    viewName() === "readeck" ? h("button", {
      class: "nf-btn", title: "Open Readeck", "aria-label": "Open Readeck",
      onclick: () => { const url = state.data.readeck?.url; if (url) window.open(url, "_blank", "noopener"); },
    }, icon("external")) : null,
    isPhone() ? h("button", { class: "nf-btn", "aria-label": "niceflux settings", onclick: () => openSettings("feeds") }, icon("gear")) : null,
  );
  const scroll = h("div", { class: `nf-scroll${isPhone() ? "" : " nf-no-bar"}` }, h("div", { class: "nf-loading" }, "Loading…"));
  // On desktop the sidebar switches views (034); the floating bar stays on a phone, where it's a drawer.
  const bar = !isPhone() ? null : h("div", { class: "nf-bar-wrap" },
    h("div", { class: "liquid-glass relative inline-flex shrink-0 items-center rounded-full nf-bar", role: "tablist", "aria-label": "niceflux" },
      [["home", "Home", "home"], ["digests", "Digests", "digest"], ["stream", "Stream", "stream"]].map(([mode, label, ic]) =>
        h("button", {
          role: "tab", "aria-selected": String(viewName() === mode || (mode === "digests" && viewName() === "digest")),
          class: "nf-tab", onclick: () => setMode(mode),
        }, icon(ic, "size-3.5"), label))));
  fill(panel, header, scroll, bar);
  if (!state.signedIn) { renderSignIn(scroll); return; }
  loadView(false);
}

async function loadView(refresh) {
  const scroll = document.querySelector(".nf-panel .nf-scroll");
  if (!scroll || !state.signedIn) return;
  const mode = state.mode;
  const view = viewName();
  const cached = state.data[mode];
  // Show what we have, and fetch again if asked to, or if a post was opened since (031).
  if (!refresh && cached) {
    draw(scroll, view, cached);
    if (cached._at > state.lastOpenAt && view !== "readeck") return;  // Readeck is read elsewhere: always ask
  }
  try {
    const at = Date.now();
    let data;
    if (view === "home") data = await api("/home");
    else if (view === "digests") data = await api("/digests");
    else if (view === "stream") data = state.data.stream = await api("/stream");  // the list and each category's page (041)
    else if (view === "readeck") data = await api("/readeck");
    else if (view === "digest") {
      const [, cat, week] = mode.split(":");
      data = await api(`/digests/${cat}${week ? `?week=${week}` : ""}`);
      if (refresh || !state.data.digests) state.data.digests = await api("/digests");
    }
    data._at = at;
    forgetOpened(at);
    state.data[mode] = data;
    if (state.mode !== mode) return;
    draw(scroll, view, data);
  } catch (e) {
    if (e instanceof SignedOut) { renderSignIn(scroll); return; }
    fill(scroll, h("div", { class: "nf-empty" }, e.message));
  }
}

function draw(scroll, view, data) {
  const keep = scroll.scrollTop;
  fill(scroll, renderColumn(view, data));
  scroll.scrollTop = keep;
  ensureDigestPage(true);
  markSelected();
}

function renderSignIn(scroll) {
  const error = h("div", { class: "nf-error", role: "alert" });
  const form = h("form", { class: "nf-signin" },
    h("p", {}, "Sign in to niceflux with your Miniflux account."),
    h("input", { name: "username", placeholder: "Username", autocomplete: "username", autocapitalize: "off", required: true }),
    h("input", { name: "password", type: "password", placeholder: "Password", autocomplete: "current-password", required: true }),
    h("button", { type: "submit", class: "nf-primary" }, "Sign in"),
    error);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    error.textContent = "";
    try {
      await signIn({ username: form.username.value, password: form.password.value });
      renderPanel();
    } catch (err) {
      error.textContent = err.message;
    }
  });
  fill(scroll, form);
}

async function manualSync(event, label) {
  const button = event.currentTarget;
  button.disabled = true;
  label.textContent = "Syncing…";
  try {
    const result = await api("/sync", { method: "POST" });
    if (result.refreshed) await new Promise((r) => setTimeout(r, SYNC_WAIT_MS));
    await loadView(true);
    label.textContent = "synced just now";
  } catch (e) {
    report(e);
    label.textContent = "niceflux";
  } finally {
    button.disabled = false;
  }
}

// ---- Home (024)

const isPending = (id) => [...state.pending.values()].some((item) => item.posts.some((p) => p.id === id));

// Opened posts count as read at once, without waiting for Miniflux (031). Data fetched a little after
// the open is trusted instead, so a post marked unread again in the reader shows as unread.
const OPEN_GRACE_MS = 3000;
const isRead = (post) => post.read || state.opened.has(post.id);

function noteOpened(id) {
  state.opened.set(id, Date.now());
  state.lastOpenAt = Date.now();
}

function forgetOpened(fetchedAt) {
  for (const [id, at] of state.opened) if (at < fetchedAt - OPEN_GRACE_MS) state.opened.delete(id);
}

// The Faves post open in the reader keeps its card, faded, until you move on, even once Miniflux has
// it as read and Home no longer lists it (031).
function keepOpenCard(faves, following) {
  const kept = state.kept;
  const openId = Number(location.pathname.match(/\/article\/(\d+)/)?.[1]);
  if (!kept || kept.post.id !== openId || faves.some((b) => b.posts.some((p) => p.id === openId))) return following;
  const time = (iso) => new Date(iso).getTime();
  const blog = faves.find((b) => b.feed_id === kept.blog.feed_id);
  if (blog) blog.posts = [...blog.posts, kept.post].sort((a, b) => time(b.published_at) - time(a.published_at));
  else {
    faves.push({ ...kept.blog, posts: [kept.post] });
    faves.sort((a, b) => time(b.latest_at) - time(a.latest_at));
  }
  return following.filter((b) => b.feed_id !== kept.blog.feed_id);
}

function renderHome(home) {
  const parts = [];
  const faves = home.faves.map((b) => ({ ...b, posts: b.posts.filter((p) => !isPending(p.id)) })).filter((b) => b.posts.length);
  const following = keepOpenCard(faves, home.following);
  if (faves.length) {
    parts.push(h("div", { class: "nf-sec" }, "Faves"));
    for (const blog of faves) for (const post of blog.posts) parts.push(card(post, blog));
  }
  if (following.length) {
    parts.push(h("div", { class: "nf-sec" }, "Following"));
    for (const blog of following) parts.push(followingLine(blog));
  }
  if (home.suggestion) parts.push(h("div", { class: "nf-suggestion" }, home.suggestion.sentence || ""));
  if (!faves.length && !following.length) {
    parts.push(h("div", { class: "nf-empty" }, "Nothing on Home yet. Move feeds to Faves or Following in niceflux's settings (⚙)."));
  }
  return parts;
}

function card(post, blog) {
  const el = h("div", {
    class: `nf-card${isRead(post) ? " nf-read" : ""} cursor-pointer select-none overflow-hidden p-2 rounded-xl relative transition-background duration-200 bg-transparent hover:bg-popover/70`,
    "data-nf-post": post.id, tabindex: 0,
    onclick: () => openPost(post, "home", blog),
    onkeydown: (e) => { if (e.key === "Enter") openPost(post, "home", blog); },
  },
    h("div", { class: "card-content flex flex-col gap-1" },
      h("div", { class: "card-header flex flex-col gap-1" },
        h("div", { class: "card-meta flex items-start justify-between gap-1" },
          h("div", { class: "card-source flex items-center flex-1 gap-1 min-w-0" },
            h("div", { class: "card-source-content flex gap-1 items-center min-w-0" },
              feedIcon(post.feed_id || blog?.feed_id),
              h("span", { class: "card-source-title text-muted-foreground font-bold text-xs line-clamp-1" }, post.feed_title || blog?.title || ""))),
          h("div", { class: "card-time-wrapper flex items-center gap-1 text-xs text-muted-foreground" },
            h("span", { class: "card-time whitespace-nowrap" }, ago(post.published_at)))),
        h("div", { class: "card-content-body flex gap-2" },
          h("div", { class: "flex flex-col gap-1 flex-1" },
            h("h3", { class: "card-title text-base font-semibold text-wrap break-words text-foreground nf-clamp-3" }, post.title || "(untitled)"),
            h("div", { class: "card-reading-time text-xs text-muted-foreground flex items-center gap-1" },
              icon("clock", "size-3 shrink-0"), h("span", {}, post.reading_time ? `${post.reading_time} min` : "< 1 min")),
            post.preview ? h("span", { class: "card-preview text-sm text-muted-foreground text-wrap break-words w-full max-w-full overflow-hidden nf-clamp-2" }, post.preview) : null,
            post.image ? h("div", { class: "card-image relative bg-secondary rounded-lg shadow-custom overflow-hidden aspect-video w-full" },
              h("div", { class: "card-image-content h-full" },
                h("img", { src: post.image, alt: "", loading: "lazy", class: "object-cover aspect-video w-full", onerror: (e) => e.target.closest(".card-image").remove() }))) : null)))));
  addPostGestures(el, post, blog, "home");
  return el;
}

// The line's post (043): the newest unread of the blog's recent posts, or its newest if none are.
// Posts dismissed here are skipped at once, so a swiped line moves on to the next unread (044).
function shownPost(blog) {
  const recent = blog.recent || [];
  const next = recent.find((p) => !p.read && !isPending(p.id));
  if (next) return { latest: next, unread: true };
  return recent.length ? { latest: recent[0], unread: false } : { latest: blog.latest, unread: blog.unread };
}

function followingLine(blog) {
  const { latest, unread } = shownPost(blog);
  const open = state.openLine === blog.feed_id && latest;
  const el = h("div", {
    class: `nf-line${unread || open ? "" : " nf-faded"}${latest ? "" : " nf-quiet"}${open ? " nf-open" : ""}`,
    "data-nf-post": latest?.id, tabindex: latest ? 0 : null,
    onclick: () => latest && openPost({ ...latest, feed_id: blog.feed_id }, "home"),
    onkeydown: (e) => { if (e.key === "Enter" && latest) openPost({ ...latest, feed_id: blog.feed_id }, "home"); },
  },
    h("div", { class: "nf-line-top" },
      h("span", { class: "nf-line-name" }, feedIcon(blog.feed_id),
        h("span", { class: "nf-line-title" }, blog.title), blog.fave ? h("span", { class: "nf-star", title: "Fave" }, "★") : null,
        latest ? h("span", { class: "nf-line-age" }, `· ${shortAgo(latest.published_at)}`) : null),  // the age follows the name
      // Opens the line to show the blog's newest posts (035). Shown on hover, or always on a phone.
      latest ? h("button", {
        class: "nf-line-chev", "aria-label": open ? `Close ${blog.title}` : `Show ${blog.title}'s newest posts`, "aria-expanded": String(!!open),
        onclick: (e) => { e.stopPropagation(); state.openLine = open ? null : blog.feed_id; rerender(); },
      }, icon("chevron", "size-3.5")) : null),
    open ? null : h("div", { class: "nf-line-sub" }, latest ? latest.title : "nothing in 6 months"),
    open ? h("div", { class: "nf-line-posts" },
      (blog.recent || []).map((p) => h("div", {
        class: `nf-line-post${isRead(p) || isPending(p.id) ? " nf-read" : ""}`, "data-nf-post": p.id, tabindex: 0,
        onclick: (e) => { e.stopPropagation(); openPost({ ...p, feed_id: blog.feed_id }, "home"); },
        onkeydown: (e) => { if (e.key === "Enter") { e.stopPropagation(); openPost({ ...p, feed_id: blog.feed_id }, "home"); } },
      }, h("span", { class: "nf-line-post-title" }, p.title || "(untitled)"), h("span", { class: "nf-line-age" }, shortAgo(p.published_at)))),
      h("button", { class: "nf-line-more", onclick: (e) => { e.stopPropagation(); openFeed(blog.feed_id); } }, `More from ${blog.title} →`)) : null);
  // A closed line acts like a post row: swipe or the menu dismisses the post it shows (044).
  if (latest && !open) {
    addPostGestures(el, latest, { feed_id: blog.feed_id, title: blog.title, posts: blog.recent || [] }, "home");
    return el;
  }
  el.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    openMenu([{ label: "Open feed", run: () => openFeed(blog.feed_id) }], e.clientX, e.clientY);
  });
  return el;
}

// ---- Digests and Stream (024)

// What the column shows for each view. A digest on desktop keeps the list of digests in the column,
// with the open one highlighted, and draws the digest itself as a page in the reader pane (030).
function renderColumn(view, data) {
  if (view === "digest") return isPhone() ? digestPage(data, true) : renderDigests(state.data.digests || { weeks: [] });
  if (view === "stream" && streamCat() && isPhone()) return streamPage(data, streamCat(), true);
  return { home: renderHome, digests: renderDigests, stream: renderStream, readeck: renderReadeck }[view](data);
}

// One row per category (039): click for its newest digest, ⌄ for its recent weeks.
const DIGEST_WEEKS_SHOWN = 3;
const DIGEST_WEEKS_MORE = 9;

function renderDigests(data) {
  if (!data.weeks.length) return h("div", { class: "nf-empty" }, "No digests yet.");
  const cats = new Map();
  for (const week of data.weeks) {      // newest week first
    for (const c of week.categories) {
      Object.assign(c, { week: week.week, label: week.label, partial: week.partial });
      if (!cats.has(c.category_id)) cats.set(c.category_id, { id: c.category_id, title: c.title, weeks: [] });
      cats.get(c.category_id).weeks.push(c);
    }
  }
  return [...cats.values()].sort((a, b) => a.title.localeCompare(b.title)).map(digestCategory);
}

function digestCategory(cat) {
  const newest = cat.weeks[0];
  const open = state.openDigestCat === cat.id;
  const toggle = (e) => {
    e.stopPropagation();
    state.openDigestCat = open ? null : cat.id;
    state.digestMore = false;
    rerender();
  };
  const weekLabel = (w) => w.partial ? `${w.label} · still filling up` : w.label;  // its dates (042)
  return h("div", {
    class: `nf-line nf-dcat${newest.read && !open ? " nf-faded" : ""}${open ? " nf-open" : ""}`, tabindex: 0,
    onclick: () => openDigest(newest, newest.week),
    onkeydown: (e) => { if (e.key === "Enter" && e.target === e.currentTarget) openDigest(newest, newest.week); },
  },
    h("div", { class: "nf-line-top" },
      h("span", { class: "nf-line-name" }, h("span", { class: "nf-line-title" }, cat.title),
        h("span", { class: "nf-line-age" }, `· ${newest.label}`)),
      h("button", {
        class: "nf-line-chev", "aria-expanded": String(open),
        "aria-label": open ? `Close ${cat.title}` : `Show ${cat.title}'s recent digests`, onclick: toggle,
      }, icon("chevron", "size-3.5"))),
    open ? h("div", { class: "nf-line-posts" },
      cat.weeks.slice(0, state.digestMore ? DIGEST_WEEKS_MORE : DIGEST_WEEKS_SHOWN).map((w) => h("div", {
        class: `nf-line-post${w.read ? " nf-read" : ""}${state.mode === `digest:${cat.id}:${w.week}` ? " nf-selected" : ""}`, tabindex: 0,
        onclick: (e) => { e.stopPropagation(); openDigest(w, w.week); },
        onkeydown: (e) => { if (e.key === "Enter") { e.stopPropagation(); openDigest(w, w.week); } },
      }, h("span", { class: "nf-line-post-title" }, weekLabel(w)))),
      !state.digestMore && cat.weeks.length > DIGEST_WEEKS_SHOWN
        ? h("button", { class: "nf-line-more", onclick: (e) => { e.stopPropagation(); state.digestMore = true; rerender(); } }, "See more")
        : null) : null);
}

// No post counts in the list; a digest shows as read once opened (032).
function openDigest(category, week) {
  category.read = true;
  api(`/digests/${category.category_id}/opened?week=${week}`, { method: "POST" }).catch(() => {});
  setMode(`digest:${category.category_id}:${week}`);
  // The page is drawn where the reader is; a post left open there would hide it (030).
  if (/\/article\//.test(location.pathname)) navigate("/");
}

// A digest as a page of stories, grouped by blog (030).
function digestPage(data, inColumn) {
  const blogs = data.blogs.map((b) => ({ ...b, posts: b.posts.filter((p) => !isPending(p.id)) })).filter((b) => b.posts.length);
  const count = blogs.reduce((n, b) => n + b.posts.length, 0);
  return h("article", { class: `nf-page${inColumn ? " nf-page-in-column" : ""}` },
    inColumn ? h("button", { class: "nf-back", onclick: () => setMode("digests") }, icon("back"), "Digests") : null,
    h("div", { class: "nf-page-kicker" }, `${data.range}${data.partial ? " · still filling up" : ""}`),
    h("h1", { class: "nf-page-title" }, data.category),
    h("div", { class: "nf-page-sub" }, count ? `${count} post${count === 1 ? "" : "s"} from ${blogs.length} blog${blogs.length === 1 ? "" : "s"}` : ""),
    blogs.length ? blogs.map((b) => h("section", { class: "nf-page-blog" },
      h("h2", { class: "nf-page-blog-title" },
        feedIcon(b.feed_id),
        h("span", { role: "link", tabindex: 0, onclick: () => openFeed(b.feed_id) }, b.title)),
      b.posts.map((p) => story({ ...p, feed_title: b.title })))) : h("p", { class: "nf-empty" }, "Nothing in this digest."));
}

// A story is its title (033) and thumbnail (037). The first click opens it in place to the start of
// the post; a second click, or Read, opens it in the reader (040).
function story(post) {
  const open = state.openStory === post.id;
  const el = h("div", {
    class: `nf-story${isRead(post) ? " nf-read" : ""}${open ? " nf-open" : ""}`, "data-nf-post": post.id, tabindex: 0,
    "aria-expanded": String(open),
    onclick: () => toggleStory(el, post),
    onkeydown: (e) => { if (e.key === "Enter" && e.target === e.currentTarget) toggleStory(el, post); },
  },
    h("div", { class: "nf-story-body" },
      h("h3", { class: "nf-story-title" }, post.title || "(untitled)"),
      open ? storyPreview(post) : null),
    post.image ? h("img", { class: "nf-story-thumb", src: post.image, alt: "", loading: "lazy", onerror: (e) => e.target.remove() }) : null);  // 037
  addPostGestures(el, post, null, "digest");
  return el;
}

function toggleStory(el, post) {
  if (state.openStory === post.id) return openPost(post, "digest");
  for (const other of el.closest(".nf-page")?.querySelectorAll(".nf-story.nf-open") || []) {
    other.classList.remove("nf-open");
    other.setAttribute("aria-expanded", "false");
    other.querySelector(".nf-story-preview")?.remove();
  }
  state.openStory = post.id;
  el.classList.add("nf-open");
  el.setAttribute("aria-expanded", "true");
  el.querySelector(".nf-story-body").append(storyPreview(post));
}

function storyPreview(post) {
  const age = ago(post.published_at);
  return h("div", { class: "nf-story-preview" },
    post.preview ? h("p", { class: "nf-story-dek" }, post.preview) : null,
    h("div", { class: "nf-story-meta" },
      h("button", { class: "nf-story-read", onclick: (e) => { e.stopPropagation(); openPost(post, "digest"); } }, "Read →"),
      h("span", {}, [post.reading_time ? `${post.reading_time} min` : null,
        age ? (age === "just now" ? age : `${age} ago`) : null].filter(Boolean).join(" · "))));
}

// On desktop, the open digest, or Stream category (041), is a page in Nextflux's reader pane, until a
// story is opened there.
function ensureDigestPage(redraw = false) {
  const reader = document.querySelector("#reader");
  let page = reader?.querySelector(":scope > .nf-digest-page");
  const data = state.mode?.startsWith("digest:") || streamCat() ? state.data[state.mode] : null;
  const show = data && !isPhone() && !/\/article\//.test(location.pathname);
  if (!show) { page?.remove(); return; }
  if (page && page.dataset.mode === state.mode && !redraw) return;
  if (!page) {
    if (getComputedStyle(reader).position === "static") reader.style.position = "relative";
    page = h("div", { class: "nf-digest-page" });
    reader.append(page);
  }
  page.dataset.mode = state.mode;
  const keep = page.scrollTop;
  fill(page, streamCat() ? streamPage(data, streamCat(), false) : digestPage(data, false));
  page.scrollTop = page.dataset.mode === state.mode ? keep : 0;
}

// ---- Readeck (038): unread and partly read bookmarks; each opens in Readeck, in a new tab

function renderReadeck(data) {
  if (!data.bookmarks.length) return h("div", { class: "nf-empty" }, "Nothing unread in Readeck.");
  return data.bookmarks.map((b) => {
    const saved = ago(b.saved_at);
    return h("a", { class: "nf-rd", href: b.link, target: "_blank", rel: "noopener" },
      h("div", { class: "nf-rd-text" },
        h("div", { class: "nf-rd-site" },
          b.icon ? h("img", { class: "nf-rd-icon", src: b.icon, alt: "", loading: "lazy", onerror: (e) => e.target.remove() }) : null,
          h("span", {}, b.site)),
        h("div", { class: "nf-rd-title" }, b.title),
        h("div", { class: "nf-rd-meta" }, [b.reading_time ? `${b.reading_time} min` : null,
          saved ? (saved === "just now" ? "saved just now" : `saved ${saved} ago`) : null].filter(Boolean).join(" · ")),
        b.read_progress > 0 ? h("div", { class: "nf-rd-progress", title: `${b.read_progress}% read` },
          h("i", { style: `width: ${Math.min(100, b.read_progress)}%` })) : null),
      b.thumbnail ? h("img", { class: "nf-rd-thumb", src: b.thumbnail, alt: "", loading: "lazy", onerror: (e) => e.target.remove() }) : null);
  });
}

// Back from reading in Readeck's tab: what's finished there leaves the list.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && state.mode === "readeck") loadView(true);
});

// ---- Stream (041): one row per category; each opens a page of its feeds, each feed opening to its
// posts of the last STREAM_DAYS, grouped by day.
const STREAM_SHOWN = 10;

function streamCat() {
  const m = state.mode?.match(/^stream:(\d+)$/);
  return m ? Number(m[1]) : null;
}

const allRead = (posts) => posts.every((p) => isRead(p));

function renderStream(data) {
  if (!data.categories.length) {
    return h("div", { class: "nf-empty" }, data.feeds ? "Nothing in the Stream right now." : "No feeds are in the Stream. Move busy feeds there in niceflux's settings (⚙).");
  }
  return data.categories.map((cat) => {
    const open = () => openStreamCategory(cat.category_id);
    const selected = streamCat() === cat.category_id;
    return h("div", {
      class: `nf-line nf-dcat${allRead(cat.feeds.flatMap((f) => f.posts)) && !selected ? " nf-faded" : ""}${selected ? " nf-selected" : ""}`,
      tabindex: 0, onclick: open, onkeydown: (e) => { if (e.key === "Enter") open(); },
    }, h("div", { class: "nf-line-top" },
      h("span", { class: "nf-line-name" }, h("span", { class: "nf-line-title" }, cat.title),
        h("span", { class: "nf-line-age" }, `· ${ago(cat.latest_at)}`))));
  });
}

function openStreamCategory(id) {
  setMode(`stream:${id}`);
  // The page is drawn where the reader is; a post left open there would hide it (030).
  if (/\/article\//.test(location.pathname)) navigate("/");
}

// Toggling a feed or "Show older" redraws the page wherever it is.
function redrawPage() {
  if (isPhone()) rerender();
  else ensureDigestPage(true);
}

function streamPage(data, catId, inColumn) {
  const cat = data.categories.find((c) => c.category_id === catId);
  const days = `last ${data.days} day${data.days === 1 ? "" : "s"}`;
  return h("article", { class: `nf-page nf-stream-page${inColumn ? " nf-page-in-column" : ""}` },
    inColumn ? h("button", { class: "nf-back", onclick: () => setMode("stream") }, icon("back"), "Stream") : null,
    h("div", { class: "nf-page-kicker" }, `Stream · ${days}`),
    h("h1", { class: "nf-page-title" }, cat?.title || "Stream"),
    h("div", { class: "nf-page-sub" }, cat ? `${cat.feeds.length} feed${cat.feeds.length === 1 ? "" : "s"}` : ""),
    cat ? cat.feeds.map(streamFeed) : h("p", { class: "nf-empty" }, `Nothing here from the ${days}.`));
}

function streamFeed(feed) {
  const open = state.openStreamFeeds.has(feed.feed_id);
  const posts = feed.posts.filter((p) => !isPending(p.id));
  const toggle = () => {
    if (open) { state.openStreamFeeds.delete(feed.feed_id); state.streamMore.delete(feed.feed_id); }
    else state.openStreamFeeds.add(feed.feed_id);
    redrawPage();
  };
  const shown = open ? posts.slice(0, state.streamMore.has(feed.feed_id) ? posts.length : STREAM_SHOWN) : [];
  const groups = [];
  for (const p of shown) {
    const label = dayLabel(p.published_at);
    if (groups.at(-1)?.label !== label) groups.push({ label, posts: [] });
    groups.at(-1).posts.push(p);
  }
  return h("section", { class: `nf-sfeed${open ? " nf-open" : ""}` },
    h("div", {
      class: `nf-sfeed-head${allRead(posts) && !open ? " nf-faded" : ""}`, role: "button", tabindex: 0,
      "aria-expanded": String(open), onclick: toggle, onkeydown: (e) => { if (e.key === "Enter") toggle(); },
    },
      feedIcon(feed.feed_id),
      h("span", { class: "nf-sfeed-title" }, feed.title),
      h("span", { class: "nf-line-age" }, `· ${ago(feed.latest_at)}`),
      h("span", { class: "nf-sfeed-chev" }, icon("chevron", "size-3.5"))),
    open ? h("div", { class: "nf-sfeed-posts" },
      groups.map((g) => [h("div", { class: "nf-sfeed-day" }, g.label), g.posts.map(streamPost)]),
      shown.length < posts.length ? h("button", {
        class: "nf-line-more", onclick: () => { state.streamMore.add(feed.feed_id); redrawPage(); },
      }, "Show older") : null) : null);
}

function streamPost(post) {
  const age = ago(post.published_at);
  const el = h("div", {
    class: `nf-spost${isRead(post) ? " nf-read" : ""}`, "data-nf-post": post.id, tabindex: 0,
    onclick: () => openPost(post, "stream"),
    onkeydown: (e) => { if (e.key === "Enter") openPost(post, "stream"); },
  },
    h("div", { class: "nf-spost-body" },
      h("h3", { class: "nf-spost-title" }, post.title || "(untitled)"),
      post.preview ? h("p", { class: "nf-spost-dek" }, post.preview) : null,
      h("div", { class: "nf-spost-meta" }, [post.reading_time ? `${post.reading_time} min` : null, age].filter(Boolean).join(" · "))),
    post.image ? h("img", { class: "nf-story-thumb nf-spost-thumb", src: post.image, alt: "", loading: "lazy", onerror: (e) => e.target.remove() }) : null);
  addPostGestures(el, post, null, "stream");
  return el;
}

// Today, Yesterday, then weekday names; a date for anything a week old or more.
function dayLabel(iso) {
  const d = new Date(iso);
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days < 7) return d.toLocaleString("en", { weekday: "long" });
  return d.toLocaleString("en", { weekday: "short", month: "short", day: "numeric" });
}

// ---- opening posts in Nextflux's reader

function openPost(post, source, blog = null) {
  noteOpened(post.id);
  state.kept = blog ? { post, blog } : null;
  api("/events", { method: "POST", body: { events: [{ kind: "open", entry_id: post.id, feed_id: post.feed_id, source }] } }).catch(() => {});
  // Remember the niceflux view on the entry we're leaving, so Back returns to it.
  if (state.mode) history.replaceState({ ...(history.state || {}), nfMode: state.mode }, "");
  navigate(`/article/${post.id}`);
  rerender();  // shows it as read straight away; the refresh comes when you move on (031)
  markReadInNextflux(post.id);
}

// Posts niceflux opens arrive by address, so Nextflux doesn't mark them read, and its reader then
// offers "Read" for a post Miniflux already has as read (niceflux's server marks it). Press that
// button for it once the reader shows the post, so Nextflux's own state (its Unread button, its
// counts) agrees. If the button isn't found, the server's mark still stands.
function markReadInNextflux(id, tries = 20) {
  if (location.pathname !== `/article/${id}`) return;
  const button = document.querySelector('#reader button[aria-label="Read"]');
  if (button) { button.click(); return; }
  if (document.querySelector('#reader button[aria-label="Unread"]') && tries < 18) return;  // already read there
  if (tries > 0) setTimeout(() => markReadInNextflux(id, tries - 1), 150);
}

function openFeed(feedId) {
  setMode(null);
  navigate(`/feed/${feedId}`);
}

function markSelected() {
  const m = location.pathname.match(/\/article\/(\d+)/);
  document.querySelectorAll(".nf-panel [data-nf-post]").forEach((el) => {
    const on = !!m && el.dataset.nfPost === m[1];
    el.classList.toggle("nf-selected", on);
    if (el.classList.contains("nf-card")) el.classList.toggle("bg-popover/70", on);
  });
}

// ---- dismissing (029): menu, swipe on a phone, Undo

function addPostGestures(el, post, blog, source) {
  const menuItems = () => {
    const items = [];
    if (!isRead(post)) items.push({ label: "Dismiss", run: () => dismiss([post], source) });
    if (blog) {
      const unread = blog.posts.filter((p) => !isRead(p) && !isPending(p.id));
      if (unread.length > 1) items.push({ label: `Dismiss this blog's posts (${unread.length})`, run: () => dismiss(unread, source, `${blog.title}: ${unread.length} posts`) });
    }
    items.push({ label: "Open feed", run: () => openFeed(post.feed_id || blog?.feed_id) });
    return items;
  };
  el.addEventListener("contextmenu", (e) => { e.preventDefault(); openMenu(menuItems(), e.clientX, e.clientY); });

  let start = null, dx = 0, swiping = false, pressTimer = null, suppress = false;
  el.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch") return;
    start = { x: e.clientX, y: e.clientY }; dx = 0; swiping = false;
    pressTimer = setTimeout(() => { pressTimer = null; start = null; suppress = true; openMenu(menuItems(), e.clientX, e.clientY, true); }, LONG_PRESS_MS);
  });
  el.addEventListener("pointermove", (e) => {
    if (!start) return;
    const mx = e.clientX - start.x, my = e.clientY - start.y;
    if (Math.abs(mx) > 8 || Math.abs(my) > 8) { clearTimeout(pressTimer); pressTimer = null; }
    if (!swiping && !isRead(post) && mx < -12 && Math.abs(mx) > Math.abs(my) * 1.5) {
      swiping = true; el.classList.add("nf-swiping"); el.setPointerCapture(e.pointerId);
    }
    if (swiping) { dx = Math.min(0, mx); el.style.transform = `translateX(${dx}px)`; }
  });
  const end = () => {
    clearTimeout(pressTimer); pressTimer = null;
    if (swiping) {
      suppress = true;
      el.classList.remove("nf-swiping");
      if (dx < -SWIPE_DISMISS_PX) { el.style.transform = "translateX(-110%)"; setTimeout(() => dismiss([post], source), 120); }
      else el.style.transform = "";
    }
    start = null; swiping = false;
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("click", (e) => { if (suppress) { e.stopImmediatePropagation(); e.preventDefault(); suppress = false; } }, true);
}

function dismiss(posts, source, label = null) {
  posts = posts.filter((p) => !isRead(p) && !isPending(p.id));
  if (!posts.length) return;
  const key = `${Date.now()}-${Math.random()}`;
  const item = { posts, source, timer: setTimeout(() => commitDismiss(key), UNDO_MS) };
  state.pending.set(key, item);
  rerender();
  toast(label ? `Dismissed ${label}` : `Dismissed “${truncate(posts[0].title, 40)}”`, {
    label: "Undo", run: () => { clearTimeout(item.timer); state.pending.delete(key); rerender(); },
  }, UNDO_MS);
}

async function commitDismiss(key) {
  const item = state.pending.get(key);
  if (!item) return;
  try {
    await api("/dismiss", { method: "POST", body: { posts: item.posts.map(({ id, feed_id }) => ({ id, feed_id })), source: item.source } });
    for (const p of item.posts) p.read = true;
  } catch (e) {
    report(e);
  } finally {
    state.pending.delete(key);
    rerender();
  }
}

addEventListener("pagehide", () => {
  for (const [key, item] of state.pending) {
    clearTimeout(item.timer);
    const blob = new Blob([JSON.stringify({ posts: item.posts.map(({ id, feed_id }) => ({ id, feed_id })), source: item.source })], { type: "application/json" });
    navigator.sendBeacon(`${API}/dismiss`, blob);
    state.pending.delete(key);
  }
});

function rerender() {
  const scroll = document.querySelector(".nf-panel .nf-scroll");
  const data = state.data[state.mode];
  if (!scroll || !data) return;
  draw(scroll, viewName(), data);
}

function truncate(text, n) {
  return text && text.length > n ? `${text.slice(0, n - 1)}…` : text || "";
}

// ---- menus, in Nextflux's style

function openMenu(items, x, y, sheet = false) {
  closeMenu();
  const buttons = items.map((it) => h("button", { class: "nf-menu-item", onclick: () => { closeMenu(); it.run(); } }, it.label));
  let menu;
  if (sheet || isPhone()) {
    menu = h("div", { class: "nf-sheet-wrap", id: "nf-menu" }, h("div", { class: "nf-sheet" }, buttons));
    const openedAt = Date.now();
    menu.addEventListener("click", (e) => { if (e.target === menu && Date.now() - openedAt > 600) closeMenu(); });
  } else {
    menu = h("div", { class: "nf-menu", id: "nf-menu", role: "menu" }, buttons);
    menu.style.left = `${Math.min(x, innerWidth - 240)}px`;
    menu.style.top = `${Math.min(y, innerHeight - 40 * items.length - 16)}px`;
  }
  document.body.append(menu);
}

function closeMenu() {
  document.getElementById("nf-menu")?.remove();
}

document.addEventListener("click", (e) => {
  const menu = document.getElementById("nf-menu");
  if (menu && menu.classList.contains("nf-menu") && !menu.contains(e.target)) closeMenu();
}, true);
addEventListener("keydown", (e) => { if (e.key === "Escape") { closeMenu(); } });

// ---------------------------------------------------------------- O3: reader controls (025)

async function postMeta(id, refresh = false) {
  if (!refresh && state.postMeta.has(id)) return state.postMeta.get(id);
  const meta = await api(`/posts/${id}`);
  state.postMeta.set(id, meta);
  return meta;
}

const inFlight = new Set();

function ensureReaderControls() {
  const m = location.pathname.match(/\/article\/(\d+)/);
  if (!m) {
    document.querySelectorAll(".nf-rate, .nf-reader-chip").forEach((el) => el.remove());
    return;
  }
  const id = Number(m[1]);
  const pills = [...document.querySelectorAll('.action-buttons [data-slot="liquid-glass"]')];
  const pill = pills.find((p) => p.classList.contains("ml-auto")) || pills[pills.length - 1];
  const header = document.querySelector("header.article-header > button");
  const haveRate = pill?.querySelector(`.nf-rate[data-entry="${id}"]`);
  const haveChip = header?.querySelector(`.nf-reader-chip[data-entry="${id}"]`);
  if ((haveRate || !pill) && (haveChip || !header)) return;
  if (inFlight.has(id)) return;
  inFlight.add(id);
  postMeta(id).then((meta) => {
    document.querySelectorAll(`.nf-rate:not([data-entry="${id}"]), .nf-reader-chip:not([data-entry="${id}"])`).forEach((el) => el.remove());
    if (pill && !pill.querySelector(`.nf-rate[data-entry="${id}"]`)) {
      const sample = pill.querySelector("button");
      const make = (value, name, label) => h("button", {
        type: "button", class: `${sample?.className || ""} nf-rate`, "data-entry": id, "data-value": value,
        "aria-label": label, title: label, "aria-pressed": String(meta.rating === value),
        onclick: (e) => { e.stopPropagation(); rate(id, value); },
      }, icon(name));
      pill.prepend(make(1, "up", "Liked it"), make(-1, "frown", "Not for me"));
      paintRating(id, meta.rating);
    }
    if (header && !header.querySelector(`.nf-reader-chip[data-entry="${id}"]`)) {
      header.append(h("span", {
        class: "nf-chip nf-reader-chip", "data-entry": id, role: "button", tabindex: 0, title: "This feed's niceflux layer",
        onclick: (e) => { e.stopPropagation(); e.preventDefault(); layerMenu(meta.feed_id, meta.layer, e.clientX, e.clientY, () => postMeta(id, true).then(paintChip)); },
      }, h("span", { class: "nf-dot" }), LAYER_NAMES[meta.layer] || meta.layer, icon("chevron", "size-3")));
    }
  }).catch((e) => {
    if (!(e instanceof SignedOut)) console.info("niceflux: no controls for this post:", e.message);
  }).finally(() => inFlight.delete(id));
}

function paintRating(id, rating) {
  document.querySelectorAll(`.nf-rate[data-entry="${id}"]`).forEach((b) => {
    const on = Number(b.dataset.value) === rating;
    b.setAttribute("aria-pressed", String(on));
    b.classList.toggle("nf-on", on);
  });
}

function paintChip(meta) {
  document.querySelectorAll(`.nf-reader-chip[data-entry="${meta.id}"]`).forEach((chip) => {
    fill(chip, h("span", { class: "nf-dot" }), LAYER_NAMES[meta.layer] || meta.layer, icon("chevron", "size-3"));
  });
}

async function rate(id, value) {
  const meta = await postMeta(id);
  const next = meta.rating === value ? 0 : value;
  const before = meta.rating;
  meta.rating = next || null;
  paintRating(id, meta.rating);
  try {
    await api(`/posts/${id}/rating`, { method: "PUT", body: { rating: next, feed_id: meta.feed_id } });
  } catch (e) {
    meta.rating = before;
    paintRating(id, before);
    report(e);
  }
}

// The layer menu: the reader chip and the feed strip share it.
function layerMenu(feedId, current, x, y, after = () => {}) {
  const items = LAYERS.map(([layer, label]) => ({
    label: layer === current ? `${label}  ✓` : label,
    run: () => moveFeed(feedId, layer, current, after),
  }));
  items.push({ label: current === "paused" ? "Resume in Miniflux" : "Pause in Miniflux…", run: () => {
    if (current === "paused") moveFeed(feedId, "following", current, after);
    else if (confirm("Pause this feed in Miniflux? It stops fetching new posts until you resume it.")) moveFeed(feedId, "paused", current, after);
  } });
  items.push({ label: "Open feed", run: () => openFeed(feedId) });
  openMenu(items, x, y);
}

async function moveFeed(feedId, layer, previous, after = () => {}) {
  if (layer === previous) return;
  try {
    await api(`/feeds/${feedId}/layer`, { method: "PUT", body: { layer } });
    state.data = {};
    for (const meta of state.postMeta.values()) if (meta.feed_id === feedId) meta.layer = layer;
    after();
    refreshStrip();
    toast(`Moved to ${LAYER_NAMES[layer]}`, { label: "Undo", run: () => moveFeed(feedId, previous, layer, after) });
  } catch (e) {
    report(e);
  }
}

// ---------------------------------------------------------------- O3: the feed strip (023)

function ensureStrip() {
  const m = location.pathname.match(/^\/feed\/(\d+)/);
  const content = document.querySelector('#articles [data-slot="scroll-area-content"]');
  const existing = document.querySelector(".nf-strip");
  if (!m || state.mode || !content) { existing?.remove(); return; }
  if (existing && existing.dataset.feed === m[1] && existing.parentElement === content) return;
  existing?.remove();
  const strip = h("div", { class: "nf-strip", "data-feed": m[1] });
  content.prepend(strip);
  loadStrip(strip, Number(m[1]));
}

function refreshStrip() {
  const strip = document.querySelector(".nf-strip");
  if (strip) loadStrip(strip, Number(strip.dataset.feed));
}

async function loadStrip(strip, feedId) {
  try {
    const feed = await api(`/feeds/${feedId}`);
    if (!strip.isConnected) return;
    renderStrip(strip, feed);
  } catch (e) {
    if (!(e instanceof SignedOut)) strip.remove();
  }
}

function renderStrip(strip, feed) {
  const open = state.stripOpen || !!feed.suggestion;
  const sq = h("span", { class: "nf-squares", title: "Newest on the left: read · cleared in bulk · dismissed · unread" },
    feed.squares.map((how) => h("i", { class: `nf-sq nf-sq-${how}` })));
  const recent = feed.stats.recent;
  const chip = h("span", {
    class: "nf-chip", role: "button", tabindex: 0,
    onclick: (e) => { e.stopPropagation(); layerMenu(feed.feed_id, feed.layer, e.clientX, e.clientY, () => refreshStrip()); },
  }, h("span", { class: "nf-dot" }), LAYER_NAMES[feed.layer] || feed.layer, icon("chevron", "size-3"));
  const line = h("div", { class: "nf-strip-line" }, chip, sq,
    h("span", { class: "nf-muted" }, recent ? `${feed.stats.recent_read} of ${recent}` : "no posts"),
    h("button", { class: "nf-strip-toggle", "aria-label": open ? "Less" : "More", onclick: () => { state.stripOpen = !open; renderStrip(strip, feed); } }, icon("chevron", `size-4${open ? " nf-flip" : ""}`)));
  const detail = open ? h("div", { class: "nf-strip-detail" },
    h("div", { class: "nf-seg", role: "group", "aria-label": "Layer" },
      LAYERS.map(([layer, label]) => h("button", {
        class: layer === feed.layer ? "nf-on" : "", "aria-pressed": String(layer === feed.layer),
        onclick: () => moveFeed(feed.feed_id, layer, feed.layer, () => refreshStrip()),
      }, label))),
    h("div", {}, recent ? `You read ${feed.stats.recent_read} of its last ${recent} posts, one at a time.` : "No posts in the last 6 months.",
      feed.stats.bulk ? ` ${feed.stats.bulk} cleared in bulk.` : "", feed.stats.dismissed ? ` ${feed.stats.dismissed} dismissed.` : "",
      feed.site_url ? h("a", { href: feed.site_url, target: "_blank", rel: "noopener", class: "nf-link" }, " Open site ↗") : null),
    feed.suggestion ? h("div", { class: "nf-strip-sugg" }, feed.suggestion.sentence) : null) : null;
  fill(strip, line, detail);
}

// ---------------------------------------------------------------- O4: the settings window (027)

function openSettings(section = "feeds", { firstRun = false } = {}) {
  closeSettings();
  const body = h("div", { class: "nf-win-body" });
  const nav = h("nav", { class: "nf-win-nav" },
    h("div", { class: "nf-win-brand" }, icon("layers"), "niceflux"),
    [["feeds", "Feeds"], ["setup", "Setup"], ["account", "Account"]].map(([id, label]) =>
      h("button", { class: `nf-win-tab${id === section ? " nf-on" : ""}`, "data-section": id, onclick: () => showSection(id) }, label)));
  const win = h("div", { class: "nf-win-wrap", id: "nf-settings", onclick: (e) => { if (e.target.id === "nf-settings" && !firstRun) closeSettings(); } },
    h("div", { class: "nf-win", role: "dialog", "aria-label": "niceflux settings" },
      h("button", { class: "nf-win-close", "aria-label": "Close", onclick: closeSettings }, icon("x")),
      nav, body));
  document.body.append(win);

  function showSection(id) {
    nav.querySelectorAll(".nf-win-tab").forEach((b) => b.classList.toggle("nf-on", b.dataset.section === id));
    ({ feeds: sectionFeeds, setup: sectionSetup, account: sectionAccount })[id](body, { firstRun });
  }
  showSection(section);
}

function closeSettings() {
  document.getElementById("nf-settings")?.remove();
}

async function sectionFeeds(body) {
  fill(body, h("h2", {}, "Feeds"), h("p", { class: "nf-muted" }, "Loading…"));
  let data;
  try { data = await api("/curate"); } catch (e) { fill(body, h("h2", {}, "Feeds"), h("p", {}, e.message)); return; }
  const order = ["faves", "following", "stream", "background", "paused"];
  let filter = "all";
  // Sorting (030): by name (A–Z first), by how often a feed posts, or by how much of it you read.
  const SORTS = {
    name: { label: "Name", first: "asc", key: (f) => f.title.toLowerCase() },
    frequent: { label: "Most frequent", first: "desc", key: (f) => f.posts_30d },
    read: { label: "Most read", first: "desc", key: (f) => (f.recent ? f.recent_read / f.recent : -1) + f.recent_read / 1000 },
  };
  let sort = "name";
  let direction = "asc";
  const list = h("div", { class: "nf-win-list" });
  const directionButton = h("button", {
    class: "nf-sort-dir", title: "Reverse the order", "aria-label": "Reverse the order",
    onclick: () => { direction = direction === "asc" ? "desc" : "asc"; drawList(); },
  });
  const sortSelect = h("select", {
    class: "nf-sort", "aria-label": "Sort feeds",
    onchange: (e) => { sort = e.target.value; direction = SORTS[sort].first; drawList(); },
  }, Object.entries(SORTS).map(([id, s]) => h("option", { value: id, selected: id === sort }, s.label)));
  const counts = Object.fromEntries(order.map((l) => [l, data.feeds.filter((f) => f.layer === l && !f.hidden).length]));
  const filters = h("div", { class: "nf-filters" },
    [["all", `All ${data.feeds.length}`], ...order.map((l) => [l, `${LAYER_NAMES[l]} ${counts[l]}`])].map(([id, label]) =>
      h("button", { class: id === "all" ? "nf-on" : "", "data-filter": id, onclick: (e) => {
        filter = id;
        filters.querySelectorAll("button").forEach((b) => b.classList.toggle("nf-on", b.dataset.filter === id));
        drawList();
      } }, label)));
  const drawList = () => {
    const feeds = data.feeds
      .filter((f) => filter === "all" || (f.layer === filter && !f.hidden))
      .sort((a, b) => {
        if (a.hidden !== b.hidden) return a.hidden - b.hidden;  // hidden feeds always last
        const ka = SORTS[sort].key(a), kb = SORTS[sort].key(b);
        const cmp = typeof ka === "string" ? ka.localeCompare(kb) : ka - kb;
        return (direction === "asc" ? cmp : -cmp) || a.title.localeCompare(b.title);
      });
    directionButton.textContent = sort === "name"
      ? (direction === "asc" ? "A → Z" : "Z → A")
      : (direction === "desc" ? "Highest first" : "Lowest first");
    fill(list, feeds.map((f) => {
      const facts = [f.category, f.last_post_at ? `last posted ${ago(f.last_post_at)} ago` : "no posts in 6 months",
        `${f.posts_30d} in 30 days`, f.recent ? `read ${f.recent_read} of last ${f.recent}` : null].filter(Boolean).join(" · ");
      const row = h("div", { class: `nf-win-row${f.hidden ? " nf-faded" : ""}` },
        h("div", { class: "nf-win-what" }, h("b", {}, f.title), h("small", {}, f.hidden ? `${f.category} · hidden in Miniflux` : facts)));
      if (!f.hidden) {
        const select = h("select", { "aria-label": `Layer for ${f.title}` },
          [...LAYERS, ["paused", "Paused"]].map(([l, label]) => h("option", { value: l, selected: l === f.layer }, label)));
        select.addEventListener("change", async () => {
          select.disabled = true;
          try {
            await api(`/feeds/${f.feed_id}/layer`, { method: "PUT", body: { layer: select.value } });
            f.layer = select.value;
            state.data = {};
            toast(`${f.title} → ${LAYER_NAMES[select.value]}`);
          } catch (e) { select.value = f.layer; report(e); } finally { select.disabled = false; }
        });
        row.append(select, h("button", {
          class: "nf-icon-btn", title: `Unsubscribe from ${f.title}`, "aria-label": `Unsubscribe from ${f.title}`,
          onclick: async () => {
            if (!confirm(`Unsubscribe from ${f.title}? Miniflux deletes its posts too. This can't be undone.`)) return;
            try { await api(`/feeds/${f.feed_id}`, { method: "DELETE" }); state.data = {}; toast(`Unsubscribed from ${f.title}`); sectionFeeds(body); }
            catch (e) { report(e); }
          },
        }, icon("trash")));
      }
      return row;
    }));
  };
  drawList();
  // Two views (036): Tiers, a row per layer with a draggable tile per feed, and List.
  let view = "tiers";
  try { view = localStorage.getItem(FEEDS_VIEW_KEY) || "tiers"; } catch { /* default */ }
  const intro = h("p", { class: "nf-muted" });
  const holder = h("div", {});
  const tools = h("div", { class: "nf-feeds-tools" }, filters, h("div", { class: "nf-sort-wrap" }, h("span", { class: "nf-muted" }, "Sort"), sortSelect, directionButton));
  const viewSwitch = h("div", { class: "nf-seg", role: "tablist", "aria-label": "Feeds view" });
  const showView = (v) => {
    view = v;
    try { localStorage.setItem(FEEDS_VIEW_KEY, v); } catch { /* not remembered */ }
    fill(viewSwitch, [["tiers", "Tiers"], ["list", "List"]].map(([id, label]) =>
      h("button", { role: "tab", "aria-selected": String(id === view), onclick: () => showView(id) }, label)));
    if (view === "tiers") {
      intro.textContent = isPhone() || matchMedia("(hover: none)").matches
        ? "Every feed in Miniflux and its layer. Tap a feed to move it."
        : "Every feed in Miniflux and its layer. Drag a feed to another row to move it, or click it for more.";
      fill(holder, feedTiers(data.feeds, () => sectionFeeds(body)));
    } else {
      intro.textContent = "Every feed in Miniflux, its layer, and how you've been reading it.";
      drawList();
      fill(holder, tools, list);
    }
  };
  fill(body, h("h2", {}, "Feeds"), intro, viewSwitch, holder);
  showView(view);
}

// ---- the tier list (036)

function feedTiers(feeds, reload) {
  const wrap = h("div", { class: "nf-tiers" });
  let dragging = null;
  const draw = () => {
    fill(wrap, TIERS.map(([layer, label, what]) => {
      const inRow = feeds.filter((f) => f.layer === layer)
        .sort((a, b) => (a.hidden - b.hidden) || a.title.localeCompare(b.title));
      const row = h("div", { class: "nf-tier", "data-layer": layer },
        h("div", { class: "nf-tier-label" }, h("b", {}, h("span", { class: `nf-tier-dot nf-dot-${layer}` }), label), h("small", {}, what)),
        h("div", { class: "nf-tier-tiles" },
          inRow.length ? inRow.map(tile) : h("span", { class: "nf-tier-empty" },
            layer === "paused" ? "Drop a feed here to pause it in Miniflux" : "No feeds")));
      row.addEventListener("dragover", (e) => { if (dragging) { e.preventDefault(); row.classList.add("nf-drop"); } });
      row.addEventListener("dragleave", (e) => { if (!row.contains(e.relatedTarget)) row.classList.remove("nf-drop"); });
      row.addEventListener("drop", (e) => {
        e.preventDefault();
        row.classList.remove("nf-drop");
        if (dragging) move(dragging, layer);
      });
      return row;
    }));
  };
  const tile = (f) => {
    const el = h("button", {
      class: `nf-tile${f.hidden ? " nf-tile-hidden" : ""}`, draggable: f.hidden ? null : "true",
      title: f.hidden ? `${f.title} · hidden in Miniflux` : f.title,
      onclick: (e) => details(f, e.currentTarget),
      onkeydown: (e) => {
        if (f.hidden || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
        e.preventDefault();
        const i = TIERS.findIndex(([l]) => l === f.layer) + (e.key === "ArrowUp" ? -1 : 1);
        if (TIERS[i]) move(f, TIERS[i][0], true);
      },
    }, feedIcon(f.feed_id), h("span", { class: "nf-tile-name" }, f.title),
      f.hidden ? h("span", { class: "nf-tile-note" }, "hidden") : h("span", { class: "nf-squares nf-squares-sm", "aria-hidden": "true" },
        (f.squares || []).map((how) => h("i", { class: `nf-sq nf-sq-${how}` }))));
    el.addEventListener("dragstart", (e) => { dragging = f; el.classList.add("nf-dragging"); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", f.title); });
    el.addEventListener("dragend", () => { dragging = null; el.classList.remove("nf-dragging"); wrap.querySelectorAll(".nf-drop").forEach((r) => r.classList.remove("nf-drop")); });
    return el;
  };
  const move = async (f, layer, refocus = false) => {
    const previous = f.layer;
    if (layer === previous || f.hidden) return;
    if (layer === "paused" && !confirm(`Pause ${f.title} in Miniflux? It stops fetching new posts until you move it out of Paused.`)) return;
    f.layer = layer;
    draw();
    try {
      await api(`/feeds/${f.feed_id}/layer`, { method: "PUT", body: { layer } });
      state.data = {};
      toast(`${f.title} → ${LAYER_NAMES[layer]}`, { label: "Undo", run: () => move(f, previous) });
    } catch (e) {
      f.layer = previous;
      draw();
      report(e);
    }
    if (refocus) [...wrap.querySelectorAll(".nf-tile")].find((t) => t.title === f.title)?.focus();
  };
  // Click (or tap) a tile: its numbers, the layers, Open feed and Unsubscribe.
  const details = (f, anchor) => {
    document.querySelector(".nf-tile-pop")?.remove();
    const facts = f.hidden ? `${f.category} · hidden in Miniflux; un-hide it there`
      : [f.category, f.last_post_at ? `last posted ${ago(f.last_post_at)} ago` : "no posts in 6 months", `${f.posts_30d} in 30 days`].join(" · ");
    const pop = h("div", { class: "nf-tile-pop", role: "dialog", "aria-label": f.title },
      h("b", {}, f.title), h("div", { class: "nf-muted" }, facts),
      f.recent ? h("div", { class: "nf-muted" }, `You read ${f.recent_read} of its last ${f.recent} posts, one at a time.`) : null,
      f.hidden ? null : h("div", { class: "nf-tile-layers" }, TIERS.map(([layer, label]) => h("button", {
        class: layer === f.layer ? "nf-on" : "", onclick: () => { pop.remove(); move(f, layer); },
      }, h("span", { class: `nf-tier-dot nf-dot-${layer}` }), layer === "paused" ? "Pause in Miniflux…" : label))),
      h("div", { class: "nf-tile-actions" },
        h("button", { onclick: () => { pop.remove(); closeSettings(); openFeed(f.feed_id); } }, "Open feed"),
        f.hidden ? null : h("button", { class: "nf-danger", onclick: async () => {
          pop.remove();
          if (!confirm(`Unsubscribe from ${f.title}? Miniflux deletes its posts too. This can't be undone.`)) return;
          try { await api(`/feeds/${f.feed_id}`, { method: "DELETE" }); state.data = {}; toast(`Unsubscribed from ${f.title}`); reload(); }
          catch (e) { report(e); }
        } }, "Unsubscribe…")));
    document.body.append(pop);  // not inside the window, which clips what overflows it
    if (!matchMedia("(max-width: 767px)").matches) {
      const a = anchor.getBoundingClientRect();
      pop.style.left = `${Math.max(8, Math.min(a.left, innerWidth - pop.offsetWidth - 8))}px`;
      const below = a.bottom + 6;
      pop.style.top = `${below + pop.offsetHeight > innerHeight - 8 ? Math.max(8, a.top - 6 - pop.offsetHeight) : below}px`;
    }
    const close = () => { pop.remove(); document.removeEventListener("pointerdown", away, true); document.removeEventListener("keydown", esc, true); };
    const away = (e) => { if (!pop.contains(e.target) && e.target !== anchor) close(); };
    const esc = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); anchor.focus(); } };
    setTimeout(() => { document.addEventListener("pointerdown", away, true); document.addEventListener("keydown", esc, true); });
  };
  draw();
  return wrap;
}

async function sectionSetup(body, { firstRun }) {
  fill(body, h("h2", {}, firstRun ? "Set up niceflux" : "Setup"), h("p", { class: "nf-muted" }, "Looking at your history in Miniflux…"));
  let data;
  try { data = await api("/setup"); } catch (e) { fill(body, h("h2", {}, "Setup"), h("p", {}, e.message)); return; }
  const choices = new Map(data.feeds.map((f) => [f.feed_id, f.proposed]));
  const order = ["faves", "following", "stream", "background", "paused"];
  const groups = order.map((layer) => {
    const feeds = data.feeds.filter((f) => f.proposed === layer);
    if (!feeds.length) return null;
    return [
      h("div", { class: "nf-sec" }, `${LAYER_NAMES[layer]} · ${feeds.length}`),
      feeds.map((f) => h("div", { class: "nf-win-row" },
        h("div", { class: "nf-win-what" }, h("b", {}, f.title), h("small", {}, f.reason)),
        h("select", { "aria-label": `Layer for ${f.title}`, onchange: (e) => choices.set(f.feed_id, e.target.value) },
          [...LAYERS, ["paused", "Paused"]].map(([l, label]) => h("option", { value: l, selected: l === f.proposed }, label))))),
    ];
  });
  const apply = async (assignments, buttons) => {
    buttons.forEach((b) => { b.disabled = true; });
    try {
      await api("/setup", { method: "POST", body: { feeds: assignments } });
      state.data = {};
      closeSettings();
      toast("Layers set. niceflux is in the sidebar.");
      if (!state.mode) setMode("home"); else loadView(true);
    } catch (e) {
      report(e);
      buttons.forEach((b) => { b.disabled = false; });
    }
  };
  const allFollowing = h("button", { class: "nf-secondary" }, "All in Following");
  const useThese = h("button", { class: "nf-primary" }, "Use these");
  allFollowing.onclick = () => apply(data.feeds.map((f) => ({ feed_id: f.feed_id, layer: f.current === "paused" ? "paused" : "following" })), [allFollowing, useThese]);
  useThese.onclick = () => apply([...choices].map(([feed_id, layer]) => ({ feed_id, layer })), [allFollowing, useThese]);
  fill(body,
    h("h2", {}, firstRun ? "Set up niceflux" : "Propose layers again"),
    h("p", { class: "nf-muted" }, "Based on what Miniflux still has (up to 180 days). Change any of them now, or later in Feeds. Nothing moves until you choose below.",
      data.hidden ? ` ${data.hidden} feed${data.hidden === 1 ? " is" : "s are"} hidden in Miniflux and left out.` : ""),
    data.feeds.length ? groups : h("p", {}, "No feeds in Miniflux yet."),
    h("div", { class: "nf-win-foot" }, allFollowing, useThese));
}

function sectionAccount(body) {
  const signOut = async (everywhere) => {
    if (everywhere && !confirm("Sign niceflux out on every device?")) return;
    await fetch(everywhere ? `${API}/sessions/revoke` : `${NF}/logout`, { method: "POST", credentials: "same-origin" }).catch(() => {});
    state.signedIn = false;
    closeSettings();
    renderPanel();
    toast("Signed out of niceflux");
  };
  fill(body,
    h("h2", {}, "Account"),
    h("div", { class: "nf-win-row" }, h("div", { class: "nf-win-what" }, h("b", {}, "Sign out of niceflux"), h("small", {}, "Nextflux stays signed in. niceflux signs you back in from Nextflux next time.")),
      h("button", { class: "nf-secondary", onclick: () => signOut(false) }, "Sign out")),
    h("div", { class: "nf-win-row" }, h("div", { class: "nf-win-what" }, h("b", {}, "Sign out everywhere"), h("small", {}, "Ends niceflux's sessions on every device.")),
      h("button", { class: "nf-secondary", onclick: () => signOut(true) }, "Sign out everywhere")),
    h("div", { class: "nf-win-row" }, h("div", { class: "nf-win-what" }, h("b", {}, "Turn off niceflux on this device"), h("small", {}, "Nextflux goes back to how it was. A small item in the sidebar turns niceflux back on.")),
      h("button", { class: "nf-secondary", onclick: () => { localStorage.setItem(OFF_KEY, "1"); sessionStorage.removeItem(MODE_KEY); location.reload(); } }, "Turn off")));
}

// ---------------------------------------------------------------- start

boot().catch((e) => console.warn("niceflux:", e));
