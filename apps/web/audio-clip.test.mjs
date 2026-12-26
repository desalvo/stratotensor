// SPDX-License-Identifier: EUPL-1.2
import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {analyze,captions,coverSize,duotone,importCaptions,maxBytes,parseWave,readVerified,selectClip,subtitles,trimCues,waveBytes} from "./audio-clip.mjs";

function samples(n=16,channels=2,rate=8000){
 const data=new DataView(new ArrayBuffer(n*channels*2));
 for(let i=0;i<n;i++){
  data.setInt16(i*channels*2,i<8?-32768:16384,true);
  if(channels===2)data.setInt16(i*4+2,i%2?32767:0,true);
 }
 return waveBytes({rate,channels,samples:data});
}

test("stereo peak, RMS, rail counts and per-channel envelopes",()=>{
 const wav=parseWave(samples()),[l,r]=analyze(wav,2);
 assert.equal(wav.millis,2);
 assert.equal(l.peak,1);assert.equal(l.rms,Math.sqrt(.625));
 assert.equal(l.rails,8);assert.equal(r.rails,8);
 assert.deepEqual([...l.envelope],[1,.5]);
 assert.equal(r.peak,32767/32768);
 assert.throws(()=>analyze(wav,1e8));
});
test("sample-exact crop at non-integer kHz and fractional final millisecond",()=>{
 const data=samples(44123,1,44100),wav=parseWave(data);
 const cropped=waveBytes(selectClip(wav,23,1001));
 assert.equal(parseWave(cropped).frames,44123-1014);
 assert.deepEqual(cropped.slice(44),data.slice(44+1014*2));
 assert.deepEqual(waveBytes(selectClip(wav,0,1001)),data);
 for(const a of [[NaN,1],[0,3.2],[-1,3],[2,2],[9,1],[0,1002]])assert.throws(()=>selectClip(wav,...a));
});
test("skip padded metadata, handle nonzero buffer offset, strip hidden bytes",()=>{
 const data=samples();
 const raw=Buffer.concat([Buffer.alloc(5),data.slice(0,36),Buffer.from("JUNK\x03\0\0\0abc\0"),data.slice(36)]).subarray(5);
 raw.writeUInt32LE(raw.length-8,4);
 assert.deepEqual(waveBytes(parseWave(raw)),data);
});
test("reject truncated data, malformed RIFF sizes, rates, formats, frame widths and duplicates",()=>{
 const raw=samples();
 for(let i=0;i<raw.length;i++)assert.throws(()=>parseWave(raw.slice(0,i)));
 for(const i of [0,4,8,12,16,20,22,25,28,32,34,36,40]){
  const corrupt=raw.slice();corrupt[i]^=255;
  assert.throws(()=>parseWave(corrupt));
 }
 for(const suffix of [raw.slice(12,36),raw.slice(36),new Uint8Array(1),new Uint8Array(128*8)]){
  const corrupt=Buffer.concat([raw,suffix]);corrupt.writeUInt32LE(corrupt.length-8,4);
  assert.throws(()=>parseWave(corrupt));
 }
 assert.throws(()=>parseWave(samples(8000*600+1,1)));
});
test("clip and rebase captions without leaking adjacent speech",()=>{
 const cues=captions("0 100 before\r\n100 250 Café & tè\n270 400 last\n400 500 after",500);
 const part=trimCues(cues,{start:200,end:400});
 assert.equal(subtitles(part,"vtt"),"WEBVTT\n\n1\n00:00:00.000 --> 00:00:00.050\nCafé &amp; tè\n\n2\n00:00:00.070 --> 00:00:00.200\nlast\n");
 assert.equal(subtitles(part,"srt"),"1\n00:00:00,000 --> 00:00:00,050\nCafé & tè\n\n2\n00:00:00,070 --> 00:00:00,200\nlast\n");
 assert.throws(()=>subtitles([],"srt"));
 assert.throws(()=>subtitles(part,"html"));
});
test("reject ambiguous timing, markup, controls, excess text and cue counts",()=>{
 for(const bad of ["0 1 <b>","1 2 a\n1 3 b","2 1 x","-2 2 b","1 1 x","0 1001 x","5 7 ","0 2 x\u202e","0 1 "+"a".repeat(101),"x".repeat(32769),
  Array.from({length:301},(_,i)=>i+" "+(i+1)+" a").join("\n")])
  assert.throws(()=>captions(bad,1000));
});
test("verify the complete file across Library ranges before use",async()=>{
 const raw=samples(140000),sha=createHash("sha256").update(raw).digest("hex");
 const item={size:raw.length,sha};
 const part=offset=>{
  const data=Buffer.from(raw.slice(offset,offset+524288));
  return {...item,offset:offset+data.length,data:data.toString("base64")};
 };
 assert.deepEqual(await readVerified(item,part),raw);
 for(const change of [{size:1},{offset:0},{sha:"changed"},{data:""},{data:"AA==",offset:1}]){
  await assert.rejects(readVerified(item,o=>({...part(o),...change})));
 }
 raw[raw.length-1]^=1;
 await assert.rejects(readVerified(item,part),/verification/);
 let calls=0;
 await assert.rejects(readVerified({size:maxBytes+1},()=>{calls++;}));
 assert.equal(calls,0);
});

test("SRT and WebVTT round-trip UTF-8, BOM and Windows line endings",()=>{
 const text="10 119 Test & info\n130 300 Città &amp; pioggia";
 for(const type of ["srt","vtt"]){
  const file=subtitles(captions(text,300),type);
  assert.equal(importCaptions(Buffer.from("\ufeff"+file.replaceAll("\n","\r\n")),300),text);
  assert.throws(()=>importCaptions(Buffer.from(file),299));
 }
});
test("reject malformed subtitle imports before replacing text",()=>{
 const valid="00:00:00.001 --> 00:00:00.002";
 for(const value of [valid+"\ntext", "WEBVTT\n\n"+valid+" align:left\nword", "WEBVTT\n\n"+valid+"\n<em>alert</em>",
   "WEBVTT\n\n"+valid+"\na\nb", "WEBVTT\n\n"+valid+"\n&lt;tag", "WEBVTT\n\n"+valid+"\nA\n\n"+valid+"\nB",
   "00:00:00,000 --> 00:00:60,000\nwrong",Buffer.alloc(65537),Buffer.from([255])])
  assert.throws(()=>importCaptions(Buffer.from(value),600000));
});

test("duotone crop measures input luma and preserves opaque endpoints",()=>{
 const rgba=new Uint8ClampedArray([0,0,0,255,255,255,255,255]);
 assert.ok(Math.abs(duotone(rgba)-.5)<1e-12);
 assert.deepEqual([...rgba],[16,34,61,255,108,231,209,255]);
});

test("cover preflight rejects animation, oversized or malformed PNG before decode",()=>{
 // Minimal chunk structure. CRC checks and pixel decoding belong to the browser.
 const png=Buffer.alloc(58);png.set([137,80,78,71,13,10,26,10]);png.writeUInt32BE(13,8);
 png.write("IHDR",12);png.writeUInt32BE(2000,16);png.writeUInt32BE(2000,20);
 png[24]=8;png[25]=2;png.writeUInt32BE(1,33);png.write("IDAT",37);png.write("IEND",50);
 assert.deepEqual(coverSize(png),{w:2000,h:2000});
 for(const mutate of [b=>b.write("acTL",37),b=>b.writeUInt32BE(2001,20),b=>b.writeUInt32BE(0,16),
   b=>b.writeUInt32BE(0xffffffff,33),b=>b[24]=16,b=>b[25]=3,b=>b[0]=1]){
  const copy=Buffer.from(png);mutate(copy);assert.throws(()=>coverSize(copy));
 }
 assert.throws(()=>coverSize(png.subarray(0,57)));
 assert.throws(()=>coverSize(Buffer.alloc(4*1024*1024+1)));
});
