/** Builds the DOM for a plan. Pure output: every handler is passed in, nothing is read from globals. */

import { h } from "./dom.js";
import {
  CATEGORIES, EFFORT_LABELS, FILTERS, airSummaryText, chartRows, filterItems, formatNumber, summarize,
} from "./plan.js";

const DEMO_NOTICE = "Demo mode: no API key is set on the server, so this is the built-in example plan, not one made for you.";
const FOOTNOTE = "Sizes are estimates built from typical emission factors and the assumption shown on each card. "
  + "They are not measurements of your home or live air quality. For symptoms or health questions, talk to a clinician.";

function bannerLabel({ profile, example, demoNotice }) {
  if (demoNotice) return "Demo plan, not tailored to your answers";
  return example ? "Example plan, press Build to make yours" : `Plan for ${profile.loc || "you"}`;
}

function banner(state) {
  const { plan, example } = state;
  const label = bannerLabel(state);
  return h("section", { class: "banner", "aria-labelledby": "plan-headline" },
    h("div", { class: "tags" }, h("span", { class: example ? "tag ex" : "tag", text: label })),
    h("h2", { id: "plan-headline", text: plan.headline || "Your plan" }),
    plan.context.length ? h("ul", { class: "ctx" }, plan.context.map((line) => h("li", { text: line }))) : null);
}

function totals(state) {
  const s = summarize(state.plan.items, state.picks);
  const tile = (tone, value, caption) =>
    h("div", { class: `stat ${tone}` }, h("b", { text: value }), h("small", { text: caption }));
  return h("div", { class: "tally", role: "group", "aria-label": "Totals for the actions in your plan" },
    tile("mint", formatNumber(s.kg), "kg CO₂e saved a year by your picks"),
    tile("sky", formatNumber(s.km), "km of petrol driving avoided, same CO₂e"),
    tile("sun", `${s.count} / ${s.total}`, airSummaryText(s.airCount)));
}

function chart(state) {
  const rows = chartRows(state.plan.items, state.picks);
  if (!rows.length) return null;
  const bar = (row) => {
    const fill = h("div", { class: `fill cat-${row.category}`, "aria-hidden": "true" });
    fill.style.width = `${row.widthPercent}%`;
    return h("li", { class: row.picked ? "bar on" : "bar" },
      h("span", { class: "nm", text: row.title }),
      h("div", { class: "track" }, fill),
      h("span", { class: "v" }, formatNumber(row.kg), h("span", { class: "sr-only", text: row.picked ? " kg, in your plan" : " kg, not in your plan" })));
  };
  return h("section", { class: "chart", "aria-labelledby": "chart-title" },
    h("h3", { id: "chart-title", text: "Where the savings come from" }),
    h("ul", { class: "bars" }, rows.map(bar)),
    h("p", { class: "legend-note", text: "kg CO₂e a year. Filled bars are in your plan, dashed ones are not yet." }));
}

function filters(state, actions) {
  return h("div", { class: "tabs", role: "group", "aria-label": "Show actions" },
    FILTERS.map(([key, label]) => h("button", {
      class: "tab", type: "button", text: label, "aria-pressed": String(state.tab === key),
      "data-key": `tab:${key}`, onclick: () => actions.onFilter(key),
    })));
}

function card(item, picked, actions) {
  const chips = [
    item.co2e_kg_year > 0 ? h("span", { class: "chip", text: `≈ ${formatNumber(item.co2e_kg_year)} kg CO₂e / yr` }) : null,
    item.air ? h("span", { class: "chip alt", text: item.air }) : null,
  ];
  return h("article", { class: `card ${item.category}` },
    h("div", { class: "top" }, h("span", { text: CATEGORIES[item.category] }), h("span", { text: item.when })),
    h("div", { class: "body" },
      h("h3", { text: item.title }),
      item.steps.length ? h("ol", { class: "steps" }, item.steps.map((step) => h("li", { text: step }))) : null,
      h("div", { class: "impact" },
        h("h4", { text: "Direct impact" }),
        h("dl", null,
          h("div", null, h("dt", { text: "What changes" }), h("dd", { text: item.cause })),
          h("div", null, h("dt", { text: "What it does" }), h("dd", { text: item.effect }))),
        chips.some(Boolean) ? h("div", { class: "chips" }, chips) : null),
      item.assumption ? h("p", { class: "assume", text: `Based on: ${item.assumption}` }) : null),
    h("div", { class: "foot" },
      h("div", { class: "meta" }, h("span", { text: EFFORT_LABELS[item.effort] }), item.cost ? h("span", { text: item.cost }) : null),
      h("button", {
        class: "pick", type: "button", "aria-pressed": String(picked), "data-key": `pick:${item.id}`,
        onclick: () => actions.onPick(item.id),
      }, "Add to my plan", h("span", { class: "sr-only", text: `: ${item.title}` }))));
}

/** The nodes that make up the whole plan view. `actions` = { onPick(id), onFilter(key) }. */
export function renderPlan(state, actions) {
  const visible = filterItems(state.plan.items, state.tab);
  return [
    ...(state.demoNotice ? [noticeView(DEMO_NOTICE, false)] : []),
    banner(state),
    totals(state),
    chart(state),
    filters(state, actions),
    h("div", { class: "cards" }, visible.map((item) => card(item, state.picks.has(item.id), actions))),
    h("p", { class: "fine", text: FOOTNOTE }),
  ];
}

export function loadingView(onStop) {
  return h("div", { class: "status" },
    h("span", { class: "dots", "aria-hidden": "true" }, h("i"), h("i"), h("i")),
    h("strong", { text: "Building your plan…" }),
    h("p", { class: "note", text: "This usually takes 20 to 60 seconds." }),
    h("div", null, h("button", { class: "btn small", type: "button", text: "Stop", onclick: onStop })));
}

/** A message box. Errors are focusable so keyboard and screen-reader users land on them. */
export function noticeView(text, isError) {
  const attrs = isError ? { class: "status err", role: "alert", tabindex: "-1" } : { class: "status", role: "status" };
  return h("div", attrs, h("p", { text }));
}
