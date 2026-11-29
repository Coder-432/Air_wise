/** Pure plan logic: validation, totals and chart data. No DOM, so it is unit tested with node:test. */

export const CATEGORIES = Object.freeze({ routine: "Daily routine", air: "Indoor air", swap: "Swap" });
export const EFFORT_LABELS = Object.freeze(["", "Easy", "Some effort", "A project"]);
export const FILTERS = Object.freeze([["all", "All"], ["routine", "Routines"], ["air", "Indoor air"], ["swap", "Swaps"]]);
/** A petrol car emits roughly this many kg CO2e per km. Used only to express savings as km not driven. */
export const KG_CO2E_PER_PETROL_KM = 0.17;
const MIN_BAR_PERCENT = 3;

export const formatNumber = (n) => Math.round(n).toLocaleString("en");
export const kmFromKg = (kg) => kg / KG_CO2E_PER_PETROL_KM;

const MAX_KG_PER_YEAR = 20000; // the server clamps to the same ceiling
const isText = (v) => typeof v === "string";
const isNumber = (v) => Number.isFinite(v);

function isValidItem(item) {
  return Boolean(item) && isText(item.id) && isText(item.title) && item.title.length > 0
    && Object.hasOwn(CATEGORIES, item.category) && Array.isArray(item.steps) && item.steps.every(isText)
    && [item.cause, item.effect, item.air, item.cost, item.when, item.assumption].every(isText)
    && isNumber(item.co2e_kg_year) && item.co2e_kg_year >= 0 && item.co2e_kg_year <= MAX_KG_PER_YEAR
    && Number.isInteger(item.effort) && item.effort >= 1 && item.effort <= 3;
}

/** True for a saved profile whose fields can safely be put back into the form. */
export function isValidProfile(profile) {
  if (typeof profile !== "object" || profile === null || Array.isArray(profile)) return false;
  const { flags, ...rest } = profile;
  const flagsOk = flags === undefined || (Array.isArray(flags) && flags.every((flag) => typeof flag === "string"));
  return flagsOk && Object.values(rest).every((v) => v === null || ["string", "number"].includes(typeof v));
}

/** True when `plan` has the shape the renderer relies on. Guards against stale or tampered data. */
export function isValidPlan(plan) {
  return Boolean(plan) && isText(plan.headline) && Array.isArray(plan.context) && plan.context.every(isText)
    && Array.isArray(plan.items) && plan.items.length > 0 && plan.items.every(isValidItem)
    && new Set(plan.items.map((i) => i.id)).size === plan.items.length;
}

export const filterItems = (items, tab) => (tab === "all" ? items : items.filter((i) => i.category === tab));

/** A new Set with `id` added, or removed if it was there. */
export function togglePick(picks, id) {
  const next = new Set(picks);
  if (!next.delete(id)) next.add(id);
  return next;
}

/** Totals for the picked items. */
export function summarize(items, picks) {
  const picked = items.filter((i) => picks.has(i.id));
  const kg = picked.reduce((sum, i) => sum + i.co2e_kg_year, 0);
  return {
    count: picked.length,
    total: items.length,
    kg,
    km: kmFromKg(kg),
    airCount: picked.filter((i) => i.category === "air").length,
  };
}

export function airSummaryText(airCount) {
  if (airCount === 0) return "actions in your plan";
  return `${airCount} of them ${airCount === 1 ? "cleans" : "clean"} your indoor air`;
}

export function announcementFor(summary) {
  return `${summary.count} of ${summary.total} actions in your plan, about ${formatNumber(summary.kg)} kilograms of CO2e saved a year.`;
}

/** Rows for the savings chart: items that save CO2e, largest first, with bar widths relative to the largest. */
export function chartRows(items, picks) {
  const rows = items.filter((i) => i.co2e_kg_year > 0).sort((a, b) => b.co2e_kg_year - a.co2e_kg_year);
  const max = rows.length ? rows[0].co2e_kg_year : 1;
  return rows.map((i) => ({
    id: i.id,
    title: i.title,
    category: i.category,
    kg: i.co2e_kg_year,
    widthPercent: Math.max(MIN_BAR_PERCENT, (i.co2e_kg_year / max) * 100),
    picked: picks.has(i.id),
  }));
}
