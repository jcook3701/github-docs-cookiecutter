// SPDX-License-Identifier: AGPL-3.0-or-later
// Shared capture primitive for generated websites and custom browser suites.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {crc32} from "node:zlib";

export const maxImage=8*1024*1024;
const signature=Buffer.from([137,80,78,71,13,10,26,10]);
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");

function validateImage(image,maxHeight){
  assert.ok(image&&["viewport","full"].includes(image.mode),"Capture mode");
  const {width,height}=image.viewport;
  assert.ok(Number.isInteger(width)&&width>=320&&width<=1920,"Capture width");
  assert.ok(Number.isInteger(height)&&height>=600&&height<=1200,"Capture height");
  assert.ok(Number.isInteger(maxHeight)&&maxHeight>=height&&maxHeight<=32000,"Capture height bound");
}

export function inspectPng(bytes,image,{maxHeight=16000}={}){
  validateImage(image,maxHeight);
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
export async function capturePng(page,image,{maxHeight=16000}={}){
  validateImage(image,maxHeight);
  const height=await page.evaluate(()=>document.documentElement.scrollHeight);
  assert.ok(Number.isInteger(height)&&height>0&&height<=maxHeight,"Full page exceeds capture height bound");
  const png=await page.screenshot({
    fullPage:image.mode==="full",animations:"disabled",caret:"hide",scale:"css",timeout:10000,
  });
  return {png,info:inspectPng(png,image,{maxHeight})};
}
