// SPDX-License-Identifier: GPL-3.0-or-later
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, readFile, rm, rename, symlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { seal, check, loadManifest, deploymentOrigin, verifyRemote, marker } from "./release-guard.mjs";

const commit = "a".repeat(40);
const asset = "assets/site style.css";
async function fixture(t) {
  const d = await mkdtemp(path.join(tmpdir(), "pages-release-test-"));
  t.after(() => rm(d, { recursive: true, force: true }));
  const root = path.join(d, "site"), manifestFile = path.join(d, "manifest.json");
  await mkdir(path.join(root, "assets"), { recursive: true });
  await writeFile(path.join(root, "index.html"), "<html>Test</html>\n");
  await writeFile(path.join(root, asset), "body { color: black; }\n");
  return { d, root, manifestFile };
}
test("seal deterministic tree, marker and check", async t => {
  const {root, manifestFile} = await fixture(t);
  const m = await seal(root, manifestFile, commit);
  assert.deepEqual(await check(root, manifestFile, commit), m);
  assert.equal(m.files.length, 2);
  assert.equal(m.files[0].path, asset);
  assert.equal((await loadManifest(manifestFile, commit)).tree, m.tree);
});
test("reject changed assets, additions, removals and changed marker", async t => {
  const {root, manifestFile} = await fixture(t);
  await seal(root, manifestFile, commit);
  const file = path.join(root, asset), body = await readFile(file);
  await writeFile(file, "changed");
  await assert.rejects(check(root, manifestFile, commit), /changed after sealing/);
  await writeFile(file, body);
  await writeFile(path.join(root, "unexpected.html"), "unexpected");
  await assert.rejects(check(root, manifestFile, commit), /changed after sealing/);
  await rm(path.join(root, "unexpected.html"));
  await rename(file, file + ".old");
  await assert.rejects(check(root, manifestFile, commit), /changed after sealing/);
  await rename(file + ".old", file);
  await writeFile(path.join(root, marker), "{}");
  await assert.rejects(check(root, manifestFile, commit), /marker changed/);
});
test("reject symlink and hidden source paths", async t => {
  const {d, root, manifestFile} = await fixture(t);
  await symlink(path.join(root, "index.html"), path.join(root, "alias.html"));
  await assert.rejects(seal(root, manifestFile, commit), /Nonregular artifact/);
  await rm(path.join(root, "alias.html"));
  await writeFile(path.join(root, ".env"), "synthetic");
  await assert.rejects(seal(root, manifestFile, commit));
  await rm(path.join(root, ".env"));
  const alias = path.join(d, "alias");
  await symlink(root, alias);
  await assert.rejects(seal(alias, manifestFile, commit), /symlinked path/);
});
test("allow public well-known namespace but no hidden descendants", async t => {
  const {root, manifestFile} = await fixture(t);
  const directory = path.join(root, ".well-known");
  await mkdir(directory);
  await writeFile(path.join(directory, "security.txt"), "synthetic contact");
  await writeFile(path.join(directory, ".env"), "synthetic secret");
  await assert.rejects(seal(root, manifestFile, commit));
  await rm(path.join(directory, ".env"));
  const manifest = await seal(root, manifestFile, commit);
  assert.ok(manifest.files.some(f => f.path === ".well-known/security.txt"));
  await check(root, manifestFile, commit);
});
test("manifest outside site, preserve existing file and marker", async t => {
  const {root, manifestFile} = await fixture(t);
  await assert.rejects(seal(root, path.join(root, "manifest.json"), commit), /outside artifact/);
  await writeFile(manifestFile, "original");
  await assert.rejects(seal(root, manifestFile, commit), /EEXIST/);
  assert.equal(await readFile(manifestFile, "utf8"), "original");
  await assert.rejects(readFile(path.join(root, marker)), /ENOENT/);
  await writeFile(path.join(root, marker), "existing marker");
  await assert.rejects(seal(root, manifestFile, commit), /EEXIST/);
  assert.equal(await readFile(path.join(root, marker), "utf8"), "existing marker");
});
test("reject wrong commit and edited manifest digest", async t => {
  const {root, manifestFile} = await fixture(t);
  const m = await seal(root, manifestFile, commit);
  await assert.rejects(check(root, manifestFile, "b".repeat(40)), /Unexpected release commit/);
  m.files[0].sha256 = "c".repeat(64);
  await writeFile(manifestFile, JSON.stringify(m));
  await assert.rejects(check(root, manifestFile, commit), /Manifest digest mismatch/);
});
test("strict immutable preview and explicit production origins", () => {
  assert.equal(deploymentOrigin("https://abcd1234.sample-site.pages.dev/", "sample-site"), "https://abcd1234.sample-site.pages.dev");
  assert.equal(deploymentOrigin("https://www.example.invalid/", "sample-site", "www.example.invalid"), "https://www.example.invalid");
  for (const url of ["https://release-preview.sample-site.pages.dev/", "https://sample-site.pages.dev/", "http://abcd1234.sample-site.pages.dev/", "https://abcd1234.other.pages.dev/", "https://abcd1234.sample-site.pages.dev.evil.invalid/", "https://user@abcd1234.sample-site.pages.dev/", "https://abcd1234.sample-site.pages.dev/path", "https://abcd1234.sample-site.pages.dev/?x=1"])
    assert.throws(() => deploymentOrigin(url, "sample-site"));
  assert.throws(() => deploymentOrigin("https://www.example.invalid/", "sample-site", "other.example.invalid"));
});
test("remote waits for expected release and checks exact asset bytes", async t => {
  const {root, manifestFile} = await fixture(t);
  const manifest = await seal(root, manifestFile, commit);
  const expected = await readFile(path.join(root, marker));
  let calls = 0, waited = 0;
  const transport = async (url, options) => {
    assert.equal(options.redirect, "error");
    assert.equal(options.headers["Cache-Control"], "no-cache");
    calls++;
    if (url.endsWith(marker)) return calls === 1 ? new Response("old release") : new Response(expected);
    assert.ok(url.endsWith("assets/site%20style.css"));
    return new Response(await readFile(path.join(root, asset)));
  };
  const result = await verifyRemote({url: "https://abcd1234.sample-site.pages.dev/", project:"sample-site", manifest, assets:[asset], transport, attempts:2, wait: async () => waited++});
  assert.equal(result.verifiedAssets, 1);
  assert.equal(calls, 3);
  assert.equal(waited, 1);
});
test("remote fails closed on stale deployment, corruption or no assets", async t => {
  const {root, manifestFile} = await fixture(t);
  const manifest = await seal(root, manifestFile, commit);
  const options = {url:"https://abcd1234.sample-site.pages.dev/", project:"sample-site", manifest, assets:[asset], attempts:1};
  await assert.rejects(verifyRemote({...options, transport: async () => new Response("stale")}), /not ready/);
  const expected = await readFile(path.join(root, marker));
  await assert.rejects(verifyRemote({...options, transport: async url => new Response(url.endsWith(marker) ? expected : "different")}), /mismatch/);
  await assert.rejects(verifyRemote({...options, assets:[], transport: async () => {throw Error("must not fetch");}}), /at least one/);
  await assert.rejects(verifyRemote({...options, assets:["../secrets"], transport: async () => {throw Error("must not fetch");}}));
});
