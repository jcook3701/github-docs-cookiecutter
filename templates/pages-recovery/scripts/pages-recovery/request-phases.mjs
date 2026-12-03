// SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
// SPDX-License-Identifier: AGPL-3.0-or-later
// Verify-only client. The independent controller owns all actions and state.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const phases=Object.freeze(["retrieve","extract","capture","verify","finalize","authorize-receipt"]);
const digest=/^sha256:[a-f0-9]{64}$/;
const jwt=/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;
const maxBytes=65536;

export function controllerOrigin(value){
  const u=new URL(value);
  assert.ok(u.protocol==="https:"&&u.origin===value&&u.port===""&&!u.username&&!u.password);
  assert.match(u.hostname,/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/);
  assert.ok(!u.hostname.endsWith(".localhost")&&!u.hostname.endsWith(".local"));
  return u.origin;
}
function issuerRequestURL(value,audience){
  const u=new URL(value);
  assert.equal(u.protocol,"https:");
  assert.ok(u.hostname.endsWith(".actions.githubusercontent.com")&&!u.username&&!u.password&&!u.port&&!u.hash);
  u.searchParams.set("audience",audience);
  return u.href;
}
async function readResponse(response,expectedURL){
  assert.equal(response.status,200);
  assert.equal(response.url,expectedURL);
  assert.equal(response.redirected,false);
  assert.match(response.headers.get("content-type")||"",/^application\/json(?:\s*;|$)/i);
  const declared=response.headers.get("content-length");
  if(declared!==null)assert.ok(/^\d+$/.test(declared)&&Number(declared)<=maxBytes);
  const reader=response.body.getReader(),chunks=[];
  let size=0;
  try{
    for(;;){
      const {done,value}=await reader.read();
      if(done)break;
      size+=value.byteLength;
      assert.ok(size<=maxBytes);
      chunks.push(value);
    }
    return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks,size)));
  }finally{await reader.cancel().catch(()=>{});reader.releaseLock();}
}
export async function requestRecovery({env,transport=fetch,report=()=>{}}){
  try{
    assert.equal(env.CLOUDFLARE_BASELINE_RECOVERY_ENABLED,"true");
    assert.equal(env.GITHUB_ACTIONS,"true");
    assert.equal(env.GITHUB_REF,"refs/heads/main");
    assert.equal(env.GITHUB_EVENT_NAME,"workflow_dispatch");
    const origin=controllerOrigin(env.CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN);
    const tokenURL=issuerRequestURL(env.ACTIONS_ID_TOKEN_REQUEST_URL,origin+"/recovery");
    const credential=env.ACTIONS_ID_TOKEN_REQUEST_TOKEN;
    assert.ok(typeof credential==="string"&&credential.length>0&&credential.length<=32768&&!/\s/.test(credential));
    for(const phase of phases){
      const identity=await readResponse(await transport(tokenURL,{method:"GET",redirect:"error",
        headers:{Authorization:"Bearer "+credential,Accept:"application/json"},
        signal:AbortSignal.timeout(10000)}),tokenURL);
      assert.ok(typeof identity.value==="string"&&identity.value.length<=32768&&jwt.test(identity.value));
      const url=origin+"/v1/recovery/"+phase;
      const result=await readResponse(await transport(url,{method:"POST",redirect:"error",
        headers:{Authorization:"Bearer "+identity.value,Accept:"application/json"},
        signal:AbortSignal.timeout(240000)}),url);
      assert.deepEqual(Object.keys(result).sort(),["accepted","digest"]);
      assert.equal(result.accepted,true);
      assert.match(result.digest,digest);
      report(phase,result.digest);
    }
  }catch{
    // A timeout can mean the controller has committed the phase. Never retry
    // automatically, print credentials, or treat digests as release approval.
    throw new Error("Recovery request stopped; inspect independent controller state");
  }
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  requestRecovery({env:process.env,report:(phase,hash)=>console.log(phase+": "+hash)})
    .catch(error=>{console.error(error.message);process.exitCode=1;});
}
