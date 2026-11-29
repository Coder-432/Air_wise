import assert from "node:assert/strict";
import { test } from "node:test";
import { FIELD_IDS, LOCATION_ERROR, fillProfile, readProfile, validateProfile } from "../../public/js/form.js";

function fakeDoc(values, checked = []) {
  const fields = Object.fromEntries(FIELD_IDS.map((id) => [id, { value: values[id] ?? "" }]));
  const boxes = ["pets", "damp or mould", "young children"].map((value) => ({ value, checked: checked.includes(value) }));
  return {
    fields, boxes,
    getElementById: (id) => fields[id],
    querySelectorAll: (selector) => (selector === "#flags input:checked" ? boxes.filter((b) => b.checked) : boxes),
  };
}

test("readProfile trims text and collects checked flags", () => {
  const doc = fakeDoc({ loc: "  Oslo  ", dist: " 12 " }, ["pets"]);
  const profile = readProfile(doc);
  assert.equal(profile.loc, "Oslo");
  assert.equal(profile.dist, "12");
  assert.deepEqual(profile.flags, ["pets"]);
  assert.deepEqual(Object.keys(profile).sort(), [...FIELD_IDS, "flags"].sort());
});

test("fillProfile writes values and ticks the matching flags only", () => {
  const doc = fakeDoc({});
  fillProfile({ loc: "Leeds", diet: "Vegan", flags: ["damp or mould"] }, doc);
  assert.equal(doc.fields.loc.value, "Leeds");
  assert.equal(doc.fields.diet.value, "Vegan");
  assert.deepEqual(doc.boxes.map((b) => b.checked), [false, true, false]);
  fillProfile({}, doc); // missing flags clears them, missing fields are left alone
  assert.equal(doc.fields.loc.value, "Leeds");
  assert.deepEqual(doc.boxes.map((b) => b.checked), [false, false, false]);
});

test("validateProfile needs a location containing a letter", () => {
  for (const loc of ["", "   ", "123", "!!!", undefined]) assert.equal(validateProfile({ loc }), LOCATION_ERROR, String(loc));
  for (const loc of ["Oslo", "東京", "Zürich", "N1 Leeds"]) assert.equal(validateProfile({ loc }), "", loc);
});
