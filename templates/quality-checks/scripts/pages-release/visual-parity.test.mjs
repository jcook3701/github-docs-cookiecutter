// SPDX-License-Identifier: GPL-3.0-or-later
import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, rm, cp } from "node:fs/promises";
import path from "node:path";
import { tmpdir } from "node:os";
import { validateConfig, serveFixture, compareSites } from "./visual-parity.mjs";

const config = { routes: [{path:"/",selectors:["main"]}], viewports:[{width:390,height:800}] };
test("validate bounded, explicit routes and viewport configuration", () => {
  assert.equal(validateConfig(config), config);
  for (const route of ["https://example.invalid/","//example.invalid/","/../secret","/%2e%2e/","/hello?x=1","/hello#x"])
    assert.throws(() => validateConfig({...config,routes:[{path:route,selectors:[]}]}));
  assert.throws(() => validateConfig({...config,viewports:[{width:9999,height:800}]}));
  assert.throws(() => validateConfig({...config,routes:[...config.routes,...config.routes]}));
  assert.throws(() => validateConfig({...config,ignoreChanges:true}));
});
async function pair(t, a, b) {
  const dir = await mkdtemp(path.join(tmpdir(),"visual-fixture-"));
  const roots = ["one","two"].map(x=>path.join(dir,x));
  for (const [i,root] of roots.entries()) {
    await mkdir(root);
    await writeFile(path.join(root,"index.html"),i===0?a:b);
  }
  const local=await serveFixture(roots[0]), remote=await serveFixture(roots[1]);
  t.after(async()=>{await Promise.all([local.close(),remote.close()]);await rm(dir,{recursive:true,force:true});});
  return {local,remote,config,output:path.join(dir,"evidence"),fixtureMode:true};
}
const html = color => '<!doctype html><html><head><title>Fixture</title></head><body><main style="background:'+color+';height:200px"><h1>Fixture</h1></main></body></html>';
test("identical fixture page and region pass",async t=>{
  const result=await compareSites(await pair(t,html("white"),html("white")));
  assert.equal(result.length,2);
  assert.ok(result.every(x=>x.matches&&x.changed===0));
});
test("color change rejected",async t=>{
  await assert.rejects(compareSites(await pair(t,html("white"),html("red"))),/region geometry mismatch|visual mismatch/);
});
test("small localized visual change rejected",async t=>{
  const a=html("white").replace("</main>",'<span style="display:block;width:10px;height:10px;background:black"></span></main>');
  const b=a.replace("background:black","background:red");
  await assert.rejects(compareSites(await pair(t,a,b)),/visual mismatch/);
});
test("missing selected region rejected",async t=>{
  const a=html("white").replaceAll("main","article");
  await assert.rejects(compareSites(await pair(t,a,a)),/Expected exactly one/);
});
test("failed same-origin asset rejected",async t=>{
  const a=html("white").replace("</main>",'<img src="/missing.png"></main>');
  await assert.rejects(compareSites(await pair(t,a,a)),/Page errors or failed first-party resources/);
});
