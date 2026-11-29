/** Airwise page controller: wires the form, the server and the renderer together. */

import { ApiError, REQUEST_TIMEOUT_MS, loadExample, requestPlan } from "./api.js";
import { qs } from "./dom.js";
import { fillProfile, readProfile, validateProfile } from "./form.js";
import { FILTERS, announcementFor, filterItems, summarize, togglePick } from "./plan.js";
import { loadingView, noticeView, renderPlan } from "./render.js";
import { createStore } from "./storage.js";

const EXAMPLE_PICKS = ["r1", "r2", "a1"];

const el = {
  form: qs("#form"), plan: qs("#plan"), live: qs("#live"), go: qs("#go"), clear: qs("#clear"),
  loc: qs("#loc"), locError: qs("#loc-error"),
};
const store = createStore(safeLocalStorage());
let state = null; // { profile, plan, example, picks: Set, tab }
let controller = null;

function safeLocalStorage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

const ANNOUNCE_DELAY_MS = 50; // clear first, then set, so screen readers repeat identical messages

function announce(message) {
  el.live.textContent = "";
  setTimeout(() => { el.live.textContent = message; }, ANNOUNCE_DELAY_MS);
}

/** Re-render the plan. With `focusKey`, keep keyboard focus on that control and announce `message`. */
function show(focusKey, message) {
  el.plan.replaceChildren(...renderPlan(state, { onPick, onFilter }));
  el.clear.hidden = state.example;
  if (!focusKey) return;
  el.plan.querySelector(`[data-key="${CSS.escape(focusKey)}"]`)?.focus();
  announce(message);
}

function persist() {
  if (!state.example) store.save(state);
}

function onPick(id) {
  state.picks = togglePick(state.picks, id);
  persist();
  const title = state.plan.items.find((item) => item.id === id)?.title ?? "";
  const action = state.picks.has(id) ? "Added to your plan" : "Removed from your plan";
  show(`pick:${id}`, `${action}: ${title}. ${announcementFor(summarize(state.plan.items, state.picks))}`);
}

function onFilter(key) {
  state.tab = key;
  const label = FILTERS.find(([filterKey]) => filterKey === key)?.[1] ?? key;
  show(`tab:${key}`, `Showing ${filterItems(state.plan.items, key).length} actions: ${label}.`);
}

function setBusy(busy) {
  el.go.disabled = busy;
  el.go.textContent = busy ? "Building…" : "Build my plan";
  el.plan.setAttribute("aria-busy", String(busy));
}

function showFieldError(message) {
  el.locError.textContent = message;
  el.locError.hidden = !message;
  el.loc.setAttribute("aria-invalid", String(Boolean(message)));
}

function failureMessage(error, timedOut) {
  if (error.name !== "AbortError") return error instanceof ApiError ? error.message : "Could not reach the server.";
  return timedOut ? "That took too long. Try again." : "";
}

async function build(profile) {
  setBusy(true);
  el.plan.replaceChildren(loadingView(() => controller?.abort()));
  announce("Building your plan.");
  controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, REQUEST_TIMEOUT_MS);
  try {
    const { plan, demo } = await requestPlan(profile, { signal: controller.signal });
    state = { profile, plan, example: demo, demoNotice: demo, picks: new Set(), tab: "all" };
    persist();
    show();
    announce(`Your plan is ready with ${plan.items.length} actions.`);
    el.plan.focus({ preventScroll: true });
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.plan.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  } catch (error) {
    if (state) show();
    else el.plan.replaceChildren();
    const message = failureMessage(error, timedOut);
    if (message) {
      const notice = noticeView(message, true);
      el.plan.prepend(notice);
      notice.focus({ preventScroll: true });
    }
  } finally {
    clearTimeout(timer);
    controller = null;
    setBusy(false);
    if (document.activeElement === document.body) el.go.focus(); // the Stop or Build button just went away
  }
}

async function start() {
  const saved = store.load();
  if (saved) {
    state = { ...saved, example: false, demoNotice: false, tab: "all" };
  } else {
    try {
      const example = await loadExample();
      state = { profile: example.profile, plan: example.plan, example: true, demoNotice: false, picks: new Set(EXAMPLE_PICKS), tab: "all" };
    } catch {
      el.plan.replaceChildren(noticeView("Could not load the example plan. Fill in the form and press Build.", true));
      return;
    }
  }
  fillProfile(state.profile);
  show();
}

el.form.addEventListener("submit", (event) => {
  event.preventDefault();
  const profile = readProfile();
  const problem = validateProfile(profile);
  showFieldError(problem);
  if (problem) el.loc.focus();
  else build(profile);
});
el.loc.addEventListener("input", () => { if (!el.locError.hidden) showFieldError(validateProfile(readProfile())); });
el.clear.addEventListener("click", async () => {
  store.clear();
  announce("Saved plan cleared.");
  await start();
  el.loc.focus();
});

start();
