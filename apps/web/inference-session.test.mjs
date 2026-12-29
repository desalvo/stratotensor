// SPDX-License-Identifier: EUPL-1.2
import {randomBytes} from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";
import {turnSpeed,conversationRequest,localCredential} from "./inference-session.mjs";
test("ChatML session sends explicit alternating messages and does not mutate prior history",()=>{
 const history=[{role:"user",content:"Bonjour"},{role:"assistant",content:"Salut"}];
 assert.deepEqual(conversationRequest(history,"Caffè",4),{messages:[{role:"system",content:"You are a helpful assistant."},...history,{role:"user",content:"Caffè"}],max_new_tokens:4});
 assert.equal(history.length,2);
});
test("bounded requests and reserved marker checks",()=>{
 for(const bad of ["","   ","<|im_start|>","é".repeat(8192)])assert.throws(()=>conversationRequest([],bad,4));
 for(const n of [257,512,1024])assert.equal(conversationRequest([],"x",n).max_new_tokens,n);
 for(const n of [0,1025,1.5])assert.throws(()=>conversationRequest([],"x",n));
 assert.throws(()=>conversationRequest([{role:"assistant",content:"bad"}],"x",4));
 assert.throws(()=>conversationRequest(Array.from({length:32},(_,i)=>({role:i%2?"assistant":"user",content:"x"})),"x",4));
 const token=randomBytes(32).toString("hex");
 assert.equal(localCredential(token),true);assert.equal(localCredential("B"+token.slice(1)),false);
});

import {readInferenceStream,inferenceDeadline} from "../shared/inference-stream.mjs";
test("large GGUF startup deadlines preserve operator limits",()=>{
 const profile={model:"Qwen4-35B-A3B-Q4_K_M",device:"llama:fit:hip:gfx1151:0"};
 assert.equal(inferenceDeadline(profile),600000);
 assert.equal(inferenceDeadline(profile,5000),5000);
 assert.equal(inferenceDeadline({model:"Qwen3-32B-Q8_0"}),600000);
 assert.equal(inferenceDeadline({model:"lemonade/Qwen4-35B-A3B-Q4_K_M"}),240000);
 assert.equal(inferenceDeadline({model:"Local-dense-70B"}),600000);
 assert.equal(inferenceDeadline({model:"Local-dense-70B"},5000),5000);
 assert.equal(inferenceDeadline({model:"Local-../other"}),240000);
 assert.equal(inferenceDeadline(null),240000);
});
const id="a".repeat(32),start={type:"start",request_id:id},token={type:"token",token_id:1,generated_tokens:1,text:"�"},token2={type:"token",token_id:2,generated_tokens:2,text:"è"},done={type:"done",finish_reason:"length",generated_tokens:2,native_generated_tokens:2,prompt_tokens:2,seconds:.1};
async function* bytes(rows){
 const b=new TextEncoder().encode(rows.map(x=>JSON.stringify(x)).join("\n")+"\n");
 for(let i=0;i<b.length;i+=3)yield b.slice(i,i+3);
}
test("NDJSON fragmented UTF-8 snapshot correction and terminal validation",async()=>{
 const events=[];
 assert.deepEqual(await readInferenceStream(bytes([start,token,token2,done]),{requestId:id,maxTokens:2,onEvent:e=>events.push(e)}),done);
 assert.deepEqual(events.map(e=>e.text),[undefined,"�","è"]);
});
test("reject missing terminal, duplicate events, invalid counts, foreign ID and trailing data",async()=>{
 for(const rows of [[start,token],[start,token,token,done],[start,token,done],[{...start,request_id:"b".repeat(32)},token,token2,done],[start,token,token2,done,done],[start,{...token,token_id:-1},token2,done]]){
  await assert.rejects(readInferenceStream(bytes(rows),{requestId:id,maxTokens:2}));
 }
 const cancelled={...done,finish_reason:"cancelled",generated_tokens:0,native_generated_tokens:1};
 assert.deepEqual(await readInferenceStream(bytes([start,cancelled]),{requestId:id,maxTokens:2}),cancelled);
});
test("short length result requires explicit native context exhaustion",async()=>{
 const opts={requestId:id,maxTokens:512};
 await assert.rejects(readInferenceStream(bytes([start,token,token2,done]),opts));
 const terminal=await readInferenceStream(bytes([start,token,token2,{...done,context_limited:true,prompt_tokens:2046}]),opts);
 assert.equal(terminal.context_limited,true);
});
test("zero counts are exclusive to Stop before any generation",async()=>{
 const opts={requestId:id,maxTokens:2};
 const stopped={type:"done",finish_reason:"cancelled",generated_tokens:0,native_generated_tokens:0,prompt_tokens:0,seconds:0};
 assert.deepEqual(await readInferenceStream(bytes([start,{...stopped,file:{id,chat:id},response_tps:75}]),opts),stopped);
 for(const change of [{finish_reason:"eos"},{finish_reason:"length"},{prompt_tokens:2},{native_generated_tokens:1},{seconds:.1}]){
  await assert.rejects(readInferenceStream(bytes([start,{...stopped,...change}]),opts));
 }
 await assert.rejects(readInferenceStream(bytes([start,token,stopped]),opts));
});

test("per-turn throughput retains measured fields and omits invalid rates",async()=>{
 const receive=row=>readInferenceStream(bytes([start,token,token2,{...done,...row}]),{requestId:id,maxTokens:2});
 const terminal=await receive({reused_tokens:1,prompt_tps:48.2,response_tps:7.6,prompt_estimated:true});
 assert.match(turnSpeed(terminal)[0],/≈ 48.20 tok/);
 assert.match(turnSpeed(terminal)[1],/7.60 tok/);
 assert.ok(turnSpeed(await receive({prompt_tps:0,response_tps:"10"})).every(v=>v.endsWith("n/a")));
});
test("show only bounded aggregate draft verification counters",async()=>{
 const receive=draft=>readInferenceStream(bytes([start,{type:"completion",generated_tokens:4,text:"Verified"},
  {...done,generated_tokens:4,native_generated_tokens:4,finish_reason:"eos",draft}]),{requestId:id,maxTokens:10});
 const failure={type:"error",error:"draft verification failed"};
 assert.deepEqual(await readInferenceStream(bytes([start,failure]),{requestId:id,maxTokens:10}),failure);
 const incremental={accepted:2,proposed:5,gpuMs:125,draftMs:0,incremental:true,prefetch:true,overlapped:true,bypassed:false};
 assert.deepEqual((await receive({...incremental,text:"discarded"})).draft,incremental);
 for(const extra of [{proposed:1},{accepted:-1},{draftMs:200},{prefetch:false},{bypassed:true}]){
  assert.equal((await receive({...incremental,...extra})).draft,undefined);
 }
 const d={accepted:2,proposed:5,gpuMs:125,draftMs:212};
 assert.deepEqual((await receive({...d,text:"private",outputIds:[4]})).draft,d);
 assert.equal((await receive({...d,expired:true})).draft.expired,undefined);
 assert.equal((await receive({...d,accepted:0,proposed:0,expired:true})).draft.expired,true);
 assert.equal((await receive({...d,accepted:0,proposed:0,bypassed:true})).draft.bypassed,true);
 assert.equal((await receive({...d,bypassed:true})).draft.bypassed,undefined);
 assert.equal((await receive({...d,accepted:0,proposed:0,bypassed:true,draftMs:0})).draft.draftMs,0);
 const prefix={...d,accepted:0,proposed:0,bypassed:true,skipReason:"prefix"};
 assert.deepEqual((await receive({...prefix,firstByte:"private"})).draft,prefix);
 for(const invalid of [{expired:true},{bypassed:false},{draftMs:0},{proposed:1}]){
  assert.equal((await receive({...prefix,...invalid})).draft.skipReason,undefined);
 }
 for(const skipReason of ["short","late","cooldown","private"]){
  const skipped=await receive({...d,accepted:0,proposed:0,bypassed:true,draftMs:0,skipReason});
  assert.equal(skipped.draft.skipReason,skipReason==="private"?undefined:skipReason);
  assert.equal((await receive({...d,skipReason})).draft.skipReason,undefined);
 }
 assert.equal((await receive({...d,accepted:0,proposed:0,draftMs:0})).draft,undefined);
 for(const extra of [{proposed:9},{accepted:6},{accepted:1.5},{gpuMs:-1},{draftMs:0}]){
  assert.equal((await receive({...d,...extra})).draft,undefined);
 }
});
test("local outline accepts only bounded intent and indices from completed turns",async()=>{
 const receive=(outline,finish_reason="eos")=>readInferenceStream(bytes([start,
  {type:"completion",generated_tokens:4,text:"Verified"},
  {...done,generated_tokens:4,native_generated_tokens:4,finish_reason,outline}]),{requestId:id,maxTokens:10});
 const valid={intent:"compare",sources:[1,6]};
 assert.deepEqual((await receive({...valid,text:"private"})).outline,valid);
 for(const sources of [[1,1],[1,2,3,4],["1"],[],[0],[7]])assert.equal((await receive({...valid,sources})).outline,undefined);
 assert.equal((await receive({...valid,intent:"private"})).outline,undefined);
 const rejected={intent:"unavailable",sources:[],issue:"duplicate"};
 assert.deepEqual((await receive({...rejected,text:"private"})).outline,rejected);
 assert.equal((await receive({...rejected,issue:"private"})).outline,undefined);
 assert.equal((await receive(rejected,"cancelled")).outline,undefined);
 assert.equal((await receive(valid,"cancelled")).outline,undefined);
});
