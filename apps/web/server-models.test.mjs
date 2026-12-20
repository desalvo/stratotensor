// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {localMedian,localProfiles,samplingReport,placement} from "./server-models.mjs";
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
test("direct ggml compares identical outputs, stops and placement after independent verification",()=>{
 const spec={device:"ggml:"+device,model,threads:8};
 const result=mode=>({...spec,ggmlSelection:mode,ggmlMode:mode,ggmlDecisions:9,
  gpuLayers:31,tokens:8,finishReason:"eos",promptTokens:28,outputDigest:"b".repeat(64),callSeconds:.01});
 const verify=result("verify"),host=Array.from({length:4},()=>result("host")),graph=Array.from({length:4},()=>result("graph"));
 assert.equal(samplingReport(spec,verify,host,graph).length,2);
 const ahead=graph.map(r=>({...r,ggmlMode:"lookahead",ggmlProposed:6,ggmlAccepted:5,ggmlPasses:3}));
 assert.equal(samplingReport(spec,verify,host,graph,ahead).length,3);
 for(const diff of [{ggmlAccepted:7},{ggmlPasses:1},{ggmlProposed:4},{outputDigest:"c".repeat(64)}]){
  assert.throws(()=>samplingReport(spec,verify,host,graph,[{...ahead[0],...diff},...ahead.slice(1)]));
 }
 for(const diff of [{gpuLayers:0},{ggmlMode:"graph"},{ggmlDecisions:8},{outputDigest:"a".repeat(64)},{device:"cpu"}])
  assert.throws(()=>samplingReport(spec,{...verify,...diff},host,graph));
 assert.throws(()=>samplingReport(spec,verify,host,host));
 assert.throws(()=>samplingReport(spec,verify,host,graph.slice(1)));
});

test("partial GPU telemetry never hides a benchmark result",()=>{
 assert.equal(placement({}),"");
 assert.equal(placement({gpuLayers:31})," · 31 layers on GPU");
 assert.equal(placement({gpuLayers:31,gpuModelMiB:null,llamaPromptMs:"unknown"})," · 31 layers on GPU");
 assert.equal(placement({gpuLayers:31,gpuModelMiB:98.921})," · 31 layers on GPU · 98.9 MiB model buffer");
 assert.equal(placement({gpuLayers:7,totalLayers:10,expertCacheMiB:512,hostExpertMiB:2048}),
  " · 7/10 layers · 512 MiB GPU cache for 2048 MiB host experts");
});
