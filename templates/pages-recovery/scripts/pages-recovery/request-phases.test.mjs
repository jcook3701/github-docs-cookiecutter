// SPDX-FileCopyrightText: Copyright (c) 2026, Jared W. Cook
// SPDX-License-Identifier: AGPL-3.0-or-later
import test from "node:test";
import assert from "node:assert/strict";
import {requestRecovery} from "./request-phases.mjs";
const origin="https://controller.example.invalid";
const env={CLOUDFLARE_BASELINE_RECOVERY_ENABLED:"true",GITHUB_ACTIONS:"true",
 GITHUB_REF:"refs/heads/main",GITHUB_EVENT_NAME:"workflow_dispatch",
 CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:origin,
 ACTIONS_ID_TOKEN_REQUEST_URL:"https://pipelines.actions.githubusercontent.com/token?api-version=1",
 ACTIONS_ID_TOKEN_REQUEST_TOKEN:"synthetic-request-credential"};
const hash="sha256:"+"a".repeat(64);
function fixture({mutate=()=>{}}={}){
 const calls=[],reports=[];
 const transport=async(url,options)=>{
  calls.push([url,options]);
  const identity=options.method==="GET";
  const r=new Response(JSON.stringify(identity?{value:"a.b.c"}:{accepted:true,digest:hash}),
    {headers:{"Content-Type":"application/json"}});
  Object.defineProperty(r,"url",{value:url,configurable:true});
  return mutate(r,identity,calls.length)||r;
 };
 return {calls,reports,run:(e=env)=>requestRecovery({env:e,transport,report:(...args)=>reports.push(args)})};
}
test("only six fixed phases, fresh tokens, separate credentials, no body or redirects",async()=>{
 const f=fixture();await f.run();
 assert.equal(f.calls.length,12);
 const phases=["retrieve","extract","capture","verify","finalize","authorize-receipt"];
 for(let i=0;i<6;i++){
  const [u,req]=f.calls[i*2],[v,phase]=f.calls[i*2+1];
  assert.equal(new URL(u).searchParams.get("audience"),origin+"/recovery");
  assert.equal(req.headers.Authorization,"Bearer synthetic-request-credential");
  assert.equal(v,origin+"/v1/recovery/"+phases[i]);
  assert.equal(phase.headers.Authorization,"Bearer a.b.c");
  assert.ok(!Object.hasOwn(phase,"body"));
  assert.equal(req.redirect,"error");assert.equal(phase.redirect,"error");
 }
 assert.deepEqual(f.reports,phases.map(p=>[p,hash]));
});
test("disabled, untrusted event, ref or issuer stops before network",async()=>{
 for(const changes of [{CLOUDFLARE_BASELINE_RECOVERY_ENABLED:"false"},{GITHUB_ACTIONS:"false"},
  {GITHUB_REF:"refs/heads/develop"},{GITHUB_EVENT_NAME:"pull_request"},
  {ACTIONS_ID_TOKEN_REQUEST_URL:"https://actions.githubusercontent.com.attacker.invalid/token"},
  {CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:"http://controller.example.invalid"},
  {CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:origin+"/untrusted"},
  {CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:"https://127.0.0.1"},
  {CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:"https://user@controller.example.invalid"},
  {CLOUDFLARE_RECOVERY_CONTROLLER_ORIGIN:origin+":8443"}]){
  const f=fixture();await assert.rejects(f.run({...env,...changes}),/Recovery request stopped/);
  assert.equal(f.calls.length,0);
 }
});
test("wrong issuer response origin, redirect or invalid token never reaches controller",async()=>{
 for(const change of [r=>Object.defineProperty(r,"url",{value:"https://example.invalid"}),
  r=>Object.defineProperty(r,"redirected",{value:true}),
  r=>{const invalid=new Response('{"value":"not a token"}',{headers:{"Content-Type":"application/json"}});Object.defineProperty(invalid,"url",{value:r.url});return invalid;}]){
  const f=fixture({mutate:(r,id)=>id?change(r):undefined});
  await assert.rejects(f.run(),/Recovery request stopped/);assert.equal(f.calls.length,1);
 }
});
test("ambiguous failure or timeout is never retried and later phases never start",async()=>{
 for(const failure of [()=>new Response("unavailable",{status:503}),
  ()=>{throw new Error("synthetic timeout");},
  r=>{Object.defineProperty(r,"status",{value:403});return r;}]){
  const f=fixture({mutate:(r,id,n)=>!id&&n===4?failure(r):undefined});
  await assert.rejects(f.run(),/Recovery request stopped/);
  assert.equal(f.calls.length,4);assert.deepEqual(f.reports,[["retrieve",hash]]);
 }
});
test("oversized response and unexpected evidence fields fail closed",async()=>{
 for(const body of ["x".repeat(65537),JSON.stringify({accepted:true,digest:hash,path:"unexpected"}),
  JSON.stringify({accepted:true,digest:"bad"}),JSON.stringify({accepted:false,digest:hash})]){
  const f=fixture({mutate:(r,id)=>{if(id)return;const v=new Response(body,{headers:{"Content-Type":"application/json"}});
   Object.defineProperty(v,"url",{value:r.url});return v;}});
  await assert.rejects(f.run(),/Recovery request stopped/);
  assert.equal(f.calls.length,2);assert.deepEqual(f.reports,[]);
 }
});
