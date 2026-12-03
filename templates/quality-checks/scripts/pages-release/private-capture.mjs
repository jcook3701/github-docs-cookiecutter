// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {lstat,mkdir,readdir,readFile,realpath,writeFile} from "node:fs/promises";
import path from "node:path";
import {crc32} from "node:zlib";
import {pathToFileURL} from "node:url";
import {validateConfig} from "./visual-parity.mjs";

const maxImage=8*1024*1024, maxTotal=64*1024*1024, maxHeight=16000;
const signature=Buffer.from([137,80,78,71,13,10,26,10]);
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");

export function captureScope(env){
  if(env.SITE_CAPTURE_SCREENSHOTS!=="true")return false;
  assert.equal(env.SITE_PRIVATE_REPOSITORY,"true","Capture requires private repository");
  return true;
}
export function expectedImages(visual){
  validateConfig(visual);
  return visual.routes.flatMap((route,index)=>visual.viewports.flatMap(viewport=>
    ["viewport","full"].map(mode=>({
      name:"route-"+index+"-"+viewport.width+"x"+viewport.height+"-"+mode+".png",
      route:route.path,viewport,mode,
    }))));
}
export function inspectPng(bytes,image){
  assert.ok(Buffer.isBuffer(bytes)&&bytes.length>=45&&bytes.length<=maxImage,"PNG size");
  assert.ok(bytes.subarray(0,8).equals(signature),"PNG signature");
  assert.equal(bytes.readUInt32BE(8),13,"PNG header length");
  assert.equal(bytes.toString("ascii",12,16),"IHDR");
  const width=bytes.readUInt32BE(16),height=bytes.readUInt32BE(20);
  assert.equal(width,image.viewport.width,"PNG width");
  assert.ok(height>=image.viewport.height&&height<=maxHeight,"PNG height");
  if(image.mode==="viewport")assert.equal(height,image.viewport.height,"PNG viewport height");
  let offset=8,hasData=false,ended=false;
  while(offset<bytes.length){
    assert.ok(offset+12<=bytes.length,"PNG chunk framing");
    const size=bytes.readUInt32BE(offset),end=offset+12+size;
    assert.ok(end<=bytes.length,"PNG chunk length");
    const type=bytes.toString("ascii",offset+4,offset+8);
    assert.match(type,/^[A-Za-z]{4}$/);
    assert.equal(crc32(bytes.subarray(offset+4,end-4)),bytes.readUInt32BE(end-4),"PNG CRC");
    if(type==="IHDR")assert.equal(offset,8,"Duplicate PNG header");
    if(type==="IDAT")hasData=true;
    if(type==="IEND"){
      assert.ok(size===0&&end===bytes.length&&hasData,"PNG end");
      ended=true;
    }
    offset=end;
  }
  assert.ok(ended,"Missing PNG end");
  return {width,height,bytes:bytes.length,sha256:digest(bytes)};
}
export async function createCapture({directory,visual,commit,sourceTree,artifactTree}){
  assert.match(commit,/^[a-f0-9]{40}$/);
  assert.match(sourceTree,/^[a-f0-9]{40}$/);
  assert.match(artifactTree,/^[a-f0-9]{64}$/);
  directory=path.resolve(directory);
  assert.equal(await realpath(path.dirname(directory)),path.dirname(directory));
  await mkdir(directory,{mode:0o700});
  const expected=expectedImages(visual),images=[];
  let total=0;
  return {
    async capture(page,route,viewport){
      const matched=expected.filter(i=>i.route===route.path&&i.viewport.width===viewport.width&&i.viewport.height===viewport.height);
      assert.equal(matched.length,2);
      const height=await page.evaluate(()=>document.documentElement.scrollHeight);
      assert.ok(height<=maxHeight,"Full page exceeds capture height bound");
      for(const i of matched){
        const png=await page.screenshot({fullPage:i.mode==="full",animations:"disabled",caret:"hide",scale:"css",timeout:10000});
        const info=inspectPng(png,i);
        total+=info.bytes;assert.ok(total<=maxTotal,"Capture byte budget exceeded");
        await writeFile(path.join(directory,i.name),png,{flag:"wx",mode:0o600});
        images.push({...i,...info});
      }
    },
    async finish(){
      const actual=(await readdir(directory)).sort();
      assert.deepEqual(actual,expected.map(i=>i.name).sort(),"Incomplete capture inventory");
      assert.equal(images.length,expected.length);
      for(const i of images){
        const file=path.join(directory,i.name),info=await lstat(file);
        assert.ok(info.isFile()&&!info.isSymbolicLink()&&info.size===i.bytes,"Capture file changed");
        assert.equal(digest(await readFile(file)),i.sha256,"Capture digest changed");
      }
      const manifest={schema:1,commit,sourceTree,artifactTree,totalBytes:total,images:images.sort((a,b)=>a.name.localeCompare(b.name))};
      await writeFile(path.join(directory,"manifest.json"),JSON.stringify(manifest,null,2)+"\n",{flag:"wx",mode:0o600});
      return manifest;
    },
  };
}


export async function verifyCapture({directory,visual,commit,sourceTree,artifactTree}){
  assert.match(commit,/^[a-f0-9]{40}$/);
  assert.match(sourceTree,/^[a-f0-9]{40}$/);
  assert.match(artifactTree,/^[a-f0-9]{64}$/);
  directory=path.resolve(directory);
  assert.equal(await realpath(directory),directory,"Capture directory symlink");
  const expected=expectedImages(visual);
  assert.deepEqual((await readdir(directory)).sort(),
    [...expected.map(i=>i.name),"manifest.json"].sort(),"Capture inventory mismatch");
  const manifestFile=path.join(directory,"manifest.json");
  const manifestInfo=await lstat(manifestFile);
  assert.ok(manifestInfo.isFile()&&manifestInfo.size<=128*1024,"Invalid manifest file");
  const images=[];
  let total=0;
  for(const i of expected){
    const file=path.join(directory,i.name),info=await lstat(file);
    assert.ok(info.isFile()&&!info.isSymbolicLink()&&info.size<=maxImage,"Invalid image file");
    const image=inspectPng(await readFile(file),i);
    total+=image.bytes;
    assert.ok(total<=maxTotal,"Capture byte budget exceeded");
    images.push({...i,...image});
  }
  const manifest={schema:1,commit,sourceTree,artifactTree,totalBytes:total,
    images:images.sort((a,b)=>a.name.localeCompare(b.name))};
  assert.deepEqual(JSON.parse(await readFile(manifestFile,"utf8")),manifest,"Capture manifest mismatch");
  return manifest;
}

async function main(){
  const [directory,config,commit,sourceTree,artifactTree]=process.argv.slice(2);
  assert.ok(directory&&config&&commit&&sourceTree&&artifactTree,
    "Expected directory, route config, commit, source tree and sealed artifact tree");
  const result=await verifyCapture({directory,visual:JSON.parse(await readFile(config,"utf8")),
    commit,sourceTree,artifactTree});
  console.log("PASS: "+result.images.length+" reviewed PNGs, "+result.totalBytes+" bytes");
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)
  main().catch(error=>{console.error(error.message);process.exitCode=1;});
