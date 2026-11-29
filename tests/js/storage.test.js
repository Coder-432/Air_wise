import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { STORAGE_KEY, createStore } from "../../public/js/storage.js";

const example = JSON.parse(readFileSync(new URL("../../public/example.json", import.meta.url), "utf8"));

function fakeStorage(initial = {}) {
  const data = { ...initial };
  return { data, getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v; }, removeItem: (k) => { delete data[k]; } };
}
const state = (picks = ["r1"]) => ({ profile: example.profile, plan: example.plan, picks: new Set(picks) });

test("save then load round-trips plan, profile and picks", () => {
  const store = createStore(fakeStorage());
  assert.equal(store.save(state(["r1", "a1"])), true);
  const loaded = store.load();
  assert.deepEqual(loaded.plan, example.plan);
  assert.deepEqual(loaded.profile, example.profile);
  assert.deepEqual([...loaded.picks].sort(), ["a1", "r1"]);
});

test("nothing saved means null", () => {
  assert.equal(createStore(fakeStorage()).load(), null);
});

test("corrupt, tampered or wrongly shaped data is ignored", () => {
  const cases = ["{not json", "42", "[]", JSON.stringify({ profile: {}, plan: { items: [{ id: 1 }] } }),
    JSON.stringify({ profile: null, plan: example.plan }), JSON.stringify({ plan: example.plan })];
  for (const raw of cases) assert.equal(createStore(fakeStorage({ [STORAGE_KEY]: raw })).load(), null, raw);
});

test("picks for unknown items are dropped", () => {
  const storage = fakeStorage({ [STORAGE_KEY]: JSON.stringify({ profile: {}, plan: example.plan, picks: ["r1", "ghost", 7] }) });
  assert.deepEqual([...createStore(storage).load().picks], ["r1"]);
  storage.data[STORAGE_KEY] = JSON.stringify({ profile: {}, plan: example.plan, picks: "nope" });
  assert.equal(createStore(storage).load().picks.size, 0);
});

test("clear removes the saved plan", () => {
  const storage = fakeStorage();
  const store = createStore(storage);
  store.save(state());
  store.clear();
  assert.equal(store.load(), null);
});

test("unavailable or failing storage never throws", () => {
  const broken = { getItem() { throw new Error("denied"); }, setItem() { throw new Error("quota"); }, removeItem() { throw new Error("denied"); } };
  for (const storage of [broken, null, undefined]) {
    const store = createStore(storage);
    assert.equal(store.load(), null);
    assert.equal(store.save(state()), false);
    assert.doesNotThrow(() => store.clear());
  }
});

test("a saved profile with the wrong shape is rejected instead of breaking the form", () => {
  for (const profile of [{ flags: 5 }, { flags: [1] }, { loc: { a: 1 } }, [], "x", null]) {
    const storage = fakeStorage({ [STORAGE_KEY]: JSON.stringify({ profile, plan: example.plan, picks: [] }) });
    assert.equal(createStore(storage).load(), null, JSON.stringify(profile));
  }
});
