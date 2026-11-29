import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  airSummaryText, announcementFor, chartRows, filterItems, formatNumber, isValidPlan, isValidProfile, kmFromKg, summarize, togglePick,
} from "../../public/js/plan.js";

const example = JSON.parse(readFileSync(new URL("../../public/example.json", import.meta.url), "utf8"));
const item = (over = {}) => ({
  id: "x", category: "routine", title: "T", when: "", steps: [], cause: "", effect: "", co2e_kg_year: 100,
  air: "", effort: 1, cost: "", assumption: "", ...over,
});
const planOf = (...items) => ({ headline: "h", context: [], items });

test("the bundled example plan is valid", () => {
  assert.equal(isValidPlan(example.plan), true);
});

test("isValidPlan rejects malformed plans", () => {
  const bad = [
    null, {}, planOf(), { ...planOf(item()), headline: 3 }, { ...planOf(item()), context: "x" },
    planOf(item({ category: "other" })), planOf(item({ co2e_kg_year: -1 })), planOf(item({ co2e_kg_year: "5" })),
    planOf(item({ effort: 0 })), planOf(item({ effort: 4 })), planOf(item({ steps: [1] })), planOf(item({ title: "" })),
    planOf(item({ id: 1 })), planOf(item({ cause: null })), planOf(item(), item()), // duplicate ids
    planOf(item({ category: "__proto__" })), planOf(null),
  ];
  bad.forEach((plan, i) => assert.equal(isValidPlan(plan), false, `case ${i}`));
});

test("togglePick adds, removes and never mutates", () => {
  const start = new Set(["a"]);
  const added = togglePick(start, "b");
  assert.deepEqual([...added].sort(), ["a", "b"]);
  assert.deepEqual([...togglePick(added, "a")], ["b"]);
  assert.deepEqual([...start], ["a"]);
});

test("summarize totals only the picked items", () => {
  const items = [item({ id: "a", co2e_kg_year: 170 }), item({ id: "b", category: "air", co2e_kg_year: 0 }), item({ id: "c", co2e_kg_year: 50 })];
  const s = summarize(items, new Set(["a", "b"]));
  assert.deepEqual({ count: s.count, total: s.total, kg: s.kg, airCount: s.airCount }, { count: 2, total: 3, kg: 170, airCount: 1 });
  assert.equal(Math.round(s.km), 1000);
  assert.deepEqual(summarize(items, new Set()), { count: 0, total: 3, kg: 0, km: 0, airCount: 0 });
});

test("summarize ignores picks that are not in the plan", () => {
  assert.equal(summarize([item({ id: "a" })], new Set(["ghost"])).count, 0);
});

test("chartRows sorts, scales bars to the largest and skips zero savings", () => {
  const items = [item({ id: "a", co2e_kg_year: 50 }), item({ id: "b", co2e_kg_year: 200 }), item({ id: "c", co2e_kg_year: 0 }), item({ id: "d", co2e_kg_year: 1 })];
  const rows = chartRows(items, new Set(["b"]));
  assert.deepEqual(rows.map((r) => r.id), ["b", "a", "d"]);
  assert.deepEqual(rows.map((r) => r.widthPercent), [100, 25, 3]); // small bars keep a visible minimum
  assert.deepEqual(rows.map((r) => r.picked), [true, false, false]);
  assert.deepEqual(chartRows([item({ co2e_kg_year: 0 })], new Set()), []);
});

test("filterItems", () => {
  const items = [item({ id: "a" }), item({ id: "b", category: "air" })];
  assert.equal(filterItems(items, "all").length, 2);
  assert.deepEqual(filterItems(items, "air").map((i) => i.id), ["b"]);
  assert.deepEqual(filterItems(items, "swap"), []);
});

test("text helpers", () => {
  assert.equal(airSummaryText(0), "actions in your plan");
  assert.equal(airSummaryText(1), "1 of them cleans your indoor air");
  assert.equal(airSummaryText(3), "3 of them clean your indoor air");
  assert.equal(formatNumber(1234.6), "1,235");
  assert.equal(Math.round(kmFromKg(17)), 100);
  assert.match(announcementFor({ count: 2, total: 8, kg: 540 }), /^2 of 8 actions in your plan, about 540 kilograms/);
});

test("isValidProfile accepts the example profile and rejects odd shapes", () => {
  assert.equal(isValidProfile(example.profile), true);
  assert.equal(isValidProfile({ loc: "Oslo", flags: [] }), true);
  for (const bad of [null, [], "x", { flags: "damp" }, { flags: [3] }, { loc: {} }, { dist: [1] }]) {
    assert.equal(isValidProfile(bad), false, JSON.stringify(bad));
  }
});
