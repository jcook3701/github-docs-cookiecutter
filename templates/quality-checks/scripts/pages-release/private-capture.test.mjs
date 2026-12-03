// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
import test from "node:test";
import {mkdtemp,realpath,rm,writeFile,readFile,symlink} from "node:fs/promises";
import {tmpdir} from "node:os";
import {crc32,deflateSync} from "node:zlib";
import path from "node:path";
import {captureScope,expectedImages,inspectPng,createCapture,verifyCapture} from "./private-capture.mjs";
import {verifyLocalSite} from "./verify-local-site.mjs";

const visual={routes:[{path:"/",selectors:[]},{path:"/docs/start/",selectors:[]}],
  viewports:[{width:390,height:800}]};
const commit="a".repeat(40),sourceTree="b".repeat(40),artifactTree="c".repeat(64);
const ids={commit,sourceTree,artifactTree};
function chunk(type,data){
  const out=Buffer.alloc(data.length+12);
  out.writeUInt32BE(data.length);out.write(type,4,"ascii");data.copy(out,8);
  out.writeUInt32BE(crc32(out.subarray(4,-4)),out.length-4);
  return out;
}
function png(width=390,height=800){
  const header=Buffer.alloc(13);
  header.writeUInt32BE(width);header.writeUInt32BE(height,4);
  header[8]=8;header[9]=2;
  return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),
    chunk("IHDR",header),chunk("IDAT",deflateSync(Buffer.alloc((width*3+1)*height))),
    chunk("IEND",Buffer.alloc(0))]);
}
async function fixture(t){
  const root=await realpath(await mkdtemp(path.join(tmpdir(),"private-capture-")));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const directory=path.join(root,"images"),options={directory,visual,...ids};
  return {root,options,capture:await createCapture(options)};
}
async function collect(capture){
  for(const route of visual.routes)await capture.capture({
    evaluate:async()=>900,
    screenshot:async({fullPage})=>png(390,fullPage?900:800),
  },route,visual.viewports[0]);
}
test("private capture must be explicit",()=>{
  assert.equal(captureScope({}),false);
  assert.equal(captureScope({SITE_CAPTURE_SCREENSHOTS:"false"}),false);
  assert.throws(()=>captureScope({SITE_CAPTURE_SCREENSHOTS:"true"}),/private/);
  assert.equal(captureScope({SITE_CAPTURE_SCREENSHOTS:"true",SITE_PRIVATE_REPOSITORY:"true"}),true);
});
test("configured nested routes have unique names",()=>{
  const images=expectedImages(visual);
  assert.equal(images.length,4);
  assert.equal(new Set(images.map(i=>i.name)).size,4);
  assert.equal(images[2].route,"/docs/start/");
  assert.throws(()=>expectedImages({...visual,routes:[{path:"/../",selectors:[]}]}));
});
test("PNG dimensions, integrity and framing are checked",()=>{
  const image=expectedImages(visual)[0];
  assert.equal(inspectPng(png(),image).width,390);
  assert.throws(()=>inspectPng(png(391),image),/width/);
  assert.throws(()=>inspectPng(png(390,801),image),/height/);
  const corrupt=png();corrupt[45]^=1;
  assert.throws(()=>inspectPng(corrupt,image),/CRC/);
  assert.throws(()=>inspectPng(png().subarray(0,-12),image),/end/);
});
test("complete capture and independent verification",async t=>{
  const {options,capture}=await fixture(t);
  await collect(capture);
  const manifest=await capture.finish();
  assert.equal(manifest.images.length,4);
  assert.deepEqual(await verifyCapture(options),manifest);
  await assert.rejects(verifyCapture({...options,sourceTree:"d".repeat(40)}),/manifest mismatch/);
  await writeFile(path.join(options.directory,manifest.images[0].name),png(390,801));
  await assert.rejects(verifyCapture(options));
});
test("incomplete captures and extra files are refused",async t=>{
  const {options,capture}=await fixture(t);
  await assert.rejects(capture.finish(),/Incomplete/);
  await collect(capture);
  await writeFile(path.join(options.directory,"private.txt"),"synthetic");
  await assert.rejects(capture.finish(),/Incomplete/);
});
test("symlinks are refused by independent verifier",async t=>{
  const {root,options,capture}=await fixture(t);
  await collect(capture);const manifest=await capture.finish();
  const target=path.join(options.directory,manifest.images[0].name);
  const outside=path.join(root,"outside.png");
  await writeFile(outside,await readFile(target));
  await rm(target);await symlink(outside,target);
  await assert.rejects(verifyCapture(options),/Invalid image/);
});
test("capture refuses excessive page height before screenshot",async t=>{
  const {capture}=await fixture(t);
  await assert.rejects(capture.capture({
    evaluate:async()=>16001,screenshot:async()=>{throw Error("unexpected screenshot");},
  },visual.routes[0],visual.viewports[0]),/height bound/);
});
test("capture failure does not produce accepted evidence",async t=>{
  const {root}=await fixture(t);
  const {mkdir}=await import("node:fs/promises");
  const site=path.join(root,"site"),evidence=path.join(root,"evidence");
  await mkdir(site);
  await writeFile(path.join(site,"index.html"),"<main><h1>Fixture</h1></main>");
  await assert.rejects(verifyLocalSite({
    root:site,evidence,commit,config:{canonicalOrigin:"https://example.invalid",base:"/project",visual},
    captureOptions:{privateRepository:true,directory:path.join(root,"incomplete"),sourceTree},
    quality:async()=>({links:{errors:[],checked:0},accessibility:[{violations:[]}]}),
  }),/Incomplete/);
  await assert.rejects(readFile(path.join(evidence,"verified.json")),/ENOENT/);
});
