// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
import test from "node:test";
import {mkdtemp,mkdir,writeFile,readFile,rm,realpath} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {verifyLocalSite} from "./verify-local-site.mjs";
import {verifyCapture} from "./private-capture.mjs";

const commit="a".repeat(40);
async function fixture(t){
  const parent=await realpath(await mkdtemp(path.join(tmpdir(),"site-verify-")));
  t.after(()=>rm(parent,{recursive:true,force:true}));
  const root=path.join(parent,"site");await mkdir(root);
  await writeFile(path.join(root,"index.html"),"<!doctype html><html lang='en'><head><title>Fixture</title></head><body><main><h1>Fixture</h1></main></body></html>");
  return {root,evidence:path.join(parent,"evidence"),commit,config:{canonicalOrigin:"https://example.invalid",base:"",visual:{routes:[{path:"/",selectors:[]}],viewports:[{width:390,height:800}]} }};
}
test("real browser verification creates sealed artifact evidence",async t=>{
  const args=await fixture(t);
  const result=await verifyLocalSite(args);
  assert.equal(result.scans,1);
  assert.equal(JSON.parse(await readFile(path.join(args.evidence,"verified.json"))).tree,result.tree);
});
test("sandboxed browser captures complete project-base viewport and full-page PNGs",async t=>{
  const args=await fixture(t);
  args.config.base="/project";
  const directory=path.join(path.dirname(args.root),"screenshots");
  const sourceTree="b".repeat(40);
  const result=await verifyLocalSite({...args,captureOptions:{
    privateRepository:true,directory,sourceTree,
  }});
  const images=await verifyCapture({directory,visual:args.config.visual,
    commit,sourceTree,artifactTree:result.tree});
  assert.equal(images.images.length,2);
});
test("build files are refused before invoking the browser",async t=>{
  const args=await fixture(t);
  await writeFile(path.join(args.root,"package.json"),"{}");
  await assert.rejects(verifyLocalSite({...args,quality:()=>{throw Error("browser unexpectedly invoked")}}),/Forbidden public/);
});
test("site bytes changed after quality check cannot be verified",async t=>{
  const args=await fixture(t);
  const quality=async()=>{await writeFile(path.join(args.root,"index.html"),"changed");return {links:{errors:[],checked:0},accessibility:[{violations:[]}]};};
  await assert.rejects(verifyLocalSite({...args,quality}));
  await assert.rejects(readFile(path.join(args.evidence,"verified.json")),/ENOENT/);
});
test("non-HTTPS canonical origin and invalid base are refused",async t=>{
  const args=await fixture(t);
  for(const config of [{...args.config,canonicalOrigin:"http://example.invalid"},{...args.config,base:"/../other"}])
    await assert.rejects(verifyLocalSite({...args,config}));
});
