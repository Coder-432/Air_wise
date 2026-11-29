/** Saves the last plan in the browser. Every failure (private mode, quota, tampering) degrades to "nothing saved". */

import { isValidPlan, isValidProfile } from "./plan.js";

export const STORAGE_KEY = "airwise-v1";

/** `storage` is window.localStorage, or null/undefined when unavailable. Injected so tests can fake it. */
export function createStore(storage, key = STORAGE_KEY) {
  return {
    /** The saved { profile, plan, picks: Set } or null if absent or invalid. */
    load() {
      try {
        const saved = JSON.parse(storage?.getItem(key) ?? "null");
        const valid = saved && isValidProfile(saved.profile) && isValidPlan(saved.plan);
        if (!valid) return null;
        const known = new Set(saved.plan.items.map((i) => i.id));
        const picks = new Set((Array.isArray(saved.picks) ? saved.picks : []).filter((id) => known.has(id)));
        return { profile: saved.profile, plan: saved.plan, picks };
      } catch {
        return null;
      }
    },
    save({ profile, plan, picks }) {
      if (!storage) return false;
      try {
        storage.setItem(key, JSON.stringify({ profile, plan, picks: [...picks] }));
        return true;
      } catch {
        return false;
      }
    },
    clear() {
      try {
        storage?.removeItem(key);
      } catch {
        /* nothing to clear */
      }
    },
  };
}
