// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from "node:assert/strict";
import test from "node:test";
import {crc32,deflateSync} from "node:zlib";
import {capturePng,inspectPng} from "./capture-image.mjs";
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

const viewport={width:390,height:800};
test("shared capture uses bounded CSS-pixel screenshot options",async()=>{
  for(const mode of ["viewport","full"]){
    const image={mode,viewport};
    const expected=png(390,mode==="full"?900:800);
    const result=await capturePng({
      evaluate:async()=>900,
      screenshot:async options=>{
        assert.deepEqual(options,{fullPage:mode==="full",animations:"disabled",caret:"hide",scale:"css",timeout:10000});
        return expected;
      },
    },image);
    assert.deepEqual(result.png,expected);
    assert.deepEqual(result.info,inspectPng(expected,image));
  }
});
test("shared capture rejects unsupported geometry before browser capture",async()=>{
  const page={evaluate:async()=>16001,screenshot:async()=>{throw Error("unexpected screenshot");}};
  for(const image of [{mode:"full",viewport},{mode:"other",viewport},{mode:"full",viewport:{width:319,height:800}}]){
    await assert.rejects(capturePng(page,image),/Capture|height bound/);
  }
  await assert.rejects(capturePng(page,{mode:"full",viewport},{maxHeight:32001}),/height bound/);
});
test("shared capture validates actual image framing and dimensions",async()=>{
  const image={mode:"viewport",viewport};
  const corrupted=png();corrupted[45]^=1;
  for(const bytes of [corrupted,png(391),png(390,801),png().subarray(0,-12)]){
    await assert.rejects(capturePng({evaluate:async()=>900,screenshot:async()=>bytes},image));
  }
});
test("custom bounded height supports tall pages without weakening default",()=>{
  const image={mode:"full",viewport:{width:320,height:800}};
  const bytes=png(320,16001);
  assert.throws(()=>inspectPng(bytes,image),/height/);
  assert.equal(inspectPng(bytes,image,{maxHeight:32000}).height,16001);
});
