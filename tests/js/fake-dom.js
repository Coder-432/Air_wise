/** A very small DOM, just enough to run the render code under node:test without a browser. */

class FakeText {
  nodeType = 3;
  constructor(data) { this.data = data; }
  get textContent() { return this.data; }
}

export class FakeElement {
  nodeType = 1;
  constructor(tag) {
    this.tagName = tag.toUpperCase();
    this.attributes = {};
    this.children = [];
    this.listeners = {};
    this.style = {};
  }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] ?? null; }
  set className(value) { this.attributes.class = value; }
  get className() { return this.attributes.class ?? ""; }
  set textContent(value) { this.children = [new FakeText(String(value))]; }
  get textContent() { return this.children.map((c) => c.textContent).join(""); }
  append(...nodes) { this.children.push(...nodes); }
  addEventListener(type, fn) { (this.listeners[type] ??= []).push(fn); }
  click() { for (const fn of this.listeners.click ?? []) fn(); }
  findAll(match, out = []) {
    for (const child of this.children) {
      if (child.nodeType !== 1) continue;
      if (match(child)) out.push(child);
      child.findAll(match, out);
    }
    return out;
  }
  hasClass(name) { return this.className.split(" ").includes(name); }
}

globalThis.document = {
  createElement: (tag) => new FakeElement(tag),
  createTextNode: (text) => new FakeText(text),
};

/** Wrap rendered nodes in one root so they can be searched together. */
export function mount(nodes) {
  const root = new FakeElement("div");
  root.append(...nodes);
  return root;
}
