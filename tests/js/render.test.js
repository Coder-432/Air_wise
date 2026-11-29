import { mount } from "./fake-dom.js"; // installs the fake document first
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { h } from "../../public/js/dom.js";
import { loadingView, noticeView, renderPlan } from "../../public/js/render.js";

const example = JSON.parse(readFileSync(new URL("../../public/example.json", import.meta.url), "utf8"));
const stateOf = (over = {}) => ({ profile: { loc: "Leeds" }, plan: example.plan, example: false, picks: new Set(["r1"]), tab: "all", ...over });
const noop = { onPick() {}, onFilter() {} };
const tag = (root, name) => root.findAll((n) => n.tagName === name.toUpperCase());

test("h sets attributes, classes, text and skips empty values", () => {
  const el = h("button", { class: "a b", type: "button", disabled: true, hidden: false, title: null, text: "Go" });
  assert.equal(el.className, "a b");
  assert.equal(el.getAttribute("type"), "button");
  assert.equal(el.getAttribute("disabled"), "");
  assert.equal(el.getAttribute("hidden"), null);
  assert.equal(el.getAttribute("title"), null);
  assert.equal(el.textContent, "Go");
});

test("h flattens children and skips falsy ones", () => {
  const el = h("p", null, "a", [h("b", { text: "b" }), null, ["c"]], false, undefined);
  assert.equal(el.textContent, "abc");
});

test("renders one card per item with the impact explained", () => {
  const root = mount(renderPlan(stateOf(), noop));
  const cards = tag(root, "article");
  assert.equal(cards.length, example.plan.items.length);
  const first = cards[0];
  assert.match(first.textContent, /Direct impact/);
  assert.match(first.textContent, /What changes/);
  assert.match(first.textContent, /What it does/);
  assert.match(first.textContent, /kg CO₂e \/ yr/);
});

test("filtering shows only that category", () => {
  const root = mount(renderPlan(stateOf({ tab: "air" }), noop));
  const cards = tag(root, "article");
  assert.ok(cards.length > 0);
  assert.ok(cards.every((c) => c.hasClass("air")));
});

test("pick buttons reflect state, have unique keys and call back", () => {
  const picked = [];
  const root = mount(renderPlan(stateOf({ picks: new Set(["r1", "a1"]) }), { ...noop, onPick: (id) => picked.push(id) }));
  const buttons = root.findAll((n) => n.hasClass("pick"));
  assert.equal(buttons.length, example.plan.items.length);
  assert.equal(new Set(buttons.map((b) => b.getAttribute("data-key"))).size, buttons.length);
  assert.deepEqual(buttons.filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.getAttribute("data-key")), ["pick:r1", "pick:a1"]);
  buttons[1].click();
  assert.deepEqual(picked, [example.plan.items[1].id]);
});

test("every pick button has a unique accessible name", () => {
  const root = mount(renderPlan(stateOf(), noop));
  const names = root.findAll((n) => n.hasClass("pick")).map((b) => b.textContent);
  assert.equal(new Set(names).size, names.length);
  assert.ok(names.every((n) => n.startsWith("Add to my plan")));
});

test("filter buttons mark the active one and call back", () => {
  const keys = [];
  const root = mount(renderPlan(stateOf({ tab: "swap" }), { ...noop, onFilter: (k) => keys.push(k) }));
  const tabs = root.findAll((n) => n.hasClass("tab"));
  assert.deepEqual(tabs.map((t) => t.getAttribute("aria-pressed")), ["false", "false", "false", "true"]);
  tabs[1].click();
  assert.deepEqual(keys, ["routine"]);
});

test("totals show the picked savings", () => {
  const state = stateOf({ picks: new Set(["r1", "r2"]) });
  const root = mount(renderPlan(state, noop));
  const stats = root.findAll((n) => n.hasClass("stat")).map((n) => n.textContent);
  assert.match(stats[0], /^490/);
  assert.match(stats[2], /^2 \/ 8/);
});

test("chart rows are a list, with a text alternative for the bar state", () => {
  const root = mount(renderPlan(stateOf({ picks: new Set(["r1"]) }), noop));
  const rows = root.findAll((n) => n.tagName === "LI" && n.hasClass("bar"));
  assert.ok(rows.length >= 3);
  assert.ok(rows[0].hasClass("on"));
  assert.match(rows[0].textContent, /in your plan/);
  assert.match(rows[1].textContent, /not in your plan/);
  const fill = rows[0].findAll((n) => n.hasClass("fill"))[0];
  assert.equal(fill.getAttribute("aria-hidden"), "true");
  assert.equal(fill.style.width, "100%");
});

test("untrusted text is rendered as text, never as markup", () => {
  const evil = '<img src=x onerror="alert(1)">';
  const plan = { ...example.plan, headline: evil, items: example.plan.items.map((i, n) => (n === 0 ? { ...i, title: evil, cause: evil, steps: [evil] } : i)) };
  const root = mount(renderPlan(stateOf({ plan, profile: { loc: evil } }), noop));
  assert.equal(tag(root, "img").length, 0);
  assert.ok(root.textContent.includes(evil));
});

test("example plans are labelled as examples", () => {
  const root = mount(renderPlan(stateOf({ example: true }), noop));
  assert.ok(root.findAll((n) => n.hasClass("tag") && n.hasClass("ex")).length === 1);
  const own = mount(renderPlan(stateOf({ profile: { loc: "Oslo" } }), noop));
  assert.match(own.findAll((n) => n.hasClass("tag"))[0].textContent, /Plan for Oslo/);
});

test("loading and notice views", () => {
  let stopped = false;
  const loading = mount([loadingView(() => { stopped = true; })]);
  tag(loading, "button")[0].click();
  assert.ok(stopped);
  assert.equal(noticeView("Oops", true).getAttribute("role"), "alert");
  assert.equal(noticeView("FYI", false).getAttribute("role"), "status");
});

test("the demo notice is part of the plan view, so it survives re-renders", () => {
  const withNotice = mount(renderPlan(stateOf({ example: true, demoNotice: true }), noop));
  assert.match(withNotice.textContent, /Demo mode: no API key/);
  assert.match(withNotice.textContent, /Demo plan, not tailored/);
  assert.doesNotMatch(mount(renderPlan(stateOf(), noop)).textContent, /Demo mode/);
});

test("error notices can take focus", () => {
  assert.equal(noticeView("bad", true).getAttribute("tabindex"), "-1");
  assert.equal(noticeView("fine", false).getAttribute("tabindex"), null);
});
