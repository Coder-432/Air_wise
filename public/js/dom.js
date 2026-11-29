/** Tiny DOM helpers. Text always goes in through textContent or text nodes, never as HTML. */

/** First element matching `selector` inside `root`, or null. */
export const qs = (selector, root = document) => root.querySelector(selector);

/**
 * Create an element.
 * props: `class`, `text`, `on<event>` handlers, otherwise attributes (false/null/undefined are skipped,
 * true becomes an empty attribute). Children may be nodes, strings, nested arrays, or falsy (skipped).
 */
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (key === "class") el.className = value;
    else if (key === "text") el.textContent = value;
    else if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (value !== false && value !== null && value !== undefined) el.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return el;
}
