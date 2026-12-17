// niceflux prototype, milestone M1: sign-in, first-run setup, Home, the reader, Curate (layers only).
// Plain JavaScript, no build step (decision 014). Routes live in the URL hash (decision 012).
"use strict";

const BOUNCE_MS = 10_000;        // time in the reader before a post counts as read (decision 006)
const SYNC_WAIT_MS = 10_000;     // Miniflux fetches in the background; reload Home after this (019)
const FOLLOWING_PAGE = 30;       // Following lines shown at a time
const LAYER_NAMES = { faves: "Faves", following: "Following", stream: "Stream", background: "Background", paused: "Paused" };
const LAYER_ORDER = ["faves", "following", "stream", "background", "paused"];

const state = {
  home: null,           // last /api/home response
  query: "",            // the search box
  shown: FOLLOWING_PAGE,
  postId: null,         // the post open in the reader
  readTimer: null,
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

function minutes(n) {
  return n ? `${n} min` : "";
}

let toastTimer = null;
function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 4000);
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

const isDesktop = () => matchMedia("(min-width: 900px)").matches;

// ---------------------------------------------------------------- routing

async function route() {
  const hash = location.hash || "#/";
  const [, name, arg] = hash.match(/^#\/?([^/]*)\/?(.*)$/) || [];
  stopReadTimer();
  document.body.classList.remove("page", "reading");
  if (name === "login") return showLogin();
  if (name === "setup") return showSetup();
  if (name === "curate") return showCurate();
  if (name === "post" && arg) return showHome(Number(arg));
  return showHome(null);
}

window.addEventListener("hashchange", () => route().catch(report));

// ---------------------------------------------------------------- sign-in

function showLogin() {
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
      state.home = null;
      location.hash = "#/";
    } catch (e) {
      error.textContent = e.message;
    }
  });
  document.getElementById("page").replaceChildren(form);
  form.username.focus();
}

// ---------------------------------------------------------------- Home

async function loadHome() {
  state.home = await api("/api/home");
  return state.home;
}

async function showHome(postId) {
  if (!state.home) await loadHome();
  if (state.home.needs_setup) {
    location.hash = "#/setup";
    return;
  }
  renderList();
  if (postId) {
    document.body.classList.add("reading");
    await openPost(postId);
  } else {
    state.postId = null;
    renderReaderEmpty();
  }
}

function matches(title) {
  const q = state.query.trim().toLowerCase();
  if (!q) return true;
  return title.toLowerCase().split(/\s+/).some((word) => word.startsWith(q)) || title.toLowerCase().startsWith(q);
}

function renderList() {
  const list = document.getElementById("list");
  const keepScroll = list.scrollTop;
  const home = state.home;

  const syncButton = h("button", { class: "icon-btn", title: "Fetch new posts", "aria-label": "Sync", onclick: manualSync }, "↻");
  const header = h("div", { class: "bar" },
    h("h1", {}, "niceflux"),
    h("span", { class: "synced", id: "synced" }, home.synced_at ? `synced ${since(home.synced_at)}` : ""),
    syncButton,
    h("a", { class: "btn", href: "#/curate" }, "Curate"),
  );

  const search = h("input", {
    class: "search", type: "search", placeholder: "Search blogs…", value: state.query, "aria-label": "Search blogs",
    oninput: (e) => { state.query = e.target.value; renderBlogs(); },
  });

  const blogs = h("div", { id: "blogs" });
  list.replaceChildren(header, search, blogs);
  renderBlogs();
  list.scrollTop = keepScroll;
}

function renderBlogs() {
  const home = state.home;
  const container = document.getElementById("blogs");
  const parts = [];

  const faves = home.faves.filter((b) => matches(b.title));
  if (faves.length) {
    parts.push(h("div", { class: "faves" },
      h("div", { class: "sec" }, "Faves"),
      faves.map((blog) => h("div", { class: "blog" },
        h("div", { class: "blog-name" }, blog.title, h("span", { class: "age" }, since(blog.latest_at))),
        blog.posts.map((post) => h("div", {
          class: `post${post.read ? " read" : ""}${post.id === state.postId ? " selected" : ""}`,
          "data-post": post.id, role: "link", tabindex: 0,
          onclick: () => go(post.id), onkeydown: (e) => { if (e.key === "Enter") go(post.id); },
        }, h("span", {}, post.title || "(untitled)"), h("span", { class: "meta" }, minutes(post.reading_time)))),
      )),
    ));
  }

  const following = home.following.filter((b) => matches(b.title));
  if (following.length) {
    parts.push(h("div", { class: "sec" }, "Following"));
    for (const blog of following.slice(0, state.shown)) {
      const latest = blog.latest;
      if (!latest) {
        parts.push(h("div", { class: "line faded empty" },
          h("span", { class: "name" }, blog.title, blog.fave ? h("span", { class: "star", title: "Fave" }, "★") : null),
          h("span", { class: "title" }, "nothing in 6 months")));
        continue;
      }
      parts.push(h("div", {
        class: `line${blog.unread ? "" : " faded"}${latest.id === state.postId ? " selected" : ""}`,
        "data-post": latest.id, role: "link", tabindex: 0,
        onclick: () => go(latest.id), onkeydown: (e) => { if (e.key === "Enter") go(latest.id); },
      },
        h("span", { class: "name" }, blog.title, blog.fave ? h("span", { class: "star", title: "Fave" }, "★") : null),
        h("span", { class: "title" }, latest.title),
        h("span", { class: "age" }, ago(latest.published_at)),
      ));
    }
    if (following.length > state.shown) {
      parts.push(h("button", { class: "more", onclick: () => { state.shown += FOLLOWING_PAGE; renderBlogs(); } },
        `Show more (${following.length - state.shown})`));
    }
  }

  if (!parts.length) {
    parts.push(h("div", { class: "empty-state" },
      state.query ? "No blogs match." : "Nothing here yet. Add feeds in Miniflux or Nextflux, or move some to Faves and Following on Curate."));
  }
  container.replaceChildren(...parts);
}

function go(postId) {
  location.hash = `#/post/${postId}`;
}

async function manualSync(event) {
  const button = event.currentTarget;
  const label = document.getElementById("synced");
  button.disabled = true;
  label.textContent = "Syncing…";
  try {
    const result = await api("/api/sync", { method: "POST" });
    if (result.refreshed) await new Promise((resolve) => setTimeout(resolve, SYNC_WAIT_MS));
    await loadHome();
    renderList();
  } catch (e) {
    report(e);
    label.textContent = "";
  } finally {
    button.disabled = false;
  }
}

// ---------------------------------------------------------------- reader

function renderReaderEmpty() {
  document.getElementById("reader").replaceChildren(h("div", { class: "reader-empty" }, "Pick a post to read it here."));
}

function postInList(postId) {
  for (const blog of state.home?.faves || []) {
    const post = blog.posts.find((p) => p.id === postId);
    if (post) return post;
  }
  for (const blog of state.home?.following || []) {
    if (blog.latest?.id === postId) return blog.latest;
  }
  return null;
}

function markReadLocally(postId) {
  const post = postInList(postId);
  if (post) post.read = true;
  for (const blog of state.home?.following || []) {
    if (blog.latest?.id === postId) blog.unread = false;
  }
  document.querySelectorAll(`[data-post="${postId}"]`).forEach((el) => {
    el.classList.add(el.classList.contains("post") ? "read" : "faded");
  });
}

async function markRead(postId) {
  const post = postInList(postId);
  if (post?.read) return;
  try {
    await api("/api/posts/read", { method: "POST", body: { entry_ids: [postId] } });
    markReadLocally(postId);
  } catch (e) {
    report(e);
  }
}

// Bounce guard (decision 006): the post counts as read after BOUNCE_MS visible in the reader.
function startReadTimer(postId) {
  stopReadTimer();
  let visibleMs = 0;
  state.readTimer = setInterval(() => {
    if (document.visibilityState !== "visible") return;
    visibleMs += 1000;
    if (visibleMs >= BOUNCE_MS) {
      stopReadTimer();
      markRead(postId);
    }
  }, 1000);
}

function stopReadTimer() {
  clearInterval(state.readTimer);
  state.readTimer = null;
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
  state.postId = postId;
  document.querySelectorAll(".selected").forEach((el) => el.classList.remove("selected"));
  document.querySelectorAll(`[data-post="${postId}"]`).forEach((el) => el.classList.add("selected"));
  const reader = document.getElementById("reader");
  reader.replaceChildren(h("div", { class: "reader-empty" }, "Loading…"));

  let post;
  try {
    post = await api(`/api/posts/${postId}/content`);
  } catch (e) {
    if (state.postId !== postId) return;
    reader.replaceChildren(
      h("div", { class: "reader-top" }, h("button", { class: "back", onclick: back }, "‹ Home")),
      h("div", { class: "reader-empty" }, e.message));
    return;
  }
  if (state.postId !== postId) return;  // another post was opened meanwhile

  const openOriginal = () => markRead(postId);  // leaving to read it counts right away (006)
  const original = (label) => h("a", { class: "btn", href: post.url, target: "_blank", rel: "noopener", onclick: openOriginal }, label);
  const nextflux = post.nextflux_url
    ? h("a", { class: "btn", href: post.nextflux_url, target: "_blank", rel: "noopener" }, "Nextflux ↗")
    : null;

  const frame = h("iframe", {
    class: "reader-frame", title: post.title,
    sandbox: "allow-popups allow-popups-to-escape-sandbox",
    referrerpolicy: "no-referrer",
  });
  frame.srcdoc = readerDocument(post);

  reader.replaceChildren(...[
    h("div", { class: "reader-top" },
      h("button", { class: "back", onclick: back }, "‹ Home"),
      h("span", { class: "spacer" }),
      h("span", { class: "desktop-only" }, original("Open original ↗")),
      h("span", { class: "desktop-only" }, nextflux),
    ),
    post.summary_only
      ? h("div", { class: "summary-note" }, "This feed only sends a summary. ", h("a", { href: post.url, target: "_blank", rel: "noopener", onclick: openOriginal }, "Read the whole post ↗"))
      : null,
    frame,
    h("div", { class: "reader-tools" }, original("Open original ↗"), nextflux ? nextflux.cloneNode(true) : null),
  ].filter(Boolean));

  if (post.read) markReadLocally(postId);
  else startReadTimer(postId);
}

function back() {
  location.hash = "#/";
}

// ---------------------------------------------------------------- first-run setup (decision 020)

async function showSetup() {
  document.body.classList.add("page");
  const page = document.getElementById("page");
  page.replaceChildren(h("div", { class: "page-inner" }, h("div", { class: "bar" }, h("h1", {}, "Set up niceflux")), h("p", { class: "lead" }, "Looking at your history in Miniflux…")));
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
        h("select", {
          "aria-label": `Layer for ${f.title}`,
          onchange: (e) => choices.set(f.feed_id, e.target.value),
        }, LAYER_ORDER.map((l) => h("option", { value: l, selected: l === f.proposed }, LAYER_NAMES[l]))),
      )),
    ];
  });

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
  const useThese = h("button", { class: "btn primary", onclick: () => apply([...choices].map(([feed_id, layer]) => ({ feed_id, layer }))) }, "Use these");
  const allFollowing = h("button", {
    class: "btn",
    // Skip the proposals, but leave feeds paused in Miniflux paused.
    onclick: () => apply(data.feeds.map((f) => ({ feed_id: f.feed_id, layer: f.current === "paused" ? "paused" : "following" }))),
  }, "All in Following");
  const cancel = firstRun ? null : h("a", { class: "btn", href: "#/curate" }, "Cancel");
  const buttons = [useThese, allFollowing];

  page.replaceChildren(h("div", { class: "page-inner" },
    h("div", { class: "bar" }, h("h1", {}, firstRun ? "Set up niceflux" : "Propose layers again"), h("span", { class: "synced" }, `${data.feeds.length} feeds`)),
    h("p", { class: "lead" },
      "Based on what Miniflux still has (up to 180 days). Change any of them now, or later on Curate. Nothing moves until you choose below.",
      data.hidden ? ` ${data.hidden} feed${data.hidden === 1 ? " is" : "s are"} hidden in Miniflux and left out.` : ""),
    data.feeds.length ? groups : h("div", { class: "empty-state" }, "No feeds in Miniflux yet."),
    h("div", { class: "sticky-foot" }, cancel, allFollowing, useThese),
  ));
}

// ---------------------------------------------------------------- Curate (M1: layers and account only)

async function showCurate() {
  document.body.classList.add("page");
  const page = document.getElementById("page");
  const data = await api("/api/curate");
  const feeds = [...data.feeds].sort((a, b) =>
    (a.hidden - b.hidden) || LAYER_ORDER.indexOf(a.layer) - LAYER_ORDER.indexOf(b.layer) || a.title.localeCompare(b.title));

  const changeLayer = async (feed, select) => {
    select.disabled = true;
    try {
      await api(`/api/feeds/${feed.feed_id}/layer`, { method: "PUT", body: { layer: select.value } });
      feed.layer = select.value;
      state.home = null;  // Home changes; reload it next time
      toast(`${feed.title} → ${LAYER_NAMES[select.value]}`);
    } catch (e) {
      select.value = feed.layer;
      report(e);
    } finally {
      select.disabled = false;
    }
  };

  const signOut = async (everywhere) => {
    if (everywhere && !confirm("Sign out on every device?")) return;
    await api(everywhere ? "/api/sessions/revoke" : "/logout", { method: "POST" }).catch(report);
    state.home = null;
    location.hash = "#/login";
  };

  page.replaceChildren(h("div", { class: "page-inner" },
    h("div", { class: "bar" }, h("a", { class: "btn", href: "#/" }, "‹ Home"), h("h1", {}, "Curate")),
    h("div", { class: "sec" }, `Feeds · ${feeds.length}`),
    feeds.map((feed) => {
      const row = h("div", { class: `row${feed.hidden ? " hidden-feed" : ""}` },
        h("div", { class: "what" },
          h("b", {}, feed.title),
          h("small", {}, [feed.category, feed.last_post_at ? `last posted ${since(feed.last_post_at)}` : "no posts in 6 months"].join(" · "))),
      );
      if (feed.hidden) {
        row.append(h("small", { class: "synced" }, "hidden in Miniflux"));
      } else {
        const select = h("select", { "aria-label": `Layer for ${feed.title}` },
          LAYER_ORDER.map((l) => h("option", { value: l, selected: l === feed.layer }, LAYER_NAMES[l])));
        select.addEventListener("change", () => changeLayer(feed, select));
        row.append(select);
      }
      return row;
    }),
    h("div", { class: "sec" }, "Setup"),
    h("div", { class: "actions" }, h("a", { class: "btn", href: "#/setup" }, "Propose layers again")),
    h("div", { class: "sec" }, "Account"),
    h("div", { class: "actions" },
      h("button", { class: "btn", onclick: () => signOut(false) }, "Sign out"),
      h("button", { class: "btn", onclick: () => signOut(true) }, "Sign out everywhere")),
  ));
}

// ---------------------------------------------------------------- start

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
route().catch(report);
