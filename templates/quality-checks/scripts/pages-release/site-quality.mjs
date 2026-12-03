// SPDX-License-Identifier: GPL-3.0-or-later
// Offline, bounded checks of generated static sites. Never contact external sites.
import assert from "node:assert/strict";
import {readFile,writeFile,readdir,lstat,realpath} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";
import AxeBuilder from "@axe-core/playwright";
import {serveFixture,validateConfig} from "./visual-parity.mjs";

async function inventory(root) {
  const files=new Set();
  async function walk(dir,prefix="") {
    for(const name of await readdir(dir)) {
      const relative=prefix+name,full=path.join(dir,name),s=await lstat(full);
      assert.ok(!s.isSymbolicLink(),"Symlink in site");
      if(s.isDirectory()) await walk(full,relative+"/");
      else {
        assert.ok(s.isFile());
        files.add(relative);
        assert.ok(files.size<=20000,"Site file bound exceeded");
      }
    }
  }
  await walk(root);
  return files;
}
function resolveFile(files,url,base) {
  const decoded=decodeURIComponent(url.pathname);
  if(base && decoded===base)return "index.html";
  if(base && !decoded.startsWith(base+"/"))return undefined;
  const name=decoded.slice(base.length+1);
  if(!name || name.endsWith("/"))return files.has(name+"index.html")?name+"index.html":undefined;
  const candidates=[name,name+".html",name+"/index.html"].filter(f=>files.has(f));
  assert.ok(candidates.length<=1,"Ambiguous route: "+decoded);
  return candidates[0];
}
export async function inspectLinks({root,canonicalOrigin,base="",browser}) {
  root=await realpath(root);
  assert.equal(new URL(canonicalOrigin).origin,canonicalOrigin);
  assert.ok(base===""||/^\/[A-Za-z0-9_-]+$/.test(base));
  const files=await inventory(root);
  const html=[...files].filter(f=>f.endsWith(".html")).sort();
  assert.ok(html.length>0&&html.length<=2000);
  const pages=new Map(),errors=[],external=new Set();
  let checked=0;
  const context=await browser.newContext({javaScriptEnabled:false,serviceWorkers:"block"});
  try {
    await context.route("**/*",r=>r.abort());
    const page=await context.newPage();
    for(const f of html) {
      const source=await readFile(path.join(root,f),"utf8");
      assert.ok(Buffer.byteLength(source)<=5*1024*1024,"HTML size bound exceeded");
      await page.setContent(source,{waitUntil:"domcontentloaded"});
      const data=await page.evaluate(()=>({
        base:document.querySelector("base[href]")?.getAttribute("href"),
        ids:[...document.querySelectorAll("[id],a[name]")].flatMap(e=>[e.id,e.getAttribute("name")].filter(Boolean)),
        links:[...document.querySelectorAll("a[href],area[href],link[href],script[src],img[src],source[src],iframe[src],video[poster]")].map(e=>e.getAttribute("href")??e.getAttribute("src")??e.getAttribute("poster"))
      }));
      assert.ok(!data.base,"HTML base element requires separate review: "+f);
      pages.set(f,{ids:new Set(data.ids),links:data.links});
    }
  }finally{await context.close();}
  for(const [f,data] of pages){
    const pagePath=f.endsWith("index.html")?f.slice(0,-"index.html".length):f;
    const origin=canonicalOrigin+base+"/"+pagePath;
    for(const raw of data.links){
      checked++;assert.ok(checked<=100000,"Link bound exceeded");
      try{
        const url=new URL(raw,origin);
        if(["mailto:","tel:","data:","blob:"].includes(url.protocol))continue;
        if(!["http:","https:"].includes(url.protocol)){errors.push({file:f,link:raw,reason:"Unsupported URL protocol"});continue;}
        if(url.origin!==canonicalOrigin){external.add(url.origin);continue;}
        const target=resolveFile(files,url,base);
        if(!target){errors.push({file:f,link:raw,reason:"Missing internal target"});continue;}
        if(url.hash&&pages.has(target)&&!pages.get(target).ids.has(decodeURIComponent(url.hash.slice(1))))errors.push({file:f,link:raw,reason:"Missing anchor"});
      }catch(error){errors.push({file:f,link:raw,reason:error.message});}
    }
  }
  return {pages:html.length,checked,externalOrigins:[...external].sort(),errors};
}
export async function inspectAccessibility({root,base="",visual,browser,capture}) {
  validateConfig(visual);
  const server=await serveFixture(root,base),results=[];
  try{
    for(const route of visual.routes)for(const viewport of visual.viewports){
      const context=await browser.newContext({viewport,deviceScaleFactor:1,reducedMotion:"reduce",serviceWorkers:"block"});
      try{
        await context.route("**/*",r=>{
          const u=new URL(r.request().url());
          return u.origin===server.origin||["data:","blob:"].includes(u.protocol)?r.continue():r.abort();
        });
        const page=await context.newPage();
        const response=await page.goto(server.origin+base+route.path,{waitUntil:"networkidle",timeout:25000});
        assert.equal(response.status(),200);
        await page.evaluate(()=>document.fonts.ready);
        const report=await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa"]).analyze();
        results.push({route:route.path,viewport,violations:report.violations.map(v=>({id:v.id,impact:v.impact,description:v.description,targets:v.nodes.map(n=>n.target)})),incomplete:report.incomplete.map(v=>v.id)});
        if(capture&&report.violations.length===0)await capture.capture(page,route,viewport);
      }finally{await context.close();}
    }
  }finally{await server.close();}
  return results;
}
export async function qualityGate({root,canonicalOrigin,base="",visual,report,capture}) {
  const browser=await chromium.launch({chromiumSandbox:true});
  let result;
  try{
    const links=await inspectLinks({root,canonicalOrigin,base,browser});
    const accessibility=await inspectAccessibility({root,base,visual,browser,capture});
    result={links,accessibility};
    await writeFile(report,JSON.stringify(result,null,2)+"\n",{flag:"wx"});
    assert.equal(links.errors.length,0,"Internal link check failed");
    assert.ok(accessibility.every(r=>r.violations.length===0),"Automated accessibility check failed");
  }finally{await browser.close();}
  return result;
}

async function main() {
  const [root,configFile,report]=process.argv.slice(2);
  assert.ok(root&&configFile&&report,"Expected root, configuration and report paths");
  assert.ok(!process.env.CLOUDFLARE_API_TOKEN,"Credentials forbidden during quality checks");
  const config=JSON.parse(await readFile(configFile,"utf8"));
  await qualityGate({root,canonicalOrigin:"https://"+config.productionHost,visual:config.visual,report});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href)main().catch(error=>{console.error(error.message);process.exitCode=1;});
