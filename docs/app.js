/* AI News reader. Shows the JSON reports that the agent saves.
   All news text is untrusted: it is only ever set as plain text, never as HTML. */
"use strict";

const LABELS = {
  "CONFIRMED": ["Confirmed", "good", "At least 2 independent sources support the same claim, and one of them is a trusted publisher.", "✓"],
  "COMPANY CLAIM": ["Company claim", "warn", "Only the company itself says so, for example its own test results.", "“"],
  "RESEARCH CLAIM": ["Research claim", "warn", "Only the authors' own paper or code says so.", "“"],
  "NOT CONFIRMED YET": ["Not confirmed yet", "", "Only one source so far, or the sources found do not back the same claim. It may still be true.", "1"],
  "DISPUTED": ["Disputed", "bad", "Sources disagree. The story shows both versions.", "≠"],
  "UNCHECKED": ["Unchecked", "info", "The comparison with other sources could not run this time. Read it with care.", "?"],
};
const SLOT = { morning: "Morning", afternoon: "Afternoon", evening: "Evening" };
const LS = { cache: "news.cache", read: "news.read", saved: "news.saved" };

/* localStorage can throw (private mode): then the app still works, it just forgets. */
const store = {
  get(k, fallback) { try { return JSON.parse(localStorage.getItem(k)) ?? fallback; } catch { return fallback; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* not saved */ } },
};

const state = { tab: "latest", open: null, index: null, reports: {}, edition: "", filter: "", busy: false, error: "", install: null };
const read = new Set(store.get(LS.read, []));
let saved = store.get(LS.saved, []);

/* ---------- small helpers ---------- */
const $ = (id) => document.getElementById(id);
const flat = (...xs) => xs.flat(Infinity).filter((x) => x !== null && x !== undefined && x !== false && x !== "");
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of flat(kids)) el.append(kid instanceof Node ? kid : String(kid));
  return el;
}
const safeUrl = (u) => (typeof u === "string" && /^https?:\/\//i.test(u) ? u : null);
const link = (url, ...kids) => (safeUrl(url) ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, kids) : h("span", {}, kids));
const key = (reportId, story) => `${reportId}/${story.id}`;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => (t.hidden = true), 2800);
}
function slotName(slot) {
  const [name, test] = String(slot).split("-");
  return (SLOT[name] || name) + (test ? " (test run)" : "");
}
function dayName(date) {
  const d = new Date(`${date}T00:00:00`);
  if (Number.isNaN(d.getTime())) return date;
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - d) / 864e5);
  const text = d.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: days > 300 ? "numeric" : undefined });
  return days === 0 ? "Today" : days === 1 ? "Yesterday" : text;
}
const clock = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }); };

/* ---------- data: this computer (python -m news_agent app) or the public "data" branch ---------- */
const isLocal = ["localhost", "127.0.0.1"].includes(location.hostname);
function baseUrl() {
  if (isLocal) return "reports/";
  const owner = location.hostname.split(".")[0];
  const repo = location.pathname.split("/")[1] || "ai-news-agent";
  return `https://raw.githubusercontent.com/${owner}/${repo}/data/reports/`;
}
async function getJson(file) {
  const r = await fetch(baseUrl() + encodeURIComponent(file), { cache: "no-cache" });
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
async function loadReport(entry) {
  const known = state.reports[entry.id];
  if (known && known.generated_at === entry.generated_at) return known;
  const report = await getJson(entry.file);
  if (report && Array.isArray(report.stories)) state.reports[entry.id] = report;
  return report;
}
const latestDay = () => {
  const list = state.index || [];
  return list.length ? list.filter((e) => e.date === list[0].date) : [];
};
async function refresh(manual) {
  if (state.busy) return;
  state.busy = true; state.error = ""; $("sync").textContent = "Updating…";
  try {
    const index = await getJson("index.json");
    state.index = index ? index.reports : [];
    await Promise.all(latestDay().map(loadReport));
    const keep = Object.fromEntries(state.index.slice(0, 12).filter((e) => state.reports[e.id]).map((e) => [e.id, state.reports[e.id]]));
    store.set(LS.cache, { index: state.index, reports: keep });
    $("sync").textContent = state.index[0] ? `Updated ${clock(state.index[0].generated_at)}` : "";
    if (manual) toast("Up to date");
  } catch {
    state.error = "Could not load new reports. Check your connection.";
    $("sync").textContent = "Offline";
    if (manual) toast(state.error);
  }
  state.busy = false;
  render();
}

/* ---------- pieces ---------- */
const svg = (d) => {
  const ns = "http://www.w3.org/2000/svg", el = document.createElementNS(ns, "svg"), path = document.createElementNS(ns, "path");
  el.setAttribute("viewBox", "0 0 24 24"); el.setAttribute("aria-hidden", "true"); path.setAttribute("d", d); el.append(path);
  return el;
};
/* The agent found the headline but could not check a single sentence of the article. */
const unproven = (story) => /^No statement could be verified/.test(story.summary);
const sourceName = (s) => s.name.replace(/ \(via Hacker News\)$/, "");
function label(status) {
  const [text, tone, , mark] = LABELS[status] || [status, "", "", "?"];
  return h("span", { class: `label ${tone}` }, h("i", { "aria-hidden": "true" }, mark), text);
}
/* size: "lead", "second" or "" (one line in the list) */
function storyRow(story, reportId, size) {
  const id = key(reportId, story);
  return h("button", { class: `story ${size || ""}${read.has(id) ? " read" : ""}`, "data-id": id, onclick: () => openStory(story, reportId) },
    h("div", { class: "t" }, story.headline),
    size && !unproven(story) && h("p", { class: "m" }, story.summary),
    h("div", { class: "foot" }, label(story.status),
      h("span", {}, story.sources.length > 1 ? `${sourceName(story.sources[0])} and ${story.sources.length - 1} more` : story.sources.map(sourceName))));
}
function fold(title, count, ...kids) {
  return h("details", { class: "more" }, h("summary", {}, h("span", {}, title, " ", h("small", {}, String(count))), svg("m9 5 7 7-7 7")), kids);
}
function filterBar(stories) {
  const present = Object.keys(LABELS).filter((s) => stories.some((x) => x.status === s));
  if (present.length < 2) return null;
  const chip = (value, text, n) => h("button", { class: "toggle", "aria-pressed": String(state.filter === value), onclick: () => { state.filter = value; render(); } }, `${text} ${n}`);
  return h("div", { class: "toggles" }, chip("", "All", stories.length), present.map((s) => chip(s, LABELS[s][0], stories.filter((x) => x.status === s).length)));
}
function reportView(report) {
  const sorted = [...report.stories].sort((a, b) => (a.top || 99) - (b.top || 99));
  const show = (s, i) => storyRow(s, report.id, i === 0 ? "lead" : i < 3 && s.top ? "second" : "");
  if (state.filter) return sorted.filter((s) => s.status === state.filter).map((s) => storyRow(s, report.id, "second"));
  const solid = sorted.filter((s) => !unproven(s)), thin = sorted.filter(unproven);
  return [
    solid.map(show),
    !sorted.length && h("p", { class: "empty" }, "Nothing new worth reporting in this run."),
    thin.length > 0 && fold("Headlines nobody could check", thin.length, h("p", { class: "note" }, "The article could not be read or its claims could not be matched to its text. Treat these as headlines only."),
      thin.map((s) => storyRow(s, report.id))),
    report.also.length > 0 && fold("Also seen", report.also.length, h("ul", { class: "also" }, report.also.map((a) => h("li", {}, link(a.url, a.title, h("small", {}, a.source)))))),
    h("p", { class: "note closing" }, `The agent read ${report.sources_checked} sources for this report and found ${report.stories_found} stories.`,
      report.problems > 0 && " Some of its checks did not work this time."),
  ];
}
const heading = (text) => h("h2", { class: "section-title" }, text);

/* ---------- screens ---------- */
function latestScreen() {
  const day = latestDay();
  if (!state.index) return [h("p", { class: "empty" }, state.error || "Loading reports…")];
  if (!day.length) return [h("p", { class: "empty" }, "No reports yet. The first one appears here after the agent's next run.")];
  const loaded = day.map((e) => state.reports[e.id]).filter(Boolean);
  const current = loaded.find((r) => r.id === state.edition) || loaded[0];
  return [
    installBar(),
    state.error && h("p", { class: "note" }, state.error),
    current && h("div", { class: "editions", role: "group", "aria-label": "Report" },
      loaded.map((r) => h("button", { "aria-pressed": String(r === current), onclick: () => { state.edition = r.id; state.filter = ""; render(); scrollTo(0, 0); } }, slotName(r.slot))),
      h("span", {}, dayName(current.date))),
    current && [filterBar(current.stories), reportView(current)],
    !loaded.length && h("p", { class: "empty" }, "This report could not be loaded. Try refreshing."),
  ];
}
function archiveScreen() {
  if (state.open) {
    const r = state.reports[state.open];
    return [
      h("button", { class: "toggle", onclick: () => { state.open = null; state.filter = ""; render(); } }, "Back to all reports"),
      r ? [heading(`${dayName(r.date)}, ${slotName(r.slot).toLowerCase()}`), filterBar(r.stories), reportView(r)] : h("p", { class: "empty" }, "Loading…"),
    ];
  }
  const list = state.index || [];
  if (!list.length) return [h("p", { class: "empty" }, state.error || "No reports yet.")];
  const days = [...new Set(list.map((e) => e.date))];
  return days.map((d) => [heading(dayName(d)), list.filter((e) => e.date === d).map((e) =>
    h("button", { class: "story", onclick: () => openReport(e) },
      h("div", { class: "t" }, e.top),
      h("div", { class: "foot" }, h("b", {}, slotName(e.slot)), h("span", {}, e.stories === 1 ? "1 story" : `${e.stories} stories`), h("span", {}, clock(e.generated_at)))))]);
}
function savedScreen() {
  if (!saved.length) return [h("p", { class: "empty" }, "Nothing saved yet. Open a story and choose Save to keep it here.")];
  return saved.map((s) => storyRow(s.story, s.report, "second"));
}
async function openReport(entry) {
  state.open = entry.id; state.filter = ""; render(); scrollTo(0, 0);
  try { await loadReport(entry); } catch { toast("Could not load this report."); state.open = null; }
  render();
}
function installBar() {
  if (!state.install) return null;
  return h("div", { class: "install" }, h("span", {}, "Add AI News to your phone"), h("button", { class: "btn primary", onclick: async () => {
    const ask = state.install; state.install = null; ask.prompt(); await ask.userChoice; render();
  } }, "Install"));
}

/* ---------- sheet ---------- */
let returnFocus = null;
const wide = matchMedia("(min-width: 1000px)");
function openSheet(id, ...kids) {
  const already = !$("sheet").hidden;            // on a laptop the next story opens in the same place
  if (!already) returnFocus = document.activeElement;
  $("sheet-body").replaceChildren(...flat(kids));
  $("sheet").hidden = false; document.body.classList.add("has-story");
  document.body.style.overflow = wide.matches ? "" : "hidden";
  document.querySelector(".sheet-panel").scrollTop = 0;
  state.story = id; markOpen();
  if (!wide.matches || !id) $("close-sheet").focus();
  if (!already) history.pushState({ sheet: true }, "");
}
function markOpen() {
  for (const b of document.querySelectorAll(".story[data-id]")) b.setAttribute("aria-expanded", String(b.dataset.id === state.story));
}
function hideSheet() {
  if ($("sheet").hidden) return;
  $("sheet").hidden = true; document.body.style.overflow = ""; document.body.classList.remove("has-story");
  const row = [...document.querySelectorAll(".story[data-id]")].find((b) => b.dataset.id === state.story);
  state.story = null; markOpen();
  const back = row || (returnFocus && document.contains(returnFocus) ? returnFocus : null);
  if (back) back.focus({ preventScroll: true });
}
const closeSheet = () => { if (!$("sheet").hidden) history.back(); };

function openStory(story, reportId) {
  const id = key(reportId, story);
  read.add(id); store.set(LS.read, [...read].slice(-1500));
  const isSaved = () => saved.some((s) => key(s.report, s.story) === id);
  const saveBtn = h("button", { class: "btn", onclick: () => {
    saved = isSaved() ? saved.filter((s) => key(s.report, s.story) !== id) : [{ story, report: reportId }, ...saved].slice(0, 300);
    store.set(LS.saved, saved); saveBtn.textContent = isSaved() ? "Saved" : "Save"; render();
  } }, isSaved() ? "Saved" : "Save");
  const main = story.sources.find((s) => safeUrl(s.url));
  const share = h("button", { class: "btn", onclick: async () => {
    const text = `${story.headline} [${(LABELS[story.status] || [story.status])[0]}]`;
    try {
      if (navigator.share) await navigator.share({ title: story.headline, text, url: main?.url });
      else { await navigator.clipboard.writeText(`${text}\n${main?.url || ""}`); toast("Copied"); }
    } catch { /* cancelled */ }
  } }, "Share");
  const part = (title, text) => text && [h("h3", {}, title), h("p", { class: "prose" }, text)];
  render();
  openSheet(id,
    label(story.status),
    h("h2", { id: "sheet-title" }, story.headline),
    h("p", { class: "reason" }, story.status_reason || (LABELS[story.status] || [])[2]),
    unproven(story) ? h("p", { class: "prose" }, "The agent could not check any sentence of this article, so there is no summary. Open the source to read it.")
      : h("p", { class: "prose" }, story.summary),
    story.partial && h("p", { class: "note" }, "Only part of the article could be read."),
    part("Sources disagree", story.conflict),
    story.differences.length > 0 && [h("h3", {}, "Where the sources differ"), story.differences.map((d) => h("p", { class: "prose" }, d))],
    part("Why it matters", story.why),
    part("Still unknown", story.unknown),
    story.quotes.length > 0 && [h("h3", {}, "Checked against the article"), h("ul", { class: "proof" }, story.quotes.map((q) => h("li", {}, h("p", {}, q.claim), h("blockquote", {}, `“${q.quote}”`))))],
    h("h3", {}, story.sources.length > 1 ? "Sources" : "Source"),
    h("ul", { class: "links" }, story.sources.map((s) => h("li", {}, link(s.url, s.name)))),
    story.original_headline && h("p", { class: "note" }, `Original headline: ${story.original_headline}`),
    h("div", { class: "actions" }, main ? h("a", { class: "btn primary", href: main.url, target: "_blank", rel: "noopener noreferrer" }, "Read the article") : h("span", {}), saveBtn, share));
}
function openHelp() {
  openSheet(null,
    h("h2", { id: "sheet-title" }, "What the labels mean"),
    h("dl", { class: "defs" }, Object.entries(LABELS).map(([s, [, , text]]) => [h("dt", {}, label(s)), h("dd", {}, text)])),
    h("p", { class: "note" }, "A label lowers the risk of a mistake but is not a guarantee. For anything important, open the sources."),
    h("div", { class: "sheet-end" }));
}

/* ---------- start ---------- */
const SCREENS = { latest: ["AI News", latestScreen], archive: ["All reports", archiveScreen], saved: ["Saved", savedScreen] };
function render() {
  const [title, screen] = SCREENS[state.tab];
  $("title").textContent = title;
  $("view").replaceChildren(...flat(screen()));
  markOpen();
  for (const b of document.querySelectorAll(".tabs button")) {
    if (b.dataset.tab === state.tab) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  }
}
for (const b of document.querySelectorAll(".tabs button")) {
  b.addEventListener("click", () => { closeSheet(); state.tab = b.dataset.tab; state.open = null; state.filter = ""; render(); scrollTo(0, 0); });
}
$("refresh").addEventListener("click", () => refresh(true));
$("help").addEventListener("click", openHelp);
$("close-sheet").addEventListener("click", closeSheet);
$("sheet").addEventListener("click", (e) => { if (e.target === $("sheet")) closeSheet(); });
addEventListener("popstate", hideSheet);
addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); state.install = e; render(); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(false); });

const cached = store.get(LS.cache, null);
if (cached) { state.index = cached.index; state.reports = cached.reports || {}; }
render();
refresh(false);
if ("serviceWorker" in navigator && !isLocal) navigator.serviceWorker.register("sw.js").catch(() => {});
