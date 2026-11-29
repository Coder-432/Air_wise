/*
 * End-to-end and accessibility checks in a real browser. Needs Playwright and a running server:
 *   python server.py &   (demo mode is fine)
 *   npm install && npx playwright install chromium && npm run e2e
 */
const assert = require("node:assert/strict");
const { chromium } = require("playwright");

const BASE = process.env.AIRWISE_URL || "http://127.0.0.1:8000/";
const WIDTHS = [320, 360, 400, 481, 768, 940, 1280];
const results = [];

async function check(name, fn) {
  try {
    await fn();
    results.push([name, null]);
    console.log(`ok   ${name}`);
  } catch (error) {
    results.push([name, error]);
    console.log(`FAIL ${name}\n     ${String(error.message).split("\n")[0]}`);
  }
}

/** Open the page, collecting console errors (font loading is excluded: it needs the internet). */
async function open(browser, options = {}) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 }, ...options });
  const page = await context.newPage();
  page.problems = [];
  page.on("pageerror", (e) => page.problems.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error" && !/fonts\.g|ERR_TUNNEL|Failed to load resource/.test(m.text() + (m.location().url || ""))) page.problems.push(m.text());
  });
  await page.goto(BASE);
  await page.waitForSelector(".card");
  return page;
}

const cardCount = (page) => page.locator(".card").count();
const statText = (page, i) => page.locator(".stat").nth(i).innerText();

(async () => {
  const browser = await chromium.launch();

  await check("example plan loads with its default picks", async () => {
    const page = await open(browser);
    assert.equal(await cardCount(page), 8);
    assert.equal(await page.locator('.pick[aria-pressed="true"]').count(), 3);
    assert.match(await statText(page, 0), /^490/);
    assert.match(await page.locator(".tag.ex").innerText(), /Example plan/);
    assert.deepEqual(page.problems, []);
  });

  await check("filters and picks keep keyboard focus and update totals", async () => {
    const page = await open(browser);
    await page.focus('.tab[data-key="tab:air"]');
    await page.keyboard.press("Enter");
    assert.equal(await page.evaluate(() => document.activeElement.dataset.key), "tab:air");
    assert.ok((await cardCount(page)) < 8);
    await page.focus(".pick");
    await page.keyboard.press("Space");
    assert.equal(await page.evaluate(() => document.activeElement.dataset.key?.startsWith("pick:")), true);
    await page.waitForFunction(() => document.querySelector("#live").textContent.includes("actions in your plan"));
  });

  await check("empty location shows an inline error, focuses the field and sends nothing", async () => {
    const page = await open(browser);
    let posted = false;
    await page.route("**/api/plan", (route) => { posted = true; route.continue(); });
    await page.fill("#loc", "");
    await page.click("#go");
    assert.equal(await page.locator("#loc-error").isVisible(), true);
    assert.equal(await page.getAttribute("#loc", "aria-invalid"), "true");
    assert.equal(await page.evaluate(() => document.activeElement.id), "loc");
    assert.equal(posted, false);
    await page.fill("#loc", "Oslo");
    assert.equal(await page.locator("#loc-error").isVisible(), false);
  });

  await check("building a plan shows the result, saves it, and Clear removes it", async () => {
    const page = await open(browser);
    const plan = await page.evaluate(() => fetch("/example.json").then((r) => r.json()).then((d) => d.plan));
    await page.route("**/api/plan", (route) => route.fulfill({ json: { plan, demo: false, cached: false } }));
    await page.fill("#loc", "Oslo, Norway");
    await page.click("#go");
    await page.waitForSelector(".tag:not(.ex)");
    assert.match(await page.locator(".tag").innerText(), /Plan for Oslo, Norway/);
    assert.equal(await page.getAttribute("#plan", "aria-busy"), "false");
    assert.equal(await page.locator("#clear").isVisible(), true);
    await page.reload();
    await page.waitForSelector(".card");
    assert.match(await page.locator(".tag").innerText(), /Plan for Oslo, Norway/);
    await page.click("#clear");
    await page.waitForSelector(".tag.ex");
    assert.equal(await page.locator("#clear").isVisible(), false);
    assert.equal(await page.evaluate(() => localStorage.getItem("airwise-v1")), null);
  });

  await check("demo mode builds the example and says so", async () => {
    const page = await open(browser);
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.locator(".status", { hasText: "Demo mode" }).waitFor();
    assert.equal(await page.evaluate(() => document.activeElement.id), "plan");
  });

  await check("a server error is announced and the previous plan stays", async () => {
    const page = await open(browser);
    await page.route("**/api/plan", (route) => route.fulfill({ status: 502, json: { error: "Could not reach the model service." } }));
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.waitForSelector('#plan [role="alert"]');
    assert.match(await page.locator('#plan [role="alert"]').first().innerText(), /Could not reach the model service/);
    assert.equal(await cardCount(page), 8);
    assert.equal(await page.locator("#go").isEnabled(), true);
  });

  await check("Stop cancels a slow request without an error", async () => {
    const page = await open(browser);
    await page.route("**/api/plan", async (route) => { await new Promise((r) => setTimeout(r, 1500)); route.continue().catch(() => {}); });
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.click('button:has-text("Stop")');
    await page.waitForSelector(".card");
    assert.equal(await page.locator('#plan [role="alert"]').count(), 0);
    assert.equal(await page.locator("#go").isEnabled(), true);
  });

  await check("tampered saved data is ignored", async () => {
    const page = await open(browser);
    await page.evaluate(() => localStorage.setItem("airwise-v1", JSON.stringify({ profile: {}, plan: { items: [{ id: 1 }] } })));
    await page.reload();
    await page.waitForSelector(".tag.ex");
    assert.equal(await cardCount(page), 8);
  });

  await check("markup in server text is shown as text", async () => {
    const page = await open(browser);
    const plan = await page.evaluate(() => fetch("/example.json").then((r) => r.json()).then((d) => d.plan));
    plan.headline = '<img src=x onerror="window.__xss=1">';
    plan.items[0].title = "<b>bold?</b>";
    await page.route("**/api/plan", (route) => route.fulfill({ json: { plan, demo: false } }));
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.waitForSelector(".tag:not(.ex)");
    assert.equal(await page.locator("#plan img").count(), 0);
    assert.equal(await page.evaluate(() => window.__xss), undefined);
    assert.match(await page.locator("#plan-headline").innerText(), /<img/);
    assert.equal(await page.locator("#plan .card h3").first().innerText(), "<b>bold?</b>");
  });

  for (const [width, colorScheme] of [[320, "light"], [400, "dark"], [768, "light"], [1280, "dark"]]) {
    await check(`accessibility audit at ${width}px (${colorScheme})`, async () => {
      const page = await open(browser, { viewport: { width, height: 900 }, colorScheme, reducedMotion: "reduce" });
      const report = await page.evaluate(() => {
        const ids = [...document.querySelectorAll("[id]")].map((e) => e.id);
        const nameOf = (e) => (e.getAttribute("aria-label") || e.textContent || e.labels?.[0]?.textContent || "").trim();
        const interactive = [...document.querySelectorAll("button, input, select, textarea, a[href]")];
        const levels = [...document.querySelectorAll("h1,h2,h3,h4")].map((h) => Number(h.tagName[1]));
        return {
          duplicateIds: ids.filter((id, i) => ids.indexOf(id) !== i),
          unnamed: interactive.filter((e) => !nameOf(e)).map((e) => e.outerHTML.slice(0, 60)),
          headingJumps: levels.filter((l, i) => i > 0 && l - levels[i - 1] > 1),
          h1: document.querySelectorAll("h1").length,
          mains: document.querySelectorAll("main").length,
          lang: document.documentElement.lang,
          small: interactive.filter((e) => e.type !== "checkbox" && !e.matches(".skip") && e.getBoundingClientRect().height > 0 && e.getBoundingClientRect().height < 44)
            .map((e) => `${e.id || e.className}:${Math.round(e.getBoundingClientRect().height)}`),
          sideways: document.documentElement.scrollWidth > innerWidth,
        };
      });
      assert.deepEqual(report, { duplicateIds: [], unnamed: [], headingJumps: [], h1: 1, mains: 1, lang: "en", small: [], sideways: false });
      // Every tab stop must show a visible focus indicator.
      await page.keyboard.press("Tab");
      let stops = 0;
      for (; stops < 120; stops++) {
        const stop = await page.evaluate(() => {
          const e = document.activeElement;
          if (!e || e === document.body) return null;
          const target = e.matches('input[type="checkbox"]') ? e.nextElementSibling : e;
          const cs = getComputedStyle(target);
          return { name: e.id || e.className, ring: cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0 };
        });
        if (!stop) break;
        assert.equal(stop.ring, true, `no focus ring on ${stop.name}`);
        await page.keyboard.press("Tab");
      }
      assert.ok(stops > 20, `only ${stops} tab stops`);
      assert.deepEqual(page.problems, []);
    });
  }

  await check("no dropdown text is cut off and nothing scrolls sideways at 7 widths", async () => {
    const bad = [];
    for (const width of WIDTHS) {
      const page = await open(browser, { viewport: { width, height: 900 } });
      const report = await page.evaluate(() => {
        const ctx = document.createElement("canvas").getContext("2d");
        const cut = [];
        for (const select of document.querySelectorAll("select")) {
          const cs = getComputedStyle(select);
          ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
          const room = select.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 22;
          for (const o of select.options) if (ctx.measureText(o.text).width > room) cut.push(`${select.id}: ${o.text}`);
        }
        return { cut, sideways: document.documentElement.scrollWidth > innerWidth };
      });
      if (report.cut.length || report.sideways) bad.push({ width, ...report });
      await page.context().close();
    }
    assert.deepEqual(bad, []);
  });

  await check("a failed build after a failed example load shows the error and no script error", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/example.json", (route) => route.abort());
    await page.route("**/api/plan", (route) => route.fulfill({ status: 500, contentType: "application/json", body: '{"error":"boom"}' }));
    await page.goto(BASE);
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.locator("#plan [role='alert']", { hasText: "boom" }).waitFor();
    assert.equal(await page.locator("#go").isEnabled(), true);
    assert.deepEqual(errors, []);
    await context.close();
  });

  const example = JSON.parse(require("node:fs").readFileSync(require("node:path").join(__dirname, "../public/example.json"), "utf8"));
  const livePlan = (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ plan: example.plan, demo: false, cached: false }) });
  const WELSH = "Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch";

  await check("a saved profile with the wrong shape falls back to the example instead of a blank page", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.addInitScript((plan) => localStorage.setItem("airwise-v1", JSON.stringify({ profile: { flags: 5 }, plan, picks: [] })), example.plan);
    await page.goto(BASE);
    await page.locator("#plan .card").first().waitFor();
    assert.deepEqual(errors, []);
    await context.close();
  });

  await check("a very long place name never causes sideways scrolling at 320px", async () => {
    const context = await browser.newContext({ viewport: { width: 320, height: 700 } });
    const page = await context.newPage();
    await page.route("**/api/plan", livePlan);
    await page.goto(BASE);
    await page.fill("#loc", WELSH);
    await page.click("#go");
    await page.locator("#plan .banner").waitFor();
    await page.locator("#plan .tag", { hasText: WELSH }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth), true);
    await context.close();
  });

  await check("focus lands somewhere sensible after Stop, after an error and after Clear", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    let hang = true;
    await page.route("**/api/plan", (route) => (hang ? new Promise(() => {}) : livePlan(route)));
    await page.goto(BASE);
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.getByRole("button", { name: "Stop" }).click();
    await page.waitForFunction(() => document.activeElement && document.activeElement.id === "go");
    await page.unroute("**/api/plan");
    await page.route("**/api/plan", (route) => route.fulfill({ status: 500, contentType: "application/json", body: '{"error":"boom"}' }));
    await page.click("#go");
    await page.waitForFunction(() => document.activeElement && document.activeElement.getAttribute("role") === "alert");
    await page.unroute("**/api/plan");
    await page.route("**/api/plan", livePlan);
    await page.click("#go");
    await page.locator("#clear").waitFor({ state: "visible" });
    await page.click("#clear");
    await page.waitForFunction(() => document.activeElement && document.activeElement.id === "loc");
    await context.close();
  });

  await check("the demo notice stays after picking an action, and picks are announced", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto(BASE);
    await page.fill("#loc", "Tokyo");
    await page.click("#go");
    await page.locator(".status", { hasText: "Demo mode" }).waitFor();
    await page.locator(".pick").nth(3).click();
    assert.equal(await page.locator(".status", { hasText: "Demo mode" }).count(), 1);
    await page.waitForFunction(() => /Added to your plan/.test(document.querySelector("#live").textContent));
    await page.locator(".tab").nth(1).click();
    await page.waitForFunction(() => /^Showing \d+ actions/.test(document.querySelector("#live").textContent));
    await context.close();
  });

  await check("the strict CSP is never violated and every response carries it", async () => {
    const context = await browser.newContext();
    const page = await context.newPage();
    const missing = [];
    page.on("response", (r) => {
      if (r.url().startsWith(BASE) && !r.headers()["content-security-policy"]) missing.push(r.url());
    });
    await page.addInitScript(() => {
      window.__violations = [];
      document.addEventListener("securitypolicyviolation", (e) => window.__violations.push(`${e.violatedDirective} ${e.blockedURI}`));
    });
    await page.goto(BASE);
    await page.fill("#loc", "Oslo");
    await page.click("#go");
    await page.locator(".status", { hasText: "Demo mode" }).waitFor();
    await page.click(".tab >> nth=1");
    assert.deepEqual(await page.evaluate(() => window.__violations), []);
    assert.deepEqual(missing, []);
    await context.close();
  });

  await browser.close();
  const failed = results.filter(([, error]) => error);
  console.log(`\n${results.length - failed.length}/${results.length} browser checks passed`);
  process.exit(failed.length ? 1 : 0);
})();
