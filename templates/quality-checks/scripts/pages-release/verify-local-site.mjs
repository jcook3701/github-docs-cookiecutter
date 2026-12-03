// SPDX-License-Identifier: AGPL-3.0-or-later
// Verify a locally built site; no credentials, provider calls or deployment.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile,realpath} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {seal,check} from "./release-guard.mjs";
import {qualityGate} from "./site-quality.mjs";
import {validateConfig} from "./visual-parity.mjs";
import {captureScope,createCapture} from "./private-capture.mjs";

export async function verifyLocalSite({root,evidence,commit,config,quality=qualityGate,captureOptions}){
  assert.deepEqual(Object.keys(config).sort(),["base","canonicalOrigin","visual"]);
  assert.match(commit,/^[a-f0-9]{40}$/);
  const origin=new URL(config.canonicalOrigin);
  assert.equal(origin.protocol,"https:");
  assert.equal(origin.origin,config.canonicalOrigin);
  assert.ok(config.base===""||/^\/[A-Za-z0-9_-]+$/.test(config.base));
  validateConfig(config.visual);
  root=await realpath(root);
  evidence=path.resolve(evidence);
  assert.ok(evidence!==root&&!evidence.startsWith(root+path.sep));
  assert.equal(await realpath(path.dirname(evidence)),path.dirname(evidence));
  await mkdir(evidence,{mode:0o700});
  const file=path.join(evidence,"manifest.json");
  const manifest=await seal(root,file,commit);
  await check(root,file,commit);
  // Build tooling and provider control files do not belong in this public site.
  for(const f of manifest.files){
    assert.ok(!f.path.split("/").some(p=>/^(?:scripts|node_modules|functions|_worker\.js|_routes\.json|_headers|_redirects|wrangler\.(?:toml|jsonc?)|Gemfile(?:\.lock)?|package(?:-lock)?\.json|_config\.yml|compose\.yml)$/i.test(p)),"Forbidden public build/control file: "+f.path);
  }
  let capture;
  if(captureOptions){
    assert.equal(captureOptions.privateRepository,true,"Private repository required");
    const directory=path.resolve(captureOptions.directory);
    assert.ok(directory!==root&&!directory.startsWith(root+path.sep));
    assert.ok(directory!==evidence&&!directory.startsWith(evidence+path.sep));
    capture=await createCapture({directory,visual:config.visual,commit,
      sourceTree:captureOptions.sourceTree,artifactTree:manifest.tree});
  }
  const report=await quality({root,...config,report:path.join(evidence,"site-quality.json"),capture});
  assert.equal(report.links.errors.length,0);
  assert.ok(report.accessibility.length>0&&report.accessibility.every(r=>r.violations.length===0));
  assert.deepEqual(await check(root,file,commit),manifest,"Artifact changed during verification");
  const result={commit,tree:manifest.tree,files:manifest.files.length,links:report.links.checked,scans:report.accessibility.length};
  if(capture)await capture.finish();
  await writeFile(path.join(evidence,"verified.json"),JSON.stringify(result,null,2)+"\n",{flag:"wx",mode:0o600});
  return result;
}

async function main(){
  const [root,evidence,commit,configFile]=process.argv.slice(2);
  for(const key of ["GH_TOKEN","GITHUB_TOKEN","JEKYLL_GITHUB_TOKEN","CLOUDFLARE_API_TOKEN","BASELINE_GITHUB_READ_TOKEN","BASELINE_PAGES_READ_TOKEN"])
    assert.ok(!process.env[key],"Credential forbidden in local verification: "+key);
  assert.ok(root&&evidence&&commit&&configFile);
  const captureOptions=captureScope(process.env)?{
    privateRepository:true,directory:process.env.SITE_CAPTURE_DIRECTORY,
    sourceTree:process.env.SITE_SOURCE_TREE,
  }:undefined;
  const result=await verifyLocalSite({root,evidence,commit,
    config:JSON.parse(await readFile(configFile,"utf8")),captureOptions});
  console.log(JSON.stringify(result));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)
  main().catch(error=>{console.error(error.message);process.exitCode=1;});
