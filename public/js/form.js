/** The profile form: reading, filling and validating it. */

export const FIELD_IDS = Object.freeze(["loc", "home", "tenure", "heat", "cook", "commute", "dist", "days", "diet", "people", "budget", "extra"]);
export const LOCATION_ERROR = "Enter your city or area.";

export function readProfile(doc = document) {
  const profile = {};
  for (const id of FIELD_IDS) profile[id] = doc.getElementById(id).value.trim();
  profile.flags = [...doc.querySelectorAll("#flags input:checked")].map((box) => box.value);
  return profile;
}

export function fillProfile(profile, doc = document) {
  for (const id of FIELD_IDS) if (profile[id] !== null && profile[id] !== undefined) doc.getElementById(id).value = profile[id];
  for (const box of doc.querySelectorAll("#flags input")) box.checked = (profile.flags ?? []).includes(box.value);
}

/** An error message for the first problem found, or "" when the profile can be submitted. */
export function validateProfile(profile) {
  return /\p{L}/u.test(profile.loc ?? "") ? "" : LOCATION_ERROR;
}
