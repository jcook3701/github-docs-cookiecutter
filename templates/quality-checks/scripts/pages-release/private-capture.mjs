// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {lstat,mkdir,readdir,readFile,realpath,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {validateConfig} from "./visual-parity.mjs";
import {capturePng,inspectPng,maxImage} from "./capture-image.mjs";
export {inspectPng} from "./capture-image.mjs";

const maxTotal=64*1024*1024;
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
      for(const i of matched){
        const {png,info}=await capturePng(page,i);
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
