// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {localMedian,localProfiles} from "./server-models.mjs";
const device="hip:gfx1151:0",model="Qwen3-4B-Q4_K_M";
test("compare one local GGUF, exclude provider and auto",()=>{
 const m={installed:true,devices:["cpu","auto",device],llamaDevices:["llama:"+device],
  fitDevices:["llama:fit:"+device],ggmlDevices:["ggml:"+device]};
 assert.deepEqual(localProfiles(m),["cpu",device,"ggml:"+device,"llama:"+device,"llama:fit:"+device]);
 assert.deepEqual(localProfiles({...m,provider:"lemonade"}),[]);
});
test("match fixed benchmark output and both counts, discard one warmup, rank by common clock",()=>{
 const spec={model,device,threads:0};
 const samples=[50,.55,.42,.49].map(callSeconds=>({...spec,callSeconds,promptTokens:31,tokens:32,outputDigest:"a".repeat(64),finishReason:"length"}));
 const baseline={...samples[0],device:"cpu",threads:8};
 assert.equal(localMedian(spec,samples,baseline).callSeconds,.49);
 for(const diff of [{tokens:31},{promptTokens:28},{outputDigest:"b".repeat(64)},{finishReason:"eos"},{model:"other"}]){
  assert.throws(()=>localMedian(spec,samples,{...baseline,...diff}));
 }
 for(const diff of [{tokens:31},{threads:8},{outputDigest:""},{callSeconds:0}]){
  assert.throws(()=>localMedian(spec,[{...samples[0],...diff},...samples.slice(1)]));
 }
});
