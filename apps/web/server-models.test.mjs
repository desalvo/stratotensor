// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {benchmarkAdmission} from "../shared/inference-stream.mjs";
import {downloadChoices,pairedChatMessage,npuStatusMessage,npuGuidance,chatPreference,admissionMessage,suiteMedian,workloadInfo,localMedian,localProfiles,samplingReport,placement,phaseTiming} from "./server-models.mjs";
const device="hip:gfx1151:0",model="Qwen3-4B-Q4_K_M";
test("fused prefill distinguishes layer positions from prompt tokens",()=>{
 const metrics={gpuSyncs:5,gpuFused:2,gpuPipeline:4,gpuGraphRuns:1};
 assert.doesNotMatch(phaseTiming(metrics),/prefill FFN tiles/);
 assert.match(phaseTiming({...metrics,gpuPrefillFused:2,gpuPrefillPositions:25}),/2 prefill FFN tiles .25 layer positions/);
});
test("only a fresh chat takes a supported server preference",()=>{
 const p={device:"ggml:"+device,threads:8}, choices=["cpu",p.device];
 const m={installed:true,ggmlDevices:[p.device],chatPreference:p};
 assert.deepEqual(chatPreference("chat",m,null,choices,8),p);
 assert.equal(chatPreference("chat",m,"cpu",choices,8),null);
 assert.equal(chatPreference("bench",m,null,choices,8),null);
 assert.equal(chatPreference("chat",m,null,choices,4),null);
 assert.equal(chatPreference("chat",m,null,["cpu"],8),null);
 assert.equal(chatPreference("chat",{...m,installed:false},null,choices,8),null);
 const draft="draft:hip:gfx1151:0";
 const both={...m,draftDevice:draft,ggmlDevices:[p.device,draft]};
 assert.deepEqual(chatPreference("chat",both,null,[draft,...choices],8),p);
 assert.equal(chatPreference("chat",both,draft,[draft,...choices],8),null);
 assert.equal(chatPreference("chat",{...both,chatPreference:{...p,device:draft}},null,[draft,...choices],8),null);
});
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
 assert.equal(placement({llamaBatchThreads:8,llamaDecodeRate:14.25})," · prompt CPU threads 8 · decode 14.25 tokens/s");
 for(const bad of [0,-1,1.5,true,"8"])assert.equal(placement({llamaBatchThreads:bad}),"");
 assert.equal(placement({gpuLayers:31})," · 31 layers on GPU");
 assert.equal(placement({gpuLayers:31,gpuModelMiB:null,llamaPromptMs:"unknown"})," · 31 layers on GPU");
 assert.equal(placement({gpuLayers:31,gpuModelMiB:98.921})," · 31 layers on GPU · 98.9 MiB model buffer");
 assert.equal(placement({gpuLayers:7,totalLayers:10,expertCacheMiB:512,hostExpertMiB:2048}),
  " · 7/10 layers · 512 MiB GPU cache for 2048 MiB host experts");
});

test("device event time and host phases are separate intervals",()=>{
 assert.equal(phaseTiming({}),"");
 assert.match(phaseTiming({gpuSyncs:5,gpuOctUsed:2,gpuStageQuadUsed:3,gpuStageWideUsed:4}),
  /FP32 hybrid 2 oct .*3 staged quad .*4 staged wide/);
 assert.match(phaseTiming({gpuSyncs:5,gpuReuseUsed:0,gpuQuadUsed:0,gpuStageUsed:13,gpuStageSingle:8}),
  /FP32 inputs 0 reuse .*0 quad .*13 staged .*8 single/);
 assert.match(phaseTiming({gpuSyncs:5,gpuFastUsed:1,gpuWideUsed:2,gpuSharedUsed:1}),
  /FP32 retained 1 fast .*2 wide .*1 shared/);
 assert.match(phaseTiming({gpuSyncs:5,gpuFused:0,gpuPipeline:0,gpuGraphRuns:0,gpuAttentionThreads:8,
  gpuAttentionTiled:true,gpuAttentionPrefillMs:180.6,gpuAttentionDecodeMs:8}),
  /CPU attention 8 threads AVX2.*prefill 180.6 ms.*decode 8.0 ms/);
 assert.match(phaseTiming({nativeBpe:true,encodeMs:.1,detokenizeMs:.2}),/resident BPE.*0.10 ms.*0.20 ms/);
 assert.match(phaseTiming({ggmlBlocks:1,ggmlTile:1024,ggmlVector:true}),/prefill 1 × up to 1024 tokens.*vector argmax/);
 assert.match(phaseTiming({ggmlWarmupMs:21,ggmlReset:true,ggmlKV:"default",ggmlTransitions:4,ggmlTransitionKept:3,
  ggmlNeural:2,ggmlNeuralKept:1}),/default .*reset.*21.0 ms once.*3\/4.*1\/2/);
 assert.match(phaseTiming({gpuSyncs:5,gpuFP32:2,gpuINT8:1,gpuWMMA:1,gpuChecks:3,gpuRejected:1}),
  /FP32 2.*INT8 1.*WMMA 1.*3 calibration checks.*1 rejections/);
 assert.match(phaseTiming({gpuSyncs:5,gpuFused:2,gpuPipeline:4,gpuGraphRuns:1,gpuIntervals:5,gpuEventMs:8}),
  /5 syncs.*2 fused FFNs.*GPU events 8.00 ms/);
 assert.match(phaseTiming({firstMs:14,prefillCallMs:11,ggmlKV:"q8_0",specTimeMs:8,draftTimeMs:1,
  plainPasses:2,plainTimeMs:6,specPasses:2,ggmlAccepted:2,costStops:1}),
  /KV q8_0.*first decision 3.00 ms.*cost pauses 1.*plain 3.00 ms.*block 2.00 ms/);
});

test("workload medians exclude failed evidence, early stops and unstable text",()=>{
 const samples=[.2,.5,.1].map(callSeconds=>({model:"moe",device:"cpu",threads:2,workload:"mcp",
  workloadVersion:1,budget:192,tokens:144,promptTokens:250,outputDigest:"b".repeat(64),finishReason:"eos",
  retrievalVerified:true,evidenceDigest:"c".repeat(64),tool:"strato_search_knowledge",hits:3,
  sourceChecks:{identifier:true,switchTime:true,citation:true,noDistractors:true},
  factsPassed:true,factChecks:4,callSeconds,callRate:144/callSeconds}));
 const r=suiteMedian("mcp",samples);
 assert.equal(r.mid.callSeconds,.2);assert.deepEqual(r.issues,[]);
 assert.match(workloadInfo({...r.mid,tool:"strato_search_knowledge",retrievalMs:10,indexMs:4,searchMs:1,hits:3}),/4\/4 source checks.*210.0 ms/);
 for(const bad of [{sourceChecks:{}},{factChecks:3},{tool:"other"},{hits:0},{retrievalVerified:false},
  {evidenceDigest:"d".repeat(64)},{sourceChecks:{...samples[0].sourceChecks,citation:false}}]){
  const altered=[{...samples[0],...bad},...samples.slice(1)];
  assert.ok(suiteMedian("mcp",altered).issues.length);
  assert.throws(()=>localMedian(r.mid,[r.mid,...altered]));
 }
 assert.match(workloadInfo({...r.mid,sourceChecks:{...r.mid.sourceChecks,citation:false}}),/failed checks: citation/);
 samples[0].factsPassed=false;
 samples[1].tokens=10;
 assert.equal(suiteMedian("mcp",samples).issues.length,3);
 assert.throws(()=>suiteMedian("rag",samples));
});

test("MoE reports configured top-k separately from cache and model residency",()=>{
 assert.match(placement({gpuLayers:41,activeExperts:4,expertCount:64}),/MoE top-4 of 64/);
 assert.match(placement({gpuLayers:41,fitLimitMiB:34350,cacheTargetMiB:2963,cacheRequestedMiB:3923,
  weightSetMiB:31387}),/cache target 2963 of 3923 MiB · weights 31387 MiB · budget 34350 MiB/);
});

test("memory admission reports the limiting pool and never forwards worker text",()=>{
 const reason="benchmark-hip-cache",a={pool:"shared",weightsMiB:31387,budgetMiB:31642,reserveMiB:4352,capMiB:0,cacheMinMiB:256};
 assert.deepEqual(benchmarkAdmission(reason,{...a,path:"private"}),a);
 assert.match(admissionMessage(reason,a),/Unified memory · automatic limit · reserve 4352 MiB · usable 31642 MiB · weights 31387 MiB · cache minimum 256 MiB · short by 1 MiB/);
 for(const bad of [{pool:"secret"},{weightsMiB:"31387"},{reserveMiB:Infinity},{capMiB:-1},{budgetMiB:1.5},{cacheMinMiB:0}])
  assert.equal(admissionMessage(reason,{...a,...bad}),"");
 assert.equal(admissionMessage(reason), "");
 assert.equal(admissionMessage("benchmark-hip-startup",a), "");
 const full={...a,pool:"gpu",cacheMinMiB:0,capMiB:31000,budgetMiB:31000};
 assert.match(admissionMessage("benchmark-hip-budget",full),/effective cap 31000 MiB.*short by 387 MiB/);
 assert.doesNotMatch(admissionMessage("benchmark-hip-budget",{...full,pool:"host",capMiB:0}),/automatic limit/);
});

test("NPU panel separates FLM installation from memlock and placement",()=>{
 const r={available:true,recipes:{flm:{state:"installable"}},models:[],memlock:{soft:8388608,low:true}};
 assert.match(npuGuidance(r),/8.0 MiB.*Install FastFlowLM/);
 assert.doesNotMatch(npuGuidance(r),/No eligible/);
 assert.equal(npuGuidance({...r,available:false}),"");
 r.memlock=null;
 r.recipes.flm.state="action_required";
 assert.match(npuGuidance(r),/manual setup/);
 r.recipes.flm.state="installed";
 r.models=[{placement:"lemonade:gpu|npu"}];
 assert.match(npuGuidance(r),/exclusively/);
 r.models[0].placement="lemonade:npu";
 assert.equal(npuGuidance(r),"");
});

test("NPU results distinguish deletion, unload, empty text and mismatched identity",()=>{
 assert.match(npuStatusMessage({status:"deleted",model:"tiny"}),/tiny.*Deleted from disk/);
 assert.match(npuStatusMessage({status:"unloaded"}),/remain on disk/);
 for(const [reason,pattern] of [["empty",/visible answer/],["placement",/placement/],["identity",/checkpoint/],
                              ["resident",/Unload/],["usage",/token counts/],["unconfirmed",/verified/]])
  assert.match(npuStatusMessage({status:"failed",reason}),pattern);
 assert.doesNotMatch(npuStatusMessage({status:"failed",reason:"private error"}),/private/);
});

test("XDNA counts retain device scope and distinguish unavailable from zero",()=>{
 const job={status:"responded",model:"qwen3-0.6b-FLM",device:"lemonade:npu",tokens:32,seconds:1.398};
 assert.match(npuStatusMessage(job),/counters unavailable/);
 for(const n of [599,0]){
  job.deviceCommands={scope:"accel0",submitted:n,completed:n};
  assert.match(npuStatusMessage(job),new RegExp("device total.*"+n+" commands submitted.*"+n+" completed"));
 }
});

import {readFileSync} from "node:fs";
import {replayPair,gpuDiagnostic,npuDiagnostic} from "./xdna-report.mjs";
const field=()=>JSON.parse(readFileSync(new URL("../../benchmarks/field/strix-halo-xdna-20261223.json",import.meta.url)));
test("local paired report recalculates the eight field trials without trusting summaries",()=>{
 const data=field();
 data.pairThroughputRatio=900;
 data.rows[0].pairMs=5;
 const r=replayPair(data);
 assert.equal(r.pair.serial.toFixed(6),"4.511333");
 assert.equal(r.pair.parallel.toFixed(6),"2.853746");
 assert.equal(r.gpuSamples+r.npuSamples,0);
 assert.equal((r.gpu.parallel/r.gpu.serial).toFixed(4),"1.0534");
 assert.equal((r.npu.parallel/r.npu.serial).toFixed(4),"1.3833");
 assert.doesNotMatch(JSON.stringify(r),/digest|qwen|900x/);
});
test("local replay rejects mismatched placement, order, calls and results",()=>{
 for(const change of [r=>r.rows.pop(),r=>r.gpu.layers=36,r=>r.npu.loaded[0].placement="lemonade:cpu",
  r=>r.rows[5].mode="parallel",r=>r.rows[3].gpu.digest="b".repeat(64),r=>r.rows[6].gpu.input++,
  r=>r.rows[1].npu.start=r.rows[1].gpu.end,r=>r.rows[7].npu.generated=65,r=>r.rows[1].gpu.start=true,
  r=>r.rows[2]=r.rows[1],r=>r.stage="failed",r=>r.schema="unknown"]){
  const data=field();change(data);
  assert.throws(()=>replayPair(data));
 }
});

test("local GPU refusal separates host memory from HIP and never echoes logs",()=>{
 const data={schema:"studio-xdna-pair-1",source:"a".repeat(40),stage:"gpu-ready",rows:[],
  status:"incomplete",npu:{ready:true},error:"ValueError"};
 assert.match(gpuDiagnostic(data),/no specific GPU error/);
 delete data.error;
 data.gpu={ready:false,model:"Qwen4-35B-A3B-Q4_K_M",reason:"budget",log:"private",
  admission:{weightsMiB:31374,budgetMiB:26014,capMiB:40960,reserveMiB:4352,
   gpuFreeMiB:114679,hostAvailableMiB:30366,shortfallMiB:9999}};
 const text=gpuDiagnostic(data);
 assert.match(text,/shortfall 5360 MiB/);
 assert.doesNotMatch(text,/private|9999/);
 assert.throws(()=>replayPair(data));
 data.gpu.admission.budgetMiB++;
 assert.throws(()=>gpuDiagnostic(data));
 data.gpu.reason="private";assert.equal(gpuDiagnostic(data),null);
 data.gpu.reason="missing-weights";assert.match(gpuDiagnostic(data),/parts/);
 data.rows.push({});assert.equal(gpuDiagnostic(data),null);
});
test("local sampled replay verifies both devices within the parallel intervals",()=>{
 const data=JSON.parse(readFileSync(new URL("../../benchmarks/field/strix-halo-xdna-sampled-20261223.json",import.meta.url)));
 data.parallelWindowsWithDeviceActivity=17;
 const r=replayPair(data);
 assert.equal(r.deviceWindows,4);
 assert.equal(r.gpuSamples+r.npuSamples,0);
 assert.equal(r.pair.parallel.toFixed(6),"2.849023");
 assert.equal(replayPair(field()).deviceWindows,null);
 data.rows[1].gpu.window.gpuBusy[0].percent=true;
 data.rows[2].npu.window.deviceCommands.completed=0;
 data.rows[4].gpu.window.finish=data.rows[4].npu.end+1;
 data.rows[7].npu.window.begin=data.rows[7].gpu.window.finish;
 assert.equal(replayPair(data).deviceWindows,0);
});

test("an unloaded FLM report gives a local load instruction without exposing the catalog",()=>{
 const data={schema:"studio-xdna-pair-1",source:"a".repeat(40),stage:"npu-ready",
  status:"incomplete",rows:[],npu:{ready:false,reason:"load-model",downloaded:["private"],loaded:[]}};
 assert.match(npuDiagnostic(data),/Load one downloaded.*lemonade:npu/);
 assert.doesNotMatch(npuDiagnostic(data),/private|Download and load/);
 assert.throws(()=>replayPair(data));
 for(const bad of [{rows:[{}]},{gpu:{}},{status:"observed"},{source:"bad"},{stage:"gpu-ready"},
  {npu:{ready:false,reason:"private"}},{npu:{ready:true,reason:"load-model"}}])
  assert.equal(npuDiagnostic({...data,...bad}),null);
});
test("MoE field rates use per-call decisions and tokens, independently of reported decode",()=>{
 const data=JSON.parse(readFileSync(new URL("../../benchmarks/field/strix-halo-xdna-moe-20261223.json",import.meta.url)));
 data.requestTiming={serialOverParallel:999};
 for(const row of data.rows)row.npu.decodeTps=999;
 const r=replayPair(data);
 assert.equal(r.moe,true);
 assert.equal(replayPair(field()).moe,false);
 assert.equal(r.deviceWindows,4);
 assert.equal(r.gpuSamples+r.npuSamples,0);
 assert.equal(r.pair.serial.toFixed(3),"6.570");
 assert.equal(r.pair.parallel.toFixed(3),"4.789");
 assert.deepEqual([r.gpuRate.serial,r.gpuRate.parallel,r.npuRate.serial,r.npuRate.parallel].map(n=>n.toFixed(2)),
                  ["40.75","40.10","35.73","28.82"]);
 data.gpu.layers=37;
 assert.throws(()=>replayPair(data));
});

test("paired chat shows catalog readiness only for explicit known states",()=>{
 for(const value of [undefined,"off","constructor",["moe"],"other"])assert.equal(pairedChatMessage(value),"");
 assert.match(pairedChatMessage("check-flm"),/load qwen3-0.6b-FLM/);
 assert.match(pairedChatMessage("warm"),/8 threads/);
 assert.match(pairedChatMessage("moe"),/Qwen4-35B-A3B.*at refresh/);
 assert.match(pairedChatMessage("dense"),/Qwen3-4B.*at refresh/);
});

test("portable Qwen downloads exclude operator-managed GGUFs",()=>{
 const native={runtime:"stratotensor-native"},llama={runtime:"llama.cpp-cpu"};
 assert.deepEqual(downloadChoices([native,llama,{...llama,operatorManaged:true},{}]),[native,llama]);
 const plan={context:4096,kvMiB:960,experts:128,activeExperts:4};
 assert.match(workloadInfo({ggufPlan:plan}), /F16 KV estimate 960 MiB.*4\/128 active experts/);
 assert.doesNotMatch(workloadInfo({ggufPlan:{...plan,kvMiB:-1}}), /KV estimate/);
});

test("GGUF results report the selected context and compare only matching cache profiles",()=>{
 const plan={context:8192,contextMin:2048,contextMax:32768,kvMiB:1360,cache:"q8_0",f16MiB:2560};
 assert.match(workloadInfo({ggufPlan:plan}), /Q8_0 KV estimate 1360 MiB at 8192 tokens.*2048–32768.*F16 estimate 2560 MiB/);
 const spec={device,model,threads:4};
 const sample={...spec,callSeconds:1,workload:"long",workloadVersion:1,budget:192,ggufPlan:plan,
  promptTokens:28,tokens:128,outputDigest:"b".repeat(64),finishReason:"eos"};
 const group=Array(4).fill(sample);
 assert.equal(localMedian(spec,group,{...sample,ggufPlan:{...plan,contextMin:4096}}),sample);
 for(const diff of [{context:1234},{contextMin:16384},{contextMax:4096},{cache:"other"},{cache:null},{kvMiB:0}]){
  assert.doesNotMatch(workloadInfo({ggufPlan:{...plan,...diff}}), /KV estimate/);
 }
 for(const ggufPlan of [undefined,{...plan,context:4096},{...plan,cache:"f16"},{...plan,kvMiB:8}]){
  const other={...sample,ggufPlan};
  assert.throws(()=>localMedian(spec,group,other), /context or KV/);
  assert.throws(()=>localMedian(spec,[sample,other,sample,sample]), /context or KV/);
  assert.deepEqual(suiteMedian("long",[sample,other,sample]).issues,["different or unverifiable context or KV cache"]);
 }
});
