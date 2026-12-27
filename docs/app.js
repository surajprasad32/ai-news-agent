/* AI News reader. Shows the JSON reports that the agent saves.
   All news text is untrusted: it is only ever set as plain text, never as HTML. */
"use strict";

const LABELS = {
  "CONFIRMED": ["Confirmed", "good", "At least 2 independent sources support the same claim, and one of them is a trusted publisher."],
  "COMPANY CLAIM": ["Company claim", "warn", "Only the company itself says so, for example its own test results."],
  "RESEARCH CLAIM": ["Research claim", "warn", "Only the authors' own paper or code says so."],
  "NOT CONFIRMED YET": ["Not confirmed yet", "", "Only one source, or the sources found do not back the same claim."],
  "DISPUTED": ["Disputed", "bad", "Sources disagree. The story shows both versions."],
  "UNCHECKED": ["Unchecked", "info", "The comparison with other sources could not run this time. Read it with care."],
};
const SLOT = { morning: "Morning", afternoon: "Afternoon", evening: "Evening" };
const LS = { cache: "news.cache", read: "news.read", saved: "news.saved" };

/* localStorage can throw (private mode): then the app still works, it just forgets. */
const store = {
  get(k, fallback) { try { return JSON.parse(localStorage.getItem(k)) ?? fallback; } catch { return fallback; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* not saved */ } },
};

const state = { tab: "latest", open: null, index: null, reports: {}, filter: "", busy: false, error: "", install: null };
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
  return days === 0 ? `Today, ${text}` : days === 1 ? `Yesterday, ${text}` : text;
}
const clock = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); };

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
function label(status) {
  const [text, tone] = LABELS[status] || [status, ""];
  return h("span", { class: `label ${tone}` }, text);
}
function storyCard(story, reportId) {
  const names = story.sources.map((s) => s.name);
  return h("button", { class: `card${read.has(key(reportId, story)) ? " read" : ""}`, onclick: () => openStory(story, reportId) },
    h("div", { class: "body" },
      label(story.status),
      h("div", { class: "t" }, story.headline),
      h("div", { class: "m" }, story.summary),
      h("div", { class: "foot" }, h("span", {}, names[0] || ""), names.length > 1 && h("span", {}, `+${names.length - 1} more`))));
}
function filterBar(stories) {
  const present = Object.keys(LABELS).filter((s) => stories.some((x) => x.status === s));
  if (present.length < 2) return null;
  const chip = (value, text) => h("button", { class: "toggle", "aria-pressed": String(state.filter === value), onclick: () => { state.filter = value; render(); } }, text);
  return h("div", { class: "toggles" }, chip("", "All"), present.map((s) => chip(s, LABELS[s][0])));
}
function reportView(report) {
  const stories = [...report.stories].sort((a, b) => (a.top || 99) - (b.top || 99)).filter((s) => !state.filter || s.status === state.filter);
  return [
    stories.map((s) => storyCard(s, report.id)),
    !stories.length && h("p", { class: "empty" }, state.filter ? "No stories with this label." : "No main stories in this report."),
    !state.filter && report.also.length > 0 && [
      h("h2", { class: "section-title" }, "Also seen"),
      h("ul", { class: "also" }, report.also.map((a) => h("li", {}, link(a.url, a.title, h("small", {}, a.source))))),
    ],
    h("p", { class: "note" }, `${report.sources_checked} sources read, ${report.stories_found} stories found.`,
      report.problems > 0 && " Some checks had problems in this run."),
  ];
}
const heading = (text) => h("h2", { class: "section-title" }, text);

/* ---------- screens ---------- */
function latestScreen() {
  const day = latestDay();
  if (!state.index) return [h("p", { class: "empty" }, state.error || "Loading reports…")];
  if (!day.length) return [h("p", { class: "empty" }, "No reports yet. The first one appears here after the agent's next run.")];
  const loaded = day.map((e) => state.reports[e.id]).filter(Boolean);
  return [
    installBar(),
    state.error && h("p", { class: "note" }, state.error),
    filterBar(loaded.flatMap((r) => r.stories)),
    loaded.map((r) => [heading(`${dayName(r.date)} · ${slotName(r.slot)} · ${clock(r.generated_at)}`), reportView(r)]),
    !loaded.length && h("p", { class: "empty" }, "This report could not be loaded. Try refreshing."),
  ];
}
function archiveScreen() {
  if (state.open) {
    const r = state.reports[state.open];
    return [
      h("button", { class: "toggle", onclick: () => { state.open = null; state.filter = ""; render(); } }, "‹ All reports"),
      r ? [heading(`${dayName(r.date)} · ${slotName(r.slot)} · ${clock(r.generated_at)}`), filterBar(r.stories), reportView(r)] : h("p", { class: "empty" }, "Loading…"),
    ];
  }
  const list = state.index || [];
  if (!list.length) return [h("p", { class: "empty" }, state.error || "No reports yet.")];
  const days = [...new Set(list.map((e) => e.date))];
  return days.map((d) => [heading(dayName(d)), list.filter((e) => e.date === d).map((e) =>
    h("button", { class: "card", onclick: () => openReport(e) }, h("div", { class: "body" },
      h("div", { class: "foot" }, h("b", {}, slotName(e.slot)), h("span", {}, e.stories === 1 ? "1 story" : `${e.stories} stories`)),
      h("div", { class: "m" }, e.top))))]);
}
function savedScreen() {
  if (!saved.length) return [h("p", { class: "empty" }, "Nothing saved yet. Open a story and choose Save.")];
  return saved.map((s) => storyCard(s.story, s.report));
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
function openSheet(...kids) {
  returnFocus = document.activeElement;
  $("sheet-body").replaceChildren(...flat(kids));
  $("sheet").hidden = false; document.body.style.overflow = "hidden";
  document.querySelector(".sheet-panel").scrollTop = 0;
  $("close-sheet").focus();
  history.pushState({ sheet: true }, "");
}
function hideSheet() {
  if ($("sheet").hidden) return;
  $("sheet").hidden = true; document.body.style.overflow = "";
  if (returnFocus && document.contains(returnFocus)) returnFocus.focus();
}
const closeSheet = () => { if (!$("sheet").hidden) history.back(); };

function openStory(story, reportId) {
  const id = key(reportId, story);
  read.add(id); store.set(LS.read, [...read].slice(-1500));
  const isSaved = () => saved.some((s) => key(s.report, s.story) === id);
  const saveBtn = h("button", { class: "btn", onclick: () => {
    saved = isSaved() ? saved.filter((s) => key(s.report, s.story) !== id) : [{ story, report: reportId }, ...saved].slice(0, 300);
    store.set(LS.saved, saved); saveBtn.textContent = isSaved() ? "Saved ✓" : "Save"; render();
  } }, isSaved() ? "Saved ✓" : "Save");
  const main = story.sources.find((s) => safeUrl(s.url));
  const share = h("button", { class: "btn", onclick: async () => {
    const text = `${story.headline} [${(LABELS[story.status] || [story.status])[0]}]`;
    try {
      if (navigator.share) await navigator.share({ title: story.headline, text, url: main?.url });
      else { await navigator.clipboard.writeText(`${text}\n${main?.url || ""}`); toast("Copied"); }
    } catch { /* cancelled */ }
  } }, "Share");
  const part = (title, text) => text && [h("h3", {}, title), h("p", {}, text)];
  render();
  openSheet(
    label(story.status),
    h("h2", { id: "sheet-title" }, story.headline),
    story.original_headline && h("p", { class: "note" }, `Original headline: ${story.original_headline}`),
    h("p", { class: "reason" }, story.status_reason || (LABELS[story.status] || [])[2]),
    h("p", {}, story.summary),
    story.partial && h("p", { class: "note" }, "Only part of the article could be read."),
    part("Sources disagree", story.conflict),
    story.differences.length > 0 && [h("h3", {}, "Differences between sources"), story.differences.map((d) => h("p", {}, d))],
    part("Why it matters", story.why),
    part("Still unknown", story.unknown),
    story.quotes.length > 0 && [h("h3", {}, "Proof from the article"), story.quotes.map((q) => h("blockquote", {}, h("b", {}, q.claim), `“${q.quote}”`))],
    h("h3", {}, "Sources"),
    h("ul", { class: "links" }, story.sources.map((s) => h("li", {}, link(s.url, s.name)))),
    h("div", { class: "big-actions" }, saveBtn, share));
}
function openHelp() {
  openSheet(
    h("h2", { id: "sheet-title" }, "What the labels mean"),
    h("dl", { class: "defs" }, Object.entries(LABELS).map(([s, [, , text]]) => [h("dt", {}, label(s)), h("dd", {}, text)])),
    h("p", { class: "note" }, "A label lowers the risk of a mistake but is not a guarantee. For anything important, open the sources."));
}

/* ---------- start ---------- */
const SCREENS = { latest: ["AI News", latestScreen], archive: ["All reports", archiveScreen], saved: ["Saved", savedScreen] };
function render() {
  const [title, screen] = SCREENS[state.tab];
  $("title").textContent = title;
  $("view").replaceChildren(...flat(screen()));
  for (const b of document.querySelectorAll(".tabs button")) {
    if (b.dataset.tab === state.tab) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  }
}
for (const b of document.querySelectorAll(".tabs button")) {
  b.addEventListener("click", () => { state.tab = b.dataset.tab; state.open = null; state.filter = ""; render(); scrollTo(0, 0); });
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
