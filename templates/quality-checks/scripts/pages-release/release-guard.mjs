// SPDX-License-Identifier: GPL-3.0-or-later
// Independent prototype: static artifacts only; no credentials or upload capability.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { lstat, readdir, readFile, realpath, writeFile, unlink } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { setTimeout as delay } from "node:timers/promises";

export const marker = "deployment-release.json";
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const commitPattern = /^[a-f0-9]{40}$/;
const hashPattern = /^[a-f0-9]{64}$/;
const canonical = (value) => JSON.stringify(value);
const MAX_BYTES = 25 * 1024 * 1024; // Internal conservative bound, not a provider guarantee.
const MAX_FILES = 20000;
function validPath(relative) {
  // Allow the public standards namespace .well-known at the root only.
  // Reject other hidden components and ambiguous URL paths.
  assert.ok(typeof relative === "string" && relative.length > 0);
  assert.ok(!relative.includes("\\") && !/[\x00-\x1f\x7f?#%]/u.test(relative));
  assert.ok(relative.split("/").every((part, index) => part && (!part.startsWith(".") || (index === 0 && part === ".well-known"))), relative);
  assert.ok(!relative.startsWith("/"), relative);
}
function encodePath(relative) {
  validPath(relative);
  return relative.split("/").map(encodeURIComponent).join("/");
}
async function rootDirectory(root) {
  const absolute = path.resolve(root);
  assert.equal(await realpath(absolute), absolute, "Artifact root has a symlinked path");
  assert.ok((await lstat(absolute)).isDirectory(), "Expected artifact directory");
  return absolute;
}
async function enumerate(root) {
  const files = [];
  async function walk(directory, prefix = "") {
    for (const name of (await readdir(directory)).sort()) {
      const relative = prefix + name;
      if (relative === marker) continue;
      validPath(relative);
      const absolute = path.join(directory, name);
      const info = await lstat(absolute);
      if (info.isDirectory()) await walk(absolute, relative + "/");
      else {
        assert.ok(info.isFile() && !info.isSymbolicLink(), "Nonregular artifact: " + relative);
        assert.ok(info.size <= MAX_BYTES, "Oversize artifact: " + relative);
        const body = await readFile(absolute);
        assert.equal(body.length, info.size, "File changed during hashing");
        files.push({ path: relative, bytes: body.length, sha256: sha(body) });
        assert.ok(files.length <= MAX_FILES, "Artifact file limit exceeded");
      }
    }
  }
  await walk(root);
  files.sort((a, b) => a.path < b.path ? -1 : a.path > b.path ? 1 : 0);
  assert.ok(files.some((f) => f.path === "index.html" && f.bytes > 0), "Missing root index");
  return files;
}
function checkedManifest(manifest) {
  assert.deepEqual(Object.keys(manifest).sort(), ["commit", "files", "schema", "tree"]);
  assert.equal(manifest.schema, 1);
  assert.match(manifest.commit, commitPattern);
  assert.match(manifest.tree, hashPattern);
  assert.ok(Array.isArray(manifest.files) && manifest.files.length <= MAX_FILES);
  let previous = "";
  for (const f of manifest.files) {
    assert.deepEqual(Object.keys(f).sort(), ["bytes", "path", "sha256"]);
    validPath(f.path);
    assert.notEqual(f.path, marker);
    assert.ok(f.path > previous, "Manifest paths must be unique and sorted");
    assert.ok(Number.isSafeInteger(f.bytes) && f.bytes >= 0 && f.bytes <= MAX_BYTES);
    assert.match(f.sha256, hashPattern);
    previous = f.path;
  }
  assert.ok(manifest.files.some((f) => f.path === "index.html" && f.bytes > 0));
  assert.equal(manifest.tree, sha(canonical(manifest.files)), "Manifest digest mismatch");
  return manifest;
}
const release = (m) => ({ schema: 1, commit: m.commit, tree: m.tree });
async function externalManifestPath(root, file) {
  const absolute = path.resolve(file);
  const parent = await realpath(path.dirname(absolute));
  assert.equal(parent, path.dirname(absolute), "Manifest parent symlink");
  assert.ok(absolute !== root && !absolute.startsWith(root + path.sep), "Manifest must be outside artifact");
  return absolute;
}
export async function seal(root, manifestFile, commit) {
  assert.match(commit, commitPattern);
  root = await rootDirectory(root);
  manifestFile = await externalManifestPath(root, manifestFile);
  const files = await enumerate(root);
  const manifest = { schema: 1, commit, tree: sha(canonical(files)), files };
  const releaseFile = path.join(root, marker);
  await writeFile(releaseFile, canonical(release(manifest)) + "\n", { flag: "wx" });
  try {
    await writeFile(manifestFile, canonical(manifest) + "\n", { flag: "wx" });
  } catch (error) {
    await unlink(releaseFile);
    throw error;
  }
  return manifest;
}
export async function loadManifest(file, commit) {
  assert.match(commit, commitPattern);
  assert.ok((await lstat(file)).isFile(), "Manifest must be a regular file");
  const manifest = checkedManifest(JSON.parse(await readFile(file, "utf8")));
  assert.equal(manifest.commit, commit, "Unexpected release commit");
  return manifest;
}
export async function check(root, manifestFile, commit) {
  root = await rootDirectory(root);
  manifestFile = await externalManifestPath(root, manifestFile);
  const manifest = await loadManifest(manifestFile, commit);
  assert.deepEqual(await enumerate(root), manifest.files, "Upload directory changed after sealing");
  const releaseFile = path.join(root, marker);
  assert.ok((await lstat(releaseFile)).isFile(), "Release marker must be a regular file");
  assert.equal(await readFile(releaseFile, "utf8"), canonical(release(manifest)) + "\n", "Release marker changed");
  return manifest;
}
export function deploymentOrigin(url, project, productionHost) {
  assert.match(project, /^[a-z0-9](?:[a-z0-9-]{0,56}[a-z0-9])?$/);
  const parsed = new URL(url);
  assert.equal(parsed.protocol, "https:");
  assert.equal(parsed.pathname, "/");
  assert.ok(!parsed.username && !parsed.password && !parsed.port && !parsed.search && !parsed.hash);
  // Explicit production host only; immutable preview hostname, never mutable branch alias.
  if (productionHost) {
    assert.match(productionHost, /^(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9-]+$/);
    assert.equal(parsed.hostname, productionHost);
  } else {
    assert.ok(new RegExp("^[a-f0-9]{8,32}\\." + project + "\\.pages\\.dev$").test(parsed.hostname), "Not an immutable Pages preview");
  }
  return parsed.origin;
}
export async function verifyRemote({url, project, productionHost, manifest, assets,
                                    transport = fetch, attempts = 12, wait = delay}) {
  manifest = checkedManifest(manifest);
  const origin = deploymentOrigin(url, project, productionHost);
  assert.ok(Array.isArray(assets) && assets.length > 0, "Select at least one static asset for verification");
  assert.equal(new Set(assets).size, assets.length, "Duplicate assets");
  const expected = assets.map((relative) => {
    validPath(relative);
    const f = manifest.files.find((x) => x.path === relative);
    assert.ok(f && /\.(?:css|js|mjs|woff2?|png|svg|webp|jpe?g|avif)$/i.test(relative), "Expected a manifest-listed static asset: " + relative);
    return f;
  });
  assert.ok(Number.isInteger(attempts) && attempts >= 1 && attempts <= 12);
  const request = (relative) => transport(origin + "/" + encodePath(relative), {
    redirect: "error", signal: AbortSignal.timeout(10000), headers: { "Cache-Control": "no-cache" },
  });
  let ready = false;
  for (let i = 0; i < attempts; i++) {
    try {
      const response = await request(marker);
      if (response.status === 200) {
        const body = await response.text();
        ready = body === canonical(release(manifest)) + "\n";
      }
    } catch { ready = false; }
    if (ready) break;
    if (i + 1 < attempts) await wait(5000);
  }
  assert.ok(ready, "Expected immutable release marker not ready");
  for (const f of expected) {
    const response = await request(f.path);
    assert.equal(response.status, 200, f.path);
    const body = Buffer.from(await response.arrayBuffer());
    assert.equal(body.length, f.bytes, f.path + " size mismatch");
    assert.equal(sha(body), f.sha256, f.path + " hash mismatch");
  }
  return { commit: manifest.commit, tree: manifest.tree, verifiedAssets: expected.length };
}
async function main() {
  const [command, root, file, commit, ...extra] = process.argv.slice(2);
  if (command === "seal" && extra.length === 0) console.log(canonical(release(await seal(root, file, commit))));
  else if (command === "check" && extra.length === 0) console.log(canonical(release(await check(root, file, commit))));
  else if (command === "remote" && extra.length >= 4) {
    const [url, project, host, ...assets] = extra;
    const manifest = await check(root, file, commit);
    console.log(canonical(await verifyRemote({url, project, productionHost: host === "-" ? undefined : host, manifest, assets})));
  } else throw new Error("Usage: release-guard.mjs seal|check DIRECTORY MANIFEST COMMIT; remote DIRECTORY MANIFEST COMMIT URL PROJECT HOST_OR_DASH ASSET...");
}
if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  main().catch((error) => { console.error(error.message); process.exitCode = 1; });
}
