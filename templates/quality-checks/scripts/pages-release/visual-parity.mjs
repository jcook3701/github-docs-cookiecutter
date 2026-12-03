// SPDX-License-Identifier: GPL-3.0-or-later
// Independent prototype. No upload capability, provider credentials or live changes.
import assert from "node:assert/strict";
import { mkdir, writeFile, readFile, realpath, stat } from "node:fs/promises";
import { createServer } from "node:http";
import path from "node:path";
import { chromium } from "playwright";
import comparator from "./compare-preview-pixels.cjs";
import { deploymentOrigin } from "./release-guard.mjs";

const { comparePixels } = comparator;
const mime = {
  ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".js": "application/javascript", ".mjs": "application/javascript",
  ".json": "application/json", ".svg": "image/svg+xml",
  ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
  ".webp": "image/webp", ".ico": "image/x-icon", ".woff": "font/woff",
  ".woff2": "font/woff2", ".ttf": "font/ttf", ".xml": "application/xml",
};
function routePath(value) {
  assert.equal(typeof value, "string");
  assert.match(value, /^\/(?:[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?\/)*(?:[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)?)?$/);
  return value;
}
export function validateConfig(config) {
  assert.deepEqual(Object.keys(config).sort(), ["routes", "viewports"]);
  assert.ok(Array.isArray(config.routes) && config.routes.length >= 1 && config.routes.length <= 12);
  assert.ok(Array.isArray(config.viewports) && config.viewports.length >= 1 && config.viewports.length <= 5);
  const routes = new Set();
  for (const r of config.routes) {
    assert.deepEqual(Object.keys(r).sort(), ["path", "selectors"]);
    routePath(r.path);
    assert.ok(!routes.has(r.path), "Duplicate route");
    routes.add(r.path);
    assert.ok(Array.isArray(r.selectors) && r.selectors.length <= 5);
    assert.equal(new Set(r.selectors).size, r.selectors.length);
    for (const s of r.selectors) {
      assert.equal(typeof s, "string");
      assert.ok(s.length > 0 && s.length <= 200 && !/[\x00-\x1f]/.test(s));
    }
  }
  const sizes = new Set();
  for (const v of config.viewports) {
    assert.deepEqual(Object.keys(v).sort(), ["height", "width"]);
    assert.ok(Number.isInteger(v.width) && v.width >= 320 && v.width <= 1920);
    assert.ok(Number.isInteger(v.height) && v.height >= 600 && v.height <= 1200);
    assert.ok(!sizes.has(v.width + "x" + v.height), "Duplicate viewport");
    sizes.add(v.width + "x" + v.height);
  }
  return config;
}
export async function serveFixture(directory, base = "") {
  const root = await realpath(directory);
  assert.ok(base === "" || (routePath(base + "/") && !base.endsWith("/")));
  const server = createServer(async (request, response) => {
    try {
      if (!["GET", "HEAD"].includes(request.method)) { response.writeHead(405); response.end(); return; }
      const u = new URL(request.url, "http://127.0.0.1");
      let p = decodeURIComponent(u.pathname);
      if (base && !p.startsWith(base + "/")) { response.writeHead(404); response.end(); return; }
      p = p.slice(base.length);
      const full = path.resolve(root, "." + p);
      assert.ok(full === root || full.startsWith(root + path.sep));
      const file = (await stat(full)).isDirectory() ? path.join(full, "index.html") : full;
      assert.ok((await realpath(file)).startsWith(root + path.sep));
      const bytes = await readFile(file);
      response.writeHead(200, { "Content-Type": mime[path.extname(file).toLowerCase()] || "application/octet-stream",
        "Cache-Control": "no-store", "Content-Length": bytes.length });
      response.end(request.method === "HEAD" ? undefined : bytes);
    } catch { response.writeHead(404); response.end(); }
  });
  await new Promise((resolve, reject) => { server.once("error", reject); server.listen(0, "127.0.0.1", resolve); });
  return { origin: "http://127.0.0.1:" + server.address().port, base,
    close: () => new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve())) };
}
async function snapshot(browser, origin, base, route, viewport, label, output, prefix) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1, reducedMotion: "reduce",
    locale: "en-US", timezoneId: "UTC", colorScheme: "light", serviceWorkers: "block" });
  try {
    const page = await context.newPage();
    const failures = [], external = new Set();
    page.on("pageerror", error => failures.push(error.message));
    page.on("response", response => {
      if (new URL(response.url()).origin === origin && response.status() >= 400)
        failures.push(response.status() + " " + new URL(response.url()).pathname);
    });
    page.on("requestfailed", request => {
      if (new URL(request.url()).origin === origin)
        failures.push(request.failure()?.errorText + " " + new URL(request.url()).pathname);
    });
    // No third-party tracking, credentials, or cross-site network requests.
    await page.route("**/*", route => {
      const u = new URL(route.request().url());
      if (u.origin === origin || ["data:", "blob:"].includes(u.protocol)) return route.continue();
      external.add(u.origin);
      return route.abort();
    });
    const expected = origin + base + route.path;
    const response = await page.goto(expected, { waitUntil: "networkidle", timeout: 25000 });
    assert.equal(response.status(), 200, expected);
    assert.equal(page.url(), expected, "Unexpected navigation or redirect");
    await page.evaluate(() => document.fonts.ready);
    await page.mouse.move(0, 0);
    const images = [];
    const geometry = await page.evaluate(() => {
      const root = document.documentElement;
      return { width: root.clientWidth, scrollWidth: root.scrollWidth, height: root.scrollHeight,
        title: document.title, headings: [...document.querySelectorAll("h1,h2,h3")].map(e => e.textContent.trim()) };
    });
    const capture = async (name, locator) => {
      const png = locator
        ? await locator.screenshot({ animations: "disabled", caret: "hide", timeout: 10000 })
        : await page.screenshot({ animations: "disabled", caret: "hide", timeout: 10000 });
      await writeFile(path.join(output, prefix + "-" + label + "-" + name + ".png"), png, { flag: "wx" });
      images.push({ name, png });
    };
    await capture("top");
    const regions = [];
    for (const [index, selector] of route.selectors.entries()) {
      const locator = page.locator(selector);
      assert.equal(await locator.count(), 1, "Expected exactly one " + selector);
      await locator.waitFor({ state: "visible", timeout: 10000 });
      await locator.scrollIntoViewIfNeeded();
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      regions.push(await locator.evaluate(e => {
        const s = getComputedStyle(e), r = e.getBoundingClientRect();
        return { width: r.width, height: r.height, text: e.textContent.trim(),
          font: s.fontFamily, size: s.fontSize, color: s.color, background: s.backgroundColor };
      }));
      await capture("region-" + index, locator);
    }
    assert.deepEqual(failures, [], "Page errors or failed first-party resources");
    return { geometry, regions, images, external: [...external].sort() };
  } finally { await context.close(); }
}
export async function compareSites({ local, remote, config, output, fixtureMode = false }) {
  validateConfig(config);
  assert.match(local.origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  if (fixtureMode) assert.match(remote.origin, /^http:\/\/127\.0\.0\.1:\d+$/);
  else assert.equal(remote.origin, deploymentOrigin(remote.origin, remote.project, remote.productionHost));
  for (const target of [local, remote]) assert.ok(target.base === "" || (routePath(target.base + "/") && !target.base.endsWith("/")));
  await mkdir(output, { recursive: false, mode: 0o700 });
  const browser = await chromium.launch({chromiumSandbox:true});
  const evidence = [];
  try {
    const comparatorPage = await browser.newPage();
    for (const [r, route] of config.routes.entries()) {
      for (const viewport of config.viewports) {
        const prefix = "route-" + r + "-" + viewport.width + "x" + viewport.height;
        const a = await snapshot(browser, local.origin, local.base, route, viewport, "local", output, prefix);
        const b = await snapshot(browser, remote.origin, remote.base, route, viewport, "remote", output, prefix);
        assert.deepEqual(a.geometry, b.geometry, prefix + " page geometry mismatch");
        assert.deepEqual(a.regions, b.regions, prefix + " region geometry mismatch");
        assert.deepEqual(a.external, b.external, prefix + " external origins mismatch");
        for (let i = 0; i < a.images.length; i++) {
          const diff = await comparePixels(comparatorPage, a.images[i].png, b.images[i].png);
          evidence.push({ route: route.path, viewport, region: a.images[i].name, ...diff });
          assert.ok(diff.matches, prefix + " " + a.images[i].name + " visual mismatch: " + JSON.stringify(diff));
        }
      }
    }
    return evidence;
  } finally {
    await browser.close();
    await writeFile(path.join(output, "comparisons.json"), JSON.stringify(evidence, null, 2) + "\n", { flag: "wx" });
  }
}
