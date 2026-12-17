// niceflux prototype (milestones M1–M3). Plain JavaScript, no build step (decision 014).
//
// Routes live in the URL hash (decision 012). List views fill the left pane on desktop and the
// whole screen on mobile; a post opens beside them (desktop) or over them (mobile):
//   #/                      Home              #/stream            the Stream
//   #/digests               every week        #/digest/{cat}/{w}  one digest
//   #/blog/{feed}           a blog's page     ...?post={id}       with that post open
// Full-width pages: #/login, #/setup, #/curate, #/talking.
"use strict";

const BOUNCE_MS = 10_000;        // time in the reader before a post counts as read (006)
const SYNC_WAIT_MS = 10_000;     // Miniflux fetches in the background; reload after this (019)
const UNDO_MS = 5_000;           // a dismiss waits this long for Undo before reaching Miniflux (011)
const SWIPE_DISMISS_PX = 90;     // swipe a row left this far to dismiss it
const LONG_PRESS_MS = 500;
const FOLLOWING_PAGE = 30;
const LAYER_NAMES = { faves: "Faves", following: "Following", stream: "Stream", background: "Background", paused: "Paused" };
const LAYER_ORDER = ["faves", "following", "stream", "background", "paused"];

const state = {
  config: {},        // /api/session: nextflux_url, linkflux
  home: null,        // last /api/home response
  view: null,        // {name, args, data, source} for the list pane
  query: "",
  shown: FOLLOWING_PAGE,
  postId: null,      // the post open in the reader
  post: null,        // its content response
  readTimer: null,
  visibleMs: 0,
  pending: new Map(),  // dismisses waiting for Undo: key → {posts, source, timer}
  events: [],
};

// ---------------------------------------------------------------- helpers

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "class") el.className = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

// replaceChildren with nested arrays and empty slots allowed, like h()'s children.
function fill(el, ...children) {
  el.replaceChildren(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
}

function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function ago(iso) {
  if (!iso) return "";
  const minutes = Math.max(0, (Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${Math.floor(minutes)}m`;
  const hours = minutes / 60;
  if (hours < 24) return `${Math.floor(hours)}h`;
  const days = hours / 24;
  if (days < 14) return `${Math.floor(days)}d`;
  if (days < 60) return `${Math.floor(days / 7)}w`;
  return `${Math.floor(days / 30)}mo`;
}

function since(iso) {
  const text = ago(iso);
  return text === "just now" || !text ? text : `${text} ago`;
}

const minutes = (n) => (n ? `${n} min` : "");
const isDesktop = () => matchMedia("(min-width: 900px)").matches;
const canHover = () => matchMedia("(hover: hover)").matches;

let toastTimer = null;
function toast(message, action = null, ms = 4000) {
  const el = document.getElementById("toast");
  fill(el, h("span", {}, message), action ? h("button", { class: "toast-action", onclick: () => { el.hidden = true; action.run(); } }, action.label) : null);
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, ms);
}

class SignedOut extends Error {}

async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401 && path !== "/login") {
    location.hash = "#/login";
    throw new SignedOut();
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `${response.status} ${response.statusText}`);
  return data;
}

function report(error) {
  if (error instanceof SignedOut) return;
  console.error(error);
  toast(error.message || String(error));
}

function beacon(path, body) {
  const blob = new Blob([JSON.stringify(body)], { type: "application/json" });
  if (!navigator.sendBeacon(path, blob)) fetch(path, { method: "POST", body: blob, keepalive: true, credentials: "same-origin" });
}

// ---------------------------------------------------------------- events (decision 010)

function track(kind, post, value = null) {
  state.events.push({ kind, entry_id: post.id, feed_id: post.feed_id, source: state.view?.source || null, value });
  if (state.events.length >= 20) flushEvents();
}

function flushEvents(useBeacon = false) {
  if (!state.events.length) return;
  const events = state.events.splice(0);
  if (useBeacon) beacon("/api/events", { events });
  else api("/api/events", { method: "POST", body: { events } }).catch(() => {});
}

setInterval(() => flushEvents(), 15_000);
addEventListener("pagehide", () => {
  stopReadTimer(true);
  flushEvents(true);
  for (const [key, item] of state.pending) {  // send dismisses still waiting for Undo
    clearTimeout(item.timer);
    beacon("/api/dismiss", { posts: item.posts.map(({ id, feed_id }) => ({ id, feed_id })), source: item.source });
    state.pending.delete(key);
  }
});

// ---------------------------------------------------------------- routing

function parseHash() {
  const raw = (location.hash || "#/").slice(1);
  const [path, query = ""] = raw.split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(query);
  return { name: parts[0] || "home", args: parts.slice(1), post: Number(params.get("post")) || null };
}

function listHash(name, args) {
  return "#/" + (name === "home" ? "" : [name, ...args].join("/"));
}

function postHash(postId) {
  const v = state.view || { name: "home", args: [] };
  return `${listHash(v.name, v.args)}?post=${postId}`;
}

async function route() {
  const { name, args, post } = parseHash();
  document.body.classList.remove("page", "reading");
  closeMenu();
  if (name === "login") return showLogin();
  if (name === "setup") return showSetup();
  if (name === "curate") return showCurate();
  if (name === "talking") return showTalking();
  if (!["home", "stream", "digests", "digest", "blog"].includes(name)) { location.hash = "#/"; return; }

  const same = state.view && state.view.name === name && state.view.args.join("/") === args.join("/");
  if (!same) await showList(name, args);
  if (post) {
    document.body.classList.add("reading");
    if (post !== state.postId) await openPost(post);
  } else {
    leavePost();
    renderReaderEmpty();
  }
}

window.addEventListener("hashchange", () => route().catch(report));

// ---------------------------------------------------------------- sign-in

function showLogin() {
  state.view = null;
  document.body.classList.add("page");
  const error = h("div", { class: "error", role: "alert" });
  const form = h("form", { class: "login" },
    h("h1", {}, "niceflux"),
    h("p", { class: "lead", style: "padding:0" }, "Sign in with your Miniflux username and password."),
    h("label", { for: "username" }, "Username"),
    h("input", { id: "username", name: "username", autocomplete: "username", required: true, autocapitalize: "off" }),
    h("label", { for: "password" }, "Password"),
    h("input", { id: "password", name: "password", type: "password", autocomplete: "current-password", required: true }),
    h("button", { class: "btn primary", type: "submit" }, "Sign in"),
    error,
  );
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.textContent = "";
    try {
      await api("/login", { method: "POST", body: { username: form.username.value, password: form.password.value } });
      state.config = await api("/api/session");
      state.home = null;
      location.hash = "#/";
    } catch (e) {
      error.textContent = e.message;
    }
  });
  document.getElementById("page").replaceChildren(form);
  form.username.focus();
}

// ---------------------------------------------------------------- list views

async function showList(name, args) {
  const list = document.getElementById("list");
  const source = { home: "home", stream: "stream", digest: "digest", digests: "digest", blog: "blog" }[name];
  let data;
  if (name === "home") {
    if (!state.home) state.home = await api("/api/home");
    if (state.home.needs_setup) { location.hash = "#/setup"; return; }
    data = state.home;
  } else if (name === "stream") data = await api("/api/stream");
  else if (name === "digests") data = await api("/api/digests");
  else if (name === "digest") data = await api(`/api/digests/${args[0]}${args[1] ? `?week=${args[1]}` : ""}`);
  else if (name === "blog") data = await api(`/api/blogs/${args[0]}`);
  state.view = { name, args, data, source };
  const render = { home: renderHome, stream: renderStream, digests: renderDigests, digest: renderDigest, blog: renderBlog }[name];
  fill(list, render(data));
  if (name !== "home") list.scrollTop = 0;
  markSelected();
}

function rerenderList() {
  const list = document.getElementById("list");
  const keep = list.scrollTop;
  const v = state.view;
  const render = { home: renderHome, stream: renderStream, digests: renderDigests, digest: renderDigest, blog: renderBlog }[v.name];
  fill(list, render(v.data));
  list.scrollTop = keep;
  markSelected();
}

function backBar(title, subtitle = null) {
  return h("div", { class: "bar" },
    h("a", { class: "btn", href: "#/" }, "‹ Home"),
    h("h1", {}, title, subtitle ? h("small", {}, subtitle) : null));
}

function blogLink(feedId, title) {
  return h("a", { class: "blog-link", href: `#/blog/${feedId}`, onclick: (e) => e.stopPropagation() }, title);
}

// A post row with dismiss controls: ✕ and ⋯ on hover (desktop), swipe and long-press (touch) (011).
function postRow(post, { showFeed = false, how = null } = {}) {
  const meta = [showFeed ? post.feed_title : null, minutes(post.reading_time), showFeed ? ago(post.published_at) : null].filter(Boolean).join(" · ");
  const row = h("div", {
    class: `post${post.read ? " read" : ""}`, "data-post": post.id, role: "link", tabindex: 0,
    onclick: () => go(post.id),
    onkeydown: (e) => { if (e.key === "Enter") go(post.id); },
  },
    h("span", { class: "post-title" }, post.title || "(untitled)", how ? h("small", { class: `how how-${how}` }, howLabel(how)) : null),
    h("span", { class: "meta" }, meta),
    post.read ? null : h("span", { class: "row-actions" },
      h("button", { class: "row-btn", title: "Dismiss", "aria-label": "Dismiss", onclick: (e) => { e.stopPropagation(); dismiss([post]); } }, "✕"),
      h("button", { class: "row-btn", title: "More", "aria-label": "More", onclick: (e) => { e.stopPropagation(); openMenu(post, e.currentTarget); } }, "⋯")),
  );
  if (!post.read) addSwipe(row, () => dismiss([post]), () => openMenu(post, null));
  else addSwipe(row, null, () => openMenu(post, null));
  return row;
}

function howLabel(how) {
  return { read: "read", bulk: "cleared in bulk", dismissed: "dismissed" }[how] || "";
}

function go(postId) {
  location.hash = postHash(postId);
}

// ---- Home

function renderHome(home) {
  const header = h("div", { class: "bar" },
    h("h1", {}, "niceflux"),
    h("span", { class: "synced", id: "synced" }, home.synced_at ? `synced ${since(home.synced_at)}` : ""),
    h("button", { class: "icon-btn", title: "Fetch new posts", "aria-label": "Sync", onclick: manualSync }, "↻"),
    state.config.linkflux ? h("a", { class: "btn", href: "#/talking" }, "Talking") : null,
    h("a", { class: "btn", href: "#/curate" }, "Curate"),
  );
  const search = h("input", {
    class: "search", type: "search", placeholder: "Search blogs…", value: state.query, "aria-label": "Search blogs",
    oninput: (e) => { state.query = e.target.value; fill(document.getElementById("blogs"), homeBlogs(home)); },
  });
  return [header, search, h("div", { id: "blogs" }, homeBlogs(home))];
}

function matches(title) {
  const q = state.query.trim().toLowerCase();
  if (!q) return true;
  const t = title.toLowerCase();
  return t.startsWith(q) || t.split(/\s+/).some((word) => word.startsWith(q));
}

function homeBlogs(home) {
  const parts = [];
  const faves = home.faves.filter((b) => matches(b.title) && b.posts.some((p) => !isPending(p.id)));
  if (faves.length) {
    parts.push(h("div", { class: "faves" }, h("div", { class: "sec" }, "Faves"), faves.map(faveBlock)));
  }

  const following = home.following.filter((b) => matches(b.title));
  if (following.length) {
    parts.push(h("div", { class: "sec" }, "Following"));
    for (const blog of following.slice(0, state.shown)) parts.push(followingLine(blog));
    if (following.length > state.shown) {
      parts.push(h("button", { class: "more", onclick: () => { state.shown += FOLLOWING_PAGE; rerenderList(); } },
        `Show more (${following.length - state.shown})`));
    }
  }

  if (!state.query) {
    if (home.stream) {
      parts.push(h("a", { class: "quiet-line", href: "#/stream" },
        h("span", {}, home.stream.latest_at ? `Stream · updated ${since(home.stream.latest_at)}` : "Stream"), h("span", {}, "→")));
    }
    parts.push(digestCard(home.digests));
  }

  if (!home.faves.length && !home.following.length && !state.query) {
    parts.unshift(h("div", { class: "empty-state" }, "Nothing on Home. Move some feeds to Faves or Following on Curate."));
  } else if (!faves.length && !following.length && state.query) {
    parts.unshift(h("div", { class: "empty-state" }, "No blogs match."));
  }
  return parts;
}

function faveBlock(blog) {
  const visible = blog.posts.filter((p) => !isPending(p.id));
  const unread = visible.filter((p) => !p.read);
  const heading = h("div", { class: "blog-name" },
    blogLink(blog.feed_id, blog.title),
    h("span", { class: "age" }, since(blog.latest_at)),
    unread.length ? h("button", { class: "row-btn wide", onclick: (e) => { e.stopPropagation(); dismiss(unread, `${blog.title}: ${unread.length} posts`); } },
      `Dismiss ${unread.length}`) : null,
  );
  if (unread.length) addSwipe(heading, () => dismiss(unread, `${blog.title}: ${unread.length} posts`), null);
  return h("div", { class: "blog", "data-feed": blog.feed_id }, heading, visible.map((p) => postRow(p)));
}

function followingLine(blog) {
  const latest = blog.latest;
  const name = h("span", { class: "name" }, blogLink(blog.feed_id, blog.title),
    blog.fave ? h("span", { class: "star", title: "Fave" }, "★") : null);
  if (!latest) {
    return h("div", { class: "line faded empty" }, name, h("span", { class: "title" }, "nothing in 6 months"));
  }
  return h("div", {
    class: `line${blog.unread ? "" : " faded"}`, "data-post": latest.id, role: "link", tabindex: 0,
    onclick: () => go(latest.id), onkeydown: (e) => { if (e.key === "Enter") go(latest.id); },
  }, name, h("span", { class: "title" }, latest.title), h("span", { class: "age" }, ago(latest.published_at)));
}

function digestCard(weeks) {
  const card = h("div", { class: "digests" }, h("b", {}, "Digests"));
  if (!weeks || !weeks.length) {
    card.append(h("div", { class: "d muted" }, "No posts from Faves, Following or Background feeds in the last two weeks."));
  }
  for (const week of weeks || []) {
    card.append(h("div", { class: "d-week" }, week.label));
    for (const c of week.categories) {
      card.append(h("a", { class: "d", href: `#/digest/${c.category_id}/${week.week}` },
        h("span", {}, c.title), h("span", { class: "muted" }, `${c.posts} →`)));
    }
  }
  card.append(h("a", { class: "d older", href: "#/digests" }, "Older weeks →"));
  return card;
}

async function manualSync(event) {
  const button = event.currentTarget;
  const label = document.getElementById("synced");
  button.disabled = true;
  label.textContent = "Syncing…";
  try {
    const result = await api("/api/sync", { method: "POST" });
    if (result.refreshed) await new Promise((resolve) => setTimeout(resolve, SYNC_WAIT_MS));
    state.home = await api("/api/home");
    if (state.view?.name === "home") { state.view.data = state.home; rerenderList(); }
  } catch (e) {
    report(e);
    label.textContent = "";
  } finally {
    button.disabled = false;
  }
}

// ---- Stream

function renderStream(data) {
  const posts = data.posts.filter((p) => !isPending(p.id));
  return [
    backBar("Stream", `last ${data.days} days, newest first`),
    posts.length ? h("div", { class: "plain-list" }, posts.map((p) => postRow(p, { showFeed: true })))
      : h("div", { class: "empty-state" }, data.feeds ? "Nothing in the Stream right now." : "No feeds are in the Stream. Move busy feeds there on Curate."),
  ];
}

// ---- Digests

function renderDigests(data) {
  return [
    backBar("Digests", "one per category, Sunday to Saturday"),
    data.weeks.length ? data.weeks.map((week) => [
      h("div", { class: "sec" }, week.label),
      week.categories.map((c) => h("a", { class: "line", href: `#/digest/${c.category_id}/${week.week}` },
        h("span", { class: "name" }, c.title), h("span", { class: "title" }), h("span", { class: "age" }, `${c.posts} posts`))),
    ]) : h("div", { class: "empty-state" }, "No digests yet."),
  ];
}

function renderDigest(data) {
  const blogs = data.blogs.map((b) => ({ ...b, posts: b.posts.filter((p) => !isPending(p.id)) })).filter((b) => b.posts.length);
  return [
    backBar(`${data.category}`, `${data.label} · ${data.range}${data.partial ? " · still filling up" : ""}`),
    blogs.length ? blogs.map((b) => h("div", { class: "blog" },
      h("div", { class: "blog-name" }, blogLink(b.feed_id, b.title), h("span", { class: "age" }, `${b.posts.length} post${b.posts.length === 1 ? "" : "s"}`)),
      b.posts.map((p) => postRow(p)),
    )) : h("div", { class: "empty-state" }, "Nothing in this digest."),
    h("a", { class: "quiet-line", href: "#/digests" }, h("span", {}, "All digests"), h("span", {}, "→")),
  ];
}

// ---- Blog page

function renderBlog(data) {
  const s = data.stats;
  const select = h("select", { "aria-label": `Layer for ${data.title}` },
    LAYER_ORDER.map((l) => h("option", { value: l, selected: l === data.layer }, LAYER_NAMES[l])));
  select.addEventListener("change", () => changeLayer({ feed_id: data.feed_id, title: data.title, layer: data.layer }, select, (layer) => { data.layer = layer; }));
  const posts = data.posts.filter((p) => !isPending(p.id));
  return [
    backBar(data.title, data.category),
    h("div", { class: "blog-info" },
      h("div", { class: "row-plain" }, h("span", {}, "Layer"), data.hidden ? h("span", { class: "muted" }, "hidden in Miniflux") : select),
      h("p", { class: "muted" },
        s.recent ? `You read ${s.recent_read} of its last ${s.recent} posts one at a time. ` : "",
        `Miniflux has ${s.posts} post${s.posts === 1 ? "" : "s"} from it: ${s.read} read, ${s.bulk} cleared in bulk, ${s.dismissed} dismissed.`),
      data.site_url ? h("a", { class: "btn", href: data.site_url, target: "_blank", rel: "noopener" }, "Open site ↗") : null,
    ),
    h("div", { class: "sec" }, "Posts"),
    posts.length ? h("div", { class: "plain-list" }, posts.map((p) => postRow(p, { how: p.read ? p.how : null })))
      : h("div", { class: "empty-state" }, "No posts in the last 6 months."),
  ];
}

// ---------------------------------------------------------------- gestures and the row menu (011)

function addSwipe(el, onDismiss, onLongPress) {
  let start = null, dx = 0, swiping = false, pressTimer = null, suppressClick = false;
  el.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch") return;
    start = { x: e.clientX, y: e.clientY }; dx = 0; swiping = false;
    if (onLongPress) pressTimer = setTimeout(() => { pressTimer = null; start = null; suppressClick = true; onLongPress(); }, LONG_PRESS_MS);
  });
  el.addEventListener("pointermove", (e) => {
    if (!start) return;
    const mx = e.clientX - start.x, my = e.clientY - start.y;
    if (Math.abs(mx) > 8 || Math.abs(my) > 8) { clearTimeout(pressTimer); pressTimer = null; }
    if (!swiping && onDismiss && mx < -12 && Math.abs(mx) > Math.abs(my) * 1.5) {
      swiping = true;
      el.classList.add("swiping");
      el.setPointerCapture(e.pointerId);
    }
    if (swiping) { dx = Math.min(0, mx); el.style.transform = `translateX(${dx}px)`; }
  });
  const end = () => {
    clearTimeout(pressTimer); pressTimer = null;
    if (swiping) {
      suppressClick = true;
      el.classList.remove("swiping");
      if (dx < -SWIPE_DISMISS_PX) { el.style.transform = "translateX(-110%)"; setTimeout(onDismiss, 120); }
      else el.style.transform = "";
    }
    start = null; swiping = false;
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  el.addEventListener("click", (e) => { if (suppressClick) { e.stopImmediatePropagation(); e.preventDefault(); suppressClick = false; } }, true);
  el.addEventListener("contextmenu", (e) => { if (onLongPress && !canHover()) e.preventDefault(); });
}

function openMenu(post, anchor) {
  closeMenu();
  const nextflux = state.config.nextflux_url;
  const items = [
    post.read ? null : h("button", { onclick: () => { closeMenu(); dismiss([post]); } }, "Dismiss"),
    h("a", { href: post.url, target: "_blank", rel: "noopener", onclick: () => { track("open_original", post); markRead(post); closeMenu(); } }, "Open original ↗"),
    nextflux ? h("a", { href: `${nextflux}/feed/${post.feed_id}/article/${post.id}`, target: "_blank", rel: "noopener", onclick: closeMenu }, "Open in Nextflux ↗") : null,
  ];
  let menu;
  if (anchor) {
    const rect = anchor.getBoundingClientRect();
    menu = h("div", { class: "menu", id: "menu", style: `top:${rect.bottom + 4}px; left:${Math.max(8, rect.right - 220)}px` }, items);
  } else {
    // Lifting the finger after a long press fires a click on whatever is now under it: the
    // backdrop. Ignore backdrop taps for a moment so the sheet doesn't close as it opens.
    const openedAt = Date.now();
    menu = h("div", { id: "menu", class: "sheet-wrap", onclick: (e) => { if (e.target.id === "menu" && Date.now() - openedAt > 600) closeMenu(); } },
      h("div", { class: "sheet" }, h("div", { class: "sheet-title" }, post.title, h("small", {}, post.feed_title || "")), items));
  }
  document.body.append(menu);
}

// A click outside the menu closes it. The sheet's backdrop is part of #menu, so it closes itself.
document.addEventListener("click", (e) => {
  const menu = document.getElementById("menu");
  if (menu && menu.classList.contains("menu") && !menu.contains(e.target) && !e.target.closest(".row-btn")) closeMenu();
});
addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });

function closeMenu() {
  document.getElementById("menu")?.remove();
}

// ---------------------------------------------------------------- dismiss with Undo (002, 011)

const isPending = (postId) => [...state.pending.values()].some((item) => item.posts.some((p) => p.id === postId));

function dismiss(posts, label = null) {
  posts = posts.filter((p) => !p.read && !isPending(p.id));
  if (!posts.length) return;
  const key = `${Date.now()}-${Math.random()}`;
  const source = state.view?.source || null;
  const item = { posts, source, timer: setTimeout(() => commitDismiss(key), UNDO_MS) };
  state.pending.set(key, item);
  const openOne = posts.find((p) => p.id === state.postId);
  if (openOne) nextOrBack(posts.map((p) => p.id));
  rerenderList();
  toast(label ? `Dismissed ${label}` : `Dismissed “${truncate(posts[0].title, 40)}”`, {
    label: "Undo",
    run: () => { clearTimeout(item.timer); state.pending.delete(key); rerenderList(); },
  }, UNDO_MS);
}

async function commitDismiss(key) {
  const item = state.pending.get(key);
  if (!item) return;
  try {
    await api("/api/dismiss", { method: "POST", body: { posts: item.posts.map(({ id, feed_id }) => ({ id, feed_id })), source: item.source } });
    for (const p of item.posts) p.read = true;
    state.home = state.view?.name === "home" ? state.home : null;
  } catch (e) {
    report(e);
  } finally {
    state.pending.delete(key);
    if (state.view) rerenderList();
  }
}

function truncate(text, n) {
  return text && text.length > n ? `${text.slice(0, n - 1)}…` : text || "";
}

// ---------------------------------------------------------------- reader

function renderReaderEmpty() {
  document.getElementById("reader").replaceChildren(h("div", { class: "reader-empty" }, "Pick a post to read it here."));
}

function markSelected() {
  document.querySelectorAll(".selected").forEach((el) => el.classList.remove("selected"));
  if (state.postId) document.querySelectorAll(`[data-post="${state.postId}"]`).forEach((el) => el.classList.add("selected"));
}

function listPosts() {
  // The posts in the list pane, in order, for "Next". Every row with a post id counts.
  return [...document.querySelectorAll("#list [data-post]")].map((el) => Number(el.dataset.post));
}

function nextOrBack(skip = []) {
  const order = listPosts().filter((id) => !skip.includes(id) || id === state.postId);
  const i = order.indexOf(state.postId);
  const next = order.slice(i + 1).find((id) => !skip.includes(id));
  if (next) go(next);
  else location.hash = listHash(state.view?.name || "home", state.view?.args || []);
}

function markReadLocally(postId) {
  const touch = (p) => { if (p && p.id === postId) p.read = true; };
  const v = state.view?.data;
  for (const blog of state.home?.faves || []) blog.posts.forEach(touch);
  for (const blog of state.home?.following || []) if (blog.latest?.id === postId) { blog.latest.read = true; blog.unread = false; }
  (v?.posts || []).forEach(touch);
  for (const blog of v?.blogs || []) blog.posts.forEach(touch);
  document.querySelectorAll(`#list [data-post="${postId}"]`).forEach((el) => {
    el.classList.add(el.classList.contains("post") ? "read" : "faded");
    el.querySelector(".row-actions")?.remove();
  });
}

async function markRead(post) {
  if (post.read) return;
  post.read = true;
  try {
    await api("/api/posts/read", { method: "POST", body: { entry_ids: [post.id] } });
    markReadLocally(post.id);
  } catch (e) {
    post.read = false;
    report(e);
  }
}

// Bounce guard (006): the post counts as read after BOUNCE_MS visible in the reader.
function startReadTimer(post) {
  stopReadTimer(false);
  state.visibleMs = 0;
  state.readTimer = setInterval(() => {
    if (document.visibilityState !== "visible") return;
    state.visibleMs += 1000;
    if (state.visibleMs >= BOUNCE_MS && !post.read) markRead(post);
  }, 1000);
}

function stopReadTimer(sendTime) {
  clearInterval(state.readTimer);
  state.readTimer = null;
  if (sendTime && state.post && state.visibleMs > 0) track("read_time", state.post, state.visibleMs);
  state.visibleMs = 0;
}

function leavePost() {
  if (state.postId) stopReadTimer(true);
  state.postId = null;
  state.post = null;
  markSelected();
}

function readerDocument(post) {
  const meta = [post.feed_title, post.published_at ? new Date(post.published_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "", minutes(post.reading_time)]
    .filter(Boolean).map(escapeHtml).join(" · ");
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https: http: data:; media-src https: http:; style-src 'unsafe-inline'">
<base target="_blank">
<style>
  :root { color-scheme: light dark; --fg:#222; --fg2:#777; --line:#e4e4e4; --code:#f4f4f4; }
  @media (prefers-color-scheme: dark) { :root { --fg:#e2e2e2; --fg2:#999; --line:#333; --code:#222; } }
  body { margin:0; padding:24px 20px 64px; color:var(--fg); font:17px/1.65 Georgia, "Iowan Old Style", serif; }
  article { max-width:680px; margin:0 auto; overflow-wrap:break-word; }
  .meta { font:13px -apple-system, BlinkMacSystemFont, sans-serif; color:var(--fg2); margin-bottom:6px; }
  h1.title { font:700 27px/1.2 -apple-system, BlinkMacSystemFont, sans-serif; margin:0 0 20px; }
  h1.title a { color:inherit; text-decoration:none; }
  img, video { max-width:100%; height:auto; border-radius:4px; }
  figure { margin:20px 0; } figcaption { font-size:14px; color:var(--fg2); }
  pre { background:var(--code); padding:12px; overflow-x:auto; border-radius:6px; font-size:14px; line-height:1.45; }
  code { font-family: ui-monospace, Menlo, monospace; font-size:.9em; }
  blockquote { margin:16px 0; padding-left:16px; border-left:3px solid var(--line); color:var(--fg2); }
  table { border-collapse:collapse; display:block; overflow-x:auto; font-size:15px; }
  td, th { border:1px solid var(--line); padding:4px 8px; }
  a { color:inherit; }
  hr { border:0; border-top:1px solid var(--line); }
</style></head><body><article>
<div class="meta">${meta}</div>
<h1 class="title"><a href="${escapeHtml(post.url)}">${escapeHtml(post.title || "(untitled)")}</a></h1>
${post.content}
</article></body></html>`;
}

async function openPost(postId) {
  leavePost();
  state.postId = postId;
  markSelected();
  const reader = document.getElementById("reader");
  reader.replaceChildren(h("div", { class: "reader-empty" }, "Loading…"));

  let post;
  try {
    post = await api(`/api/posts/${postId}/content`);
  } catch (e) {
    if (state.postId !== postId) return;
    reader.replaceChildren(
      h("div", { class: "reader-top" }, h("button", { class: "back", onclick: back }, "‹ Back")),
      h("div", { class: "reader-empty" }, e.message));
    return;
  }
  if (state.postId !== postId) return;  // another post was opened meanwhile
  state.post = post;
  track("open", post);
  renderReader(post);
  if (post.read) markReadLocally(postId);
  else startReadTimer(post);
}

function renderReader(post) {
  const reader = document.getElementById("reader");
  const openOriginal = () => { track("open_original", post); markRead(post); };  // leaving to read it counts (006)
  const original = (label) => h("a", { class: "btn", href: post.url, target: "_blank", rel: "noopener", onclick: openOriginal }, label);
  const nextflux = () => post.nextflux_url ? h("a", { class: "btn", href: post.nextflux_url, target: "_blank", rel: "noopener" }, "Nextflux ↗") : null;
  const rateButton = (value, label, name) => h("button", {
    class: `btn rate${post.rating === value ? " on" : ""}`, title: name, "aria-label": name, "aria-pressed": post.rating === value ? "true" : "false",
    onclick: () => rate(post, post.rating === value ? 0 : value),
  }, label);
  const dismissButton = () => post.read ? null : h("button", { class: "btn", onclick: () => dismiss([post]) }, "Dismiss");
  const next = () => h("button", { class: "btn", onclick: () => nextOrBack() }, "Next →");

  const frame = h("iframe", {
    class: "reader-frame", title: post.title,
    sandbox: "allow-popups allow-popups-to-escape-sandbox",
    referrerpolicy: "no-referrer",
  });
  frame.srcdoc = readerDocument(post);

  fill(reader, [
    h("div", { class: "reader-top" },
      h("button", { class: "back", onclick: back }, "‹ Back"),
      h("span", { class: "spacer" }),
      h("span", { class: "desktop-only tools" }, dismissButton(), rateButton(1, "👍", "Liked it"), rateButton(-1, "☹", "Not for me"), original("Open original ↗"), nextflux()),
      h("span", { class: "mobile-only" }, original("Original ↗")),
    ),
    post.summary_only
      ? h("div", { class: "summary-note" }, "This feed only sends a summary. ", h("a", { href: post.url, target: "_blank", rel: "noopener", onclick: openOriginal }, "Read the whole post ↗"))
      : null,
    frame,
    h("div", { class: "reader-tools" }, dismissButton(), rateButton(1, "👍", "Liked it"), rateButton(-1, "☹", "Not for me"), h("span", { class: "spacer" }), next()),
  ]);
}

async function rate(post, rating) {
  const before = post.rating;
  post.rating = rating || null;
  renderReader(post);
  try {
    await api(`/api/posts/${post.id}/rating`, { method: "PUT", body: { rating, feed_id: post.feed_id } });
  } catch (e) {
    post.rating = before;
    renderReader(post);
    report(e);
  }
}

function back() {
  location.hash = listHash(state.view?.name || "home", state.view?.args || []);
}

// ---------------------------------------------------------------- full-width pages

function showPage(...children) {
  leavePost();
  state.view = null;
  document.body.classList.add("page");
  document.getElementById("page").replaceChildren(h("div", { class: "page-inner" }, children));
}

// ---- first-run setup (020)

async function showSetup() {
  showPage(h("div", { class: "bar" }, h("h1", {}, "Set up niceflux")), h("p", { class: "lead" }, "Looking at your history in Miniflux…"));
  const data = await api("/api/setup");
  const firstRun = !state.home || state.home.needs_setup;
  const choices = new Map(data.feeds.map((f) => [f.feed_id, f.proposed]));

  const groups = LAYER_ORDER.map((layer) => {
    const feeds = data.feeds.filter((f) => f.proposed === layer);
    if (!feeds.length) return null;
    return [
      h("div", { class: "sec" }, `${LAYER_NAMES[layer]} · ${feeds.length}`),
      feeds.map((f) => h("div", { class: "row" },
        h("div", { class: "what" }, h("b", {}, f.title), h("small", {}, f.reason)),
        h("select", { "aria-label": `Layer for ${f.title}`, onchange: (e) => choices.set(f.feed_id, e.target.value) },
          LAYER_ORDER.map((l) => h("option", { value: l, selected: l === f.proposed }, LAYER_NAMES[l]))),
      )),
    ];
  });

  const buttons = [];
  const apply = async (assignments) => {
    buttons.forEach((b) => { b.disabled = true; });
    try {
      await api("/api/setup", { method: "POST", body: { feeds: assignments } });
      state.home = null;
      location.hash = "#/";
    } catch (e) {
      report(e);
      buttons.forEach((b) => { b.disabled = false; });
    }
  };
  buttons.push(
    h("button", {
      class: "btn",
      // Skip the proposals, but leave feeds paused in Miniflux paused.
      onclick: () => apply(data.feeds.map((f) => ({ feed_id: f.feed_id, layer: f.current === "paused" ? "paused" : "following" }))),
    }, "All in Following"),
    h("button", { class: "btn primary", onclick: () => apply([...choices].map(([feed_id, layer]) => ({ feed_id, layer }))) }, "Use these"),
  );

  showPage(
    h("div", { class: "bar" }, h("h1", {}, firstRun ? "Set up niceflux" : "Propose layers again"), h("span", { class: "synced" }, `${data.feeds.length} feeds`)),
    h("p", { class: "lead" },
      "Based on what Miniflux still has (up to 180 days). Change any of them now, or later on Curate. Nothing moves until you choose below.",
      data.hidden ? ` ${data.hidden} feed${data.hidden === 1 ? " is" : "s are"} hidden in Miniflux and left out.` : ""),
    data.feeds.length ? groups : h("div", { class: "empty-state" }, "No feeds in Miniflux yet."),
    h("div", { class: "sticky-foot" }, firstRun ? null : h("a", { class: "btn", href: "#/curate" }, "Cancel"), buttons),
  );
}

// ---- Curate

async function changeLayer(feed, select, done = () => {}) {
  select.disabled = true;
  try {
    await api(`/api/feeds/${feed.feed_id}/layer`, { method: "PUT", body: { layer: select.value } });
    feed.layer = select.value;
    done(select.value);
    state.home = null;  // Home changes; reload it next time
    toast(`${feed.title} → ${LAYER_NAMES[select.value]}`);
  } catch (e) {
    select.value = feed.layer;
    report(e);
  } finally {
    select.disabled = false;
  }
}

async function showCurate() {
  showPage(backBar("Curate"), h("p", { class: "lead" }, "Loading…"));
  const data = await api("/api/curate");
  const feeds = [...data.feeds].sort((a, b) =>
    (a.hidden - b.hidden) || LAYER_ORDER.indexOf(a.layer) - LAYER_ORDER.indexOf(b.layer) || a.title.localeCompare(b.title));

  const unsubscribe = async (feed) => {
    if (!confirm(`Unsubscribe from ${feed.title}? Miniflux deletes its posts too. This can't be undone.`)) return;
    try {
      await api(`/api/feeds/${feed.feed_id}`, { method: "DELETE" });
      state.home = null;
      toast(`Unsubscribed from ${feed.title}`);
      showCurate();
    } catch (e) {
      report(e);
    }
  };

  const signOut = async (everywhere) => {
    if (everywhere && !confirm("Sign out on every device?")) return;
    await api(everywhere ? "/api/sessions/revoke" : "/logout", { method: "POST" }).catch(report);
    state.home = null;
    location.hash = "#/login";
  };

  showPage(
    backBar("Curate"),
    h("div", { class: "sec" }, `Feeds · ${feeds.length}`),
    feeds.map((feed) => {
      const facts = [
        feed.category,
        feed.last_post_at ? `last posted ${since(feed.last_post_at)}` : "no posts in 6 months",
        `${feed.posts_30d} in 30 days`,
        feed.recent ? `read ${feed.recent_read} of last ${feed.recent}` : null,
      ].filter(Boolean).join(" · ");
      const row = h("div", { class: `row${feed.hidden ? " hidden-feed" : ""}` },
        h("div", { class: "what" }, h("a", { class: "blog-link", href: `#/blog/${feed.feed_id}` }, h("b", {}, feed.title)), h("small", {}, facts)));
      if (feed.hidden) {
        row.append(h("small", { class: "synced" }, "hidden in Miniflux"));
      } else {
        const select = h("select", { "aria-label": `Layer for ${feed.title}` },
          LAYER_ORDER.map((l) => h("option", { value: l, selected: l === feed.layer }, LAYER_NAMES[l])));
        select.addEventListener("change", () => changeLayer(feed, select));
        row.append(select);
      }
      row.append(h("button", { class: "icon-btn", title: `Unsubscribe from ${feed.title}`, "aria-label": `Unsubscribe from ${feed.title}`, onclick: () => unsubscribe(feed) }, "🗑"));
      return row;
    }),
    h("div", { class: "sec" }, "Setup"),
    h("div", { class: "actions" }, h("a", { class: "btn", href: "#/setup" }, "Propose layers again")),
    h("div", { class: "sec" }, "Account"),
    h("div", { class: "actions" },
      h("button", { class: "btn", onclick: () => signOut(false) }, "Sign out"),
      h("button", { class: "btn", onclick: () => signOut(true) }, "Sign out everywhere")),
  );
}

// ---- Talking about (linkflux)

async function showTalking() {
  showPage(backBar("Talking about"), h("p", { class: "lead" }, "Loading…"));
  let data;
  try {
    data = await api("/api/talking");
  } catch (e) {
    if (e instanceof SignedOut) return;
    showPage(backBar("Talking about"), h("p", { class: "lead" }, `linkflux isn't reachable right now (${e.message}).`));
    return;
  }
  showPage(
    backBar("Talking about", "links your feeds cited this week"),
    data.links.length ? data.links.map((link) => h("a", { class: "row link-row", href: link.url, target: "_blank", rel: "noopener" },
      h("div", { class: "what" }, h("b", {}, link.title), h("small", {}, `${link.domain} · ${link.feeds} feed${link.feeds === 1 ? "" : "s"}: ${link.feed_titles.slice(0, 3).join(", ")}`)),
      h("span", { class: "muted" }, "↗"))) : h("div", { class: "empty-state" }, "No links yet."),
  );
}

// ---------------------------------------------------------------- start

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
(async () => {
  try {
    state.config = await api("/api/session");
  } catch (e) {
    if (!(e instanceof SignedOut)) report(e);
  }
  await route();
})().catch(report);
