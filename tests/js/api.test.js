import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ApiError, loadExample, requestPlan } from "../../public/js/api.js";

const example = JSON.parse(readFileSync(new URL("../../public/example.json", import.meta.url), "utf8"));
const reply = (status, body) => async () => ({ ok: status < 400, status, json: async () => { if (body === undefined) throw new Error("no json"); return body; } });

test("requestPlan posts JSON and returns the plan", async () => {
  let seen;
  const fetchImpl = async (url, init) => { seen = { url, init }; return reply(200, { plan: example.plan, demo: false })(); };
  const result = await requestPlan({ loc: "Oslo" }, { fetchImpl });
  assert.equal(seen.url, "/api/plan");
  assert.equal(seen.init.method, "POST");
  assert.equal(seen.init.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(seen.init.body), { loc: "Oslo" });
  assert.deepEqual(result, { plan: example.plan, demo: false });
});

test("demo flag is carried through as a boolean", async () => {
  const result = await requestPlan({}, { fetchImpl: reply(200, { plan: example.plan, demo: 1 }) });
  assert.equal(result.demo, true);
});

test("server error messages are shown as ApiError", async () => {
  await assert.rejects(requestPlan({}, { fetchImpl: reply(429, { error: "Too many requests." }) }), (e) => e instanceof ApiError && e.message === "Too many requests.");
});

test("an error response without a body still gives a friendly message", async () => {
  await assert.rejects(requestPlan({}, { fetchImpl: reply(500, undefined) }), /Something went wrong/);
});

test("a malformed plan from the server is refused", async () => {
  await assert.rejects(requestPlan({}, { fetchImpl: reply(200, { plan: { items: [{ id: 1 }] } }) }), /unexpected shape/);
  await assert.rejects(requestPlan({}, { fetchImpl: reply(200, {}) }), /unexpected shape/);
});

test("network failures become ApiError, aborts pass through", async () => {
  await assert.rejects(requestPlan({}, { fetchImpl: async () => { throw new TypeError("offline"); } }), (e) => e instanceof ApiError && /reach the server/.test(e.message));
  const abort = Object.assign(new Error("aborted"), { name: "AbortError" });
  await assert.rejects(requestPlan({}, { fetchImpl: async () => { throw abort; } }), (e) => e === abort);
});

test("loadExample returns a valid example and rejects bad ones", async () => {
  assert.deepEqual(await loadExample(reply(200, example)), example);
  await assert.rejects(loadExample(reply(404, {})), ApiError);
  await assert.rejects(loadExample(reply(200, { plan: {} })), ApiError);
});
