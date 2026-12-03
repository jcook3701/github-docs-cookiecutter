// SPDX-License-Identifier: GPL-3.0-or-later
import test from "node:test";
import assert from "node:assert/strict";
import {mkdtemp,mkdir,writeFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {chromium} from "playwright";
import {inspectLinks,inspectAccessibility} from "./site-quality.mjs";
const origin="https://example.invalid";
async function fixture(t,body){
 const root=await mkdtemp(path.join(tmpdir(),"quality-fixture-"));
 t.after(()=>rm(root,{recursive:true,force:true}));
 await mkdir(path.join(root,"docs"));
 await writeFile(path.join(root,"docs/index.html"),'<!doctype html><html lang="en"><title>Docs</title><main><h1 id="start">Docs</h1></main></html>');
 await writeFile(path.join(root,"index.html"),'<!doctype html><html lang="en"><title>Home</title><main><h1>Home</h1>'+body+'</main></html>');
 const browser=await chromium.launch({chromiumSandbox:true});t.after(()=>browser.close());
 return {root,canonicalOrigin:origin,browser};
}
test("internal relative, absolute and anchored routes resolve without external requests",async t=>{
 const f=await fixture(t,'<a href="/docs/#start">Docs</a><a href="https://example.invalid/docs">Absolute</a><a href="https://other.invalid/">Other</a>');
 const result=await inspectLinks(f);
 assert.equal(result.pages,2);assert.equal(result.checked,3);assert.deepEqual(result.errors,[]);
 assert.deepEqual(result.externalOrigins,["https://other.invalid"]);
});
test("missing file and missing anchor fail",async t=>{
 const f=await fixture(t,'<a href="/missing">Missing</a><a href="/docs/#missing">Missing anchor</a>');
 const result=await inspectLinks(f);
 assert.deepEqual(result.errors.map(e=>e.reason),["Missing internal target","Missing anchor"]);
});
test("project subpath preserved",async t=>{
 const f=await fixture(t,'<a href="/project/docs/#start">Docs</a><a href="/docs/">Wrong prefix</a>');
 const result=await inspectLinks({...f,base:"/project"});
 assert.equal(result.errors.length,1);
});
test("automated accessibility scan catches missing accessible button name",async t=>{
 const f=await fixture(t,'<button></button>');
 const results=await inspectAccessibility({...f,visual:{routes:[{path:"/",selectors:[]}],viewports:[{width:390,height:800}]}});
 assert.ok(results[0].violations.some(v=>v.id==="button-name"));
});
test("accessible fixture passes selected WCAG automated checks",async t=>{
 const f=await fixture(t,'<button>Continue</button>');
 const results=await inspectAccessibility({...f,visual:{routes:[{path:"/",selectors:[]}],viewports:[{width:390,height:800}]}});
 assert.deepEqual(results[0].violations,[]);
});
