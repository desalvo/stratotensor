// SPDX-License-Identifier: EUPL-1.2
import {benchmarkAdmission,inferenceDeadline} from "../shared/inference-stream.mjs";
import {pairedPanel} from "./xdna-report.mjs";
const $=id=>document.getElementById(id);
const llamaName=d=>"llama.cpp "+(d.includes(":cuda:")?"CUDA":"HIP")+(d.startsWith("llama:fit:")?" · CPU + GPU auto-fit":d.startsWith("llama:experts:")?" · MoE expert cache (experimental)":"");
const llamaChoices=m=>[...(m?.llamaDevices||[]),...(m?.fitDevices||[]),...(m?.expertDevices||[])];
export function pairedChatMessage(state){
 const messages={
  plugin:"Enable the local Lemonade NPU plugin.",
  maintenance:"Wait for NPU maintenance to finish.",
  "check-flm":"Check Lemonade and load qwen3-0.6b-FLM on the NPU.",
  "check-hip":"Check ggml HIP on gfx1151:0, the Q4_K_M weights and eight available CPUs.",
  warm:"Send one chat to Qwen3-4B or Qwen4-35B-A3B Q4_K_M with ggml HIP on gfx1151:0 and 8 threads, then refresh.",
  dense:"Qwen3-4B and Qwen3-0.6B FLM were ready at refresh. Use separate chats.",
  moe:"Qwen4-35B-A3B and Qwen3-0.6B FLM were ready at refresh. Use separate chats."
 };
 return typeof state==="string"&&Object.hasOwn(messages,state)?"Parallel GPU + NPU chat · "+messages[state]:"";
}
export function npuStatusMessage(job){
 if(job.status==="responded"){
  const c=job.deviceCommands;
  const counts=c?.scope==="accel0"&&Number.isSafeInteger(c.submitted)&&c.submitted>=0&&Number.isSafeInteger(c.completed)&&c.completed>=0;
  return job.model+" · "+job.tokens+" tokens in "+job.seconds.toFixed(3)+" s · "+job.device+" reported before and after. "+
   (counts?"XDNA device total (accel0) · "+c.submitted+" commands submitted · "+c.completed+" completed.":
     "Device counters unavailable. Run xdna_pair.py as root on the server to check activity.");
 }
 if(job.status==="deleted")return job.model+" · Deleted from disk. You can download it again.";
 if(job.status==="unloaded")return "Unloaded. The weights remain on disk.";
 if(job.status!=="failed")return "";
 const reasons=new Map([
  ["placement","Model unavailable or placement changed. Refresh and check the loaded device."],
  ["identity","The reply names a different model. Check the FLM checkpoint."],
  ["usage","Invalid answer format, stop reason or token counts. Check the Lemonade version."],
  ["empty","No visible answer within the token budget. Check the model's thinking mode."],
  ["rejected","Lemonade rejected the request. Check the lemond journal."],
  ["unreachable","No valid response from Lemonade. Check lemond.service."],
  ["resident","Model still in use. Unload it before deleting the weights."],
  ["not-removable","Only downloaded, unloaded local FLM chat models can be deleted here."],
  ["unconfirmed","Deletion could not be verified. Refresh the catalog before retrying."],
  ["catalog","The catalog changed or was unavailable. Refresh the NPU list."],
  ["worker","NPU worker unavailable. Check the plugin and Studio service logs."]
 ]);
 return reasons.get(job.reason)||"Operation failed. Check the lemond journal and refresh.";
}
export function npuGuidance(report){
 if(!report.available)return "";
 const steps=[],flm=report.recipes.flm;
 if(flm&&report.memlock?.low)
  steps.push("lemond MEMLOCK "+(report.memlock.soft/1048576).toFixed(1)+" MiB is below the 100 MiB FLM 1.0.15 check. Verify the service and container limits before loading a model.");
 if(!report.models.length){
  if(flm?.state==="installable")steps.push("Install FastFlowLM to list its local chat models.");
  else if(flm?.state==="update_required")steps.push("Update FastFlowLM to refresh its catalog.");
  else if(flm?.state==="action_required")steps.push("FastFlowLM needs manual setup. Check lemond logs.");
  else steps.push("No eligible models. Check runtime compatibility.");
 }else if(!report.models.some(m=>m.placement==="lemonade:npu"))
  steps.push("For the XDNA test, load one local chat model exclusively on NPU.");
 return steps.join(" ");
}
export function chatPreference(area,model,preferred,choices,maxThreads){
 const p=model?.chatPreference;
 if(area!=="chat"||preferred||!model?.installed||model.provider||!p||
    p.device!=="ggml:hip:gfx1151:0"||!model.ggmlDevices?.includes(p.device)||!choices.includes(p.device)||
    !Number.isSafeInteger(p.threads)||p.threads<1||!(p.threads<=maxThreads))return null;
 return p;
}
export function localProfiles(model){
 if(!model||model.provider||!model.installed||!model.devices?.includes("cpu"))return [];
 const all=[...model.devices,...(model.ggmlDevices||[]),...llamaChoices(model)];
 return [...new Set(all.filter(d=>d!=="auto"))];
}
const sourceLabels={identifier:"release ID",switchTime:"UTC time",citation:"citation",noDistractors:"obsolete ID included"};
const grounded=r=>["rag","mcp"].includes(r.workload);
const digest=s=>typeof s==="string"&&/^[a-f0-9]{64}$/.test(s);
export function sourcesVerified(r){
 return !grounded(r)||(r.retrievalVerified===true&&digest(r.evidenceDigest)&&r.hits===3&&
  (r.workload!=="mcp"||r.tool==="strato_search_knowledge")&&
  r.factChecks===4&&r.factsPassed===true&&Object.keys(sourceLabels).every(k=>r.sourceChecks?.[k]===true));
}
const matchedSources=(r,base)=>sourcesVerified(r)&&sourcesVerified(base)&&r.workload===base.workload&&
 r.workloadVersion===base.workloadVersion&&r.evidenceDigest===base.evidenceDigest;
const contextSizes=[1024,2048,4096,8192,16384,32768];
const validPlan=p=>contextSizes.includes(p?.context)&&Number.isSafeInteger(p.kvMiB)&&p.kvMiB>0&&
 [undefined,"f16","q8_0"].includes(p.cache)&&
 ((p.contextMin===undefined&&p.contextMax===undefined)||
  (contextSizes.includes(p.contextMin)&&contextSizes.includes(p.contextMax)&&p.contextMin<=p.context&&p.context<=p.contextMax));
const matchedPlan=(a,b)=>a===undefined&&b===undefined||
 validPlan(a)&&validPlan(b)&&a.context===b.context&&a.kvMiB===b.kvMiB&&(a.cache??"f16")===(b.cache??"f16");
export function localMedian(spec,samples,baseline){
 if(samples.length&&(!samples.every(r=>matchedPlan(r.ggufPlan,samples[0].ggufPlan))||
    (baseline&&!matchedPlan(baseline.ggufPlan,samples[0].ggufPlan))))throw Error("different or unverifiable context or KV cache");
 const signature=r=>JSON.stringify([r.outputDigest,r.finishReason,r.promptTokens,r.tokens]);
 if(samples.length!==4||!samples.every(r=>r.model===spec.model&&r.device===spec.device&&r.threads===spec.threads&&
   Number.isFinite(r.callSeconds)&&r.callSeconds>0&&Number.isSafeInteger(r.tokens)&&r.tokens>0&&
   Number.isSafeInteger(r.promptTokens)&&r.promptTokens>0&&/^[a-f0-9]{64}$/.test(r.outputDigest)&&
   ["eos","length"].includes(r.finishReason)&&matchedSources(r,samples[0])&&signature(r)===signature(samples[0])))throw Error("unstable or incomplete result");
 if(baseline&&(baseline.model!==spec.model||!matchedSources(baseline,samples[0])||signature(baseline)!==signature(samples[0])))throw Error("different text, stop or token counts");
 return samples.slice(1).sort((a,b)=>a.callSeconds-b.callSeconds)[1];
}
export function samplingReport(spec,verify,host,graph,ahead=[]){
 const check=(r,mode)=>r.ggmlSelection===(mode==="lookahead"?"graph":mode)&&r.ggmlMode===mode&&r.model===spec.model&&
  r.device===spec.device&&r.threads===spec.threads&&r.ggmlDecisions===r.tokens+Number(r.finishReason==="eos")&&
  Number.isSafeInteger(r.gpuLayers)&&r.gpuLayers>0&&r.gpuLayers===verify.gpuLayers;
 if(!check(verify,"verify")||host.length!==4||graph.length!==4||
     !host.every(r=>check(r,"host"))||!graph.every(r=>check(r,"graph")))throw Error("incomplete sampling or placement evidence");
 const a=localMedian(spec,host,verify),b=localMedian(spec,graph,verify);
 if(!ahead.length)return [a,b];
 if(!ahead.every(r=>check(r,"lookahead")&&[r.ggmlPasses,r.ggmlProposed,r.ggmlAccepted].every(x=>Number.isSafeInteger(x)&&x>=0)&&
    r.ggmlPasses+r.ggmlAccepted===r.ggmlDecisions-1&&r.ggmlAccepted<=r.ggmlProposed&&r.ggmlProposed<=7*r.ggmlPasses))
    throw Error("invalid multi-token verification counts");
 return [a,b,localMedian(spec,ahead,verify)];
}
const diagnostics={
 "benchmark-profile":"Invalid profile. Refresh Server models and select the model again.",
 "benchmark-device":"Device unavailable or incompatible. Refresh the plugin list and choose a listed device.",
 "benchmark-threads":"Thread count outside the current CPU limit. Refresh Server models.",
 "benchmark-missing":"Install or verify the selected model before running this task.",
 "benchmark-workload":"Unknown workload. Reload Studio and choose a supported task.",
 "benchmark-moe":"Select an installed Qwen4-35B-A3B model for the mixed-domain MoE task.",
 "benchmark-context":"This task exceeds the model context. Select a model with a longer context.",
 "benchmark-rag-off":"RAG is disabled. Enable RAG in Plugins to run this task.",
 "benchmark-mcp-off":"MCP is disabled. Enable MCP in Plugins to run the knowledge tool.",
 "benchmark-evidence":"Could not verify the benchmark sources. No generation score recorded.",
 "benchmark-busy":"Inference is busy. Wait for the active request to finish and run again.",
 "benchmark-uncertain":"Worker state unknown after an interruption. Check the inference service before retrying."
};
export function downloadChoices(models){
 return models.filter(m=>["llama.cpp-cpu","stratotensor-native"].includes(m.runtime)&&!m.operatorManaged);
}
export function workloadInfo(r){
 const parts=[r.workload||"legacy"];
 const plan=r.ggufPlan;
 if(validPlan(plan)){
  parts.push((plan.cache==="q8_0"?"Q8_0":"F16")+" KV estimate "+plan.kvMiB+" MiB at "+plan.context+" tokens");
  if(plan.contextMin!==undefined)parts.push("context range "+plan.contextMin+"–"+plan.contextMax);
  if(plan.cache==="q8_0"&&Number.isSafeInteger(plan.f16MiB)&&plan.f16MiB>=plan.kvMiB)
   parts.push("F16 estimate "+plan.f16MiB+" MiB");
  if(Number.isSafeInteger(plan.experts)&&plan.experts>0&&Number.isSafeInteger(plan.activeExperts))
   parts.push(plan.activeExperts+"/"+plan.experts+" active experts");
 }
 if(r.architecture==="MoE")parts.push("MoE · "+r.modelParts+" GGUF parts");
 if(r.shortSample&&r.workload!=="count")parts.push("short sample (<64 tokens)");
 if(Number.isFinite(r.repeatedFourGrams))parts.push("repeated 4-grams "+(100*r.repeatedFourGrams).toFixed(1)+"%");
 if(r.callRate>0)parts.push("full call "+r.callRate.toFixed(2)+" tok/s");
 if(r.promptRate>0)parts.push("prompt "+(r.estimatedPrompt?"≈ ":"")+r.promptRate.toFixed(2)+" tok/s");
 if(grounded(r)){
  parts.push(r.retrievalVerified===true?"retrieval verified":"retrieval unverified");
  const missed=Object.entries(sourceLabels).filter(([key])=>r.sourceChecks?.[key]===false).map(([,label])=>label);
  if(missed.length)parts.push("failed checks: "+missed.join(", "));
 }
 if(Number.isFinite(r.retrievalMs)){
  parts.push((r.tool||"RAG")+" "+r.retrievalMs.toFixed(2)+" ms incl. index "+r.indexMs.toFixed(2)+
   " ms and search "+r.searchMs.toFixed(2)+" ms",r.hits+" hits",r.factChecks+"/4 source checks",
   "retrieval + call "+(1000*r.callSeconds+r.retrievalMs).toFixed(1)+" ms");
 }
 return parts.join(" · ");
}
export function suiteMedian(workload,rows){
 if(rows.length!==3||!rows.every(r=>r.workload===workload&&r.workloadVersion===1&&r.budget===192&&
   Number.isInteger(r.tokens)&&r.tokens>0&&r.tokens<=r.budget&&Number.isFinite(r.callSeconds)&&r.callSeconds>0&&
   r.device===rows[0].device&&r.model===rows[0].model&&r.threads===rows[0].threads))throw Error("Incomplete workload");
 const mid=rows.slice().sort((a,b)=>a.tokens/a.callSeconds-b.tokens/b.callSeconds)[1];
 const grounded=["rag","mcp"].includes(workload);
 const issues=[];
 if(!rows.every(r=>matchedPlan(r.ggufPlan,mid.ggufPlan)))issues.push("different or unverifiable context or KV cache");
 if(rows.some(r=>r.tokens<64))issues.push("short answer");
 if(rows.some(r=>r.repeatedFourGrams>.25))issues.push("high repetition");
 if(grounded&&!rows.every(r=>matchedSources(r,mid)))issues.push("unverified or different sources or failed answer checks");
 if(!rows.every(r=>digest(r.outputDigest)&&["eos","length"].includes(r.finishReason)&&
     Number.isSafeInteger(r.promptTokens)&&r.promptTokens>0&&r.outputDigest===mid.outputDigest&&r.tokens===mid.tokens&&
     r.promptTokens===mid.promptTokens&&r.finishReason===mid.finishReason))issues.push("output varies or is unverified");
 return {mid,issues};
}
const hipErrors={
 probe:"Cannot read GPU memory. Check GPU device permissions and runtime availability.",
 cache:"Less than 256 MiB available for the extra expert cache after weights and reserves. Try full HIP/CUDA or CPU + GPU auto-fit.",
 moeplugin:"Update the matching StratoTensor ggml GPU plugin. Qwen4 requires verified expert metadata.",
 budget:"Insufficient GPU or host memory. Check the reserve and worker limit, or try CPU + GPU auto-fit.",
 weights:"The selected GGUF is missing or failed verification. Check the installed model.",
 storage:"Cannot prepare the private model copy. Check free space and permissions.",
 binary:"The GPU executable cannot start. Check the installed llama.cpp GPU plugin RPM.",
 runtime:"Cannot initialize the GPU runtime. Check ROCm or CUDA libraries and the driver.",
 hipblas:"Cannot load libhipblas.so.3. Install the matching ROCm hipBLAS runtime.",
 hipblaslt:"Cannot load libhipblaslt.so.1. Install the matching ROCm hipBLASLt runtime.",
 rocblas:"Cannot load rocBLAS or its GPU data. Check librocblas.so.5 and the gfx1151 libraries.",
 device:"The GPU worker cannot identify the selected GPU. Check device access and visibility.",
 allocation:"GPU allocation failed. Free memory for model weights, context and scratch buffers.",
 placement:"GPU placement could not be verified. No GPU rate was recorded.",
 timeout:"The GPU worker timed out during startup. Check the server journal.",
 startup:"The GPU worker exited during startup. Check the server journal for the exit status.",
 generation:"The GPU worker failed during generation. The next run will start a new worker."
};
export function admissionMessage(reason,report){
 const a=benchmarkAdmission(reason,report);
 if(!a)return "";
 const pool={shared:"Unified memory",gpu:"GPU memory",host:"Host / cgroup"}[a.pool];
 const limit=a.pool==="host"?"":a.capMiB?" · effective cap "+a.capMiB+" MiB":" · automatic limit";
 const cache=a.cacheMinMiB?" · cache minimum "+a.cacheMinMiB+" MiB":"";
 const gap=a.weightsMiB+a.cacheMinMiB-a.budgetMiB;
 const shortfall=gap>0&&a.budgetMiB>0?" · short by "+gap+" MiB":"";
 return " · "+pool+limit+" · reserve "+a.reserveMiB+" MiB · usable "+a.budgetMiB+
  " MiB · weights "+a.weightsMiB+" MiB"+cache+shortfall;
}
export function phaseTiming(r){
 const fields=[];
 if(Number.isSafeInteger(r.gpuSyncs)){
  fields.push(r.gpuSyncs+" syncs",r.gpuFused+" fused FFNs",r.gpuPipeline+" pipelined kernels",
              r.gpuGraphRuns+" graph runs");
  if(r.gpuPrefillFused)fields.push(r.gpuPrefillFused+" prefill FFN tiles ("+r.gpuPrefillPositions+" layer positions)");
  if(r.gpuFP32||r.gpuINT8||r.gpuWMMA)fields.push("FP32 "+r.gpuFP32,"INT8 "+r.gpuINT8,"WMMA "+r.gpuWMMA,
    r.gpuChecks+" calibration checks",r.gpuRejected+" rejections");
  if(r.gpuOctUsed||r.gpuStageQuadUsed||r.gpuStageWideUsed)
    fields.push("FP32 hybrid "+r.gpuOctUsed+" oct / "+r.gpuStageQuadUsed+" staged quad / "+r.gpuStageWideUsed+" staged wide");
  if(r.gpuReuseUsed||r.gpuQuadUsed||r.gpuStageUsed)
    fields.push("FP32 inputs "+r.gpuReuseUsed+" reuse / "+r.gpuQuadUsed+" quad / "+r.gpuStageUsed+" staged ("+r.gpuStageSingle+" single)");
  if(r.gpuFastUsed||r.gpuWideUsed||r.gpuSharedUsed)
    fields.push("FP32 retained "+r.gpuFastUsed+" fast / "+r.gpuWideUsed+" wide / "+r.gpuSharedUsed+" shared");
  if(Number.isSafeInteger(r.gpuAttentionThreads)&&Number.isFinite(r.gpuAttentionPrefillMs)&&Number.isFinite(r.gpuAttentionDecodeMs))
   fields.push("CPU attention "+(r.gpuAttentionThreads?r.gpuAttentionThreads+" threads":"serial")+
    (r.gpuAttentionTiled?" AVX2":"")+" · prefill "+r.gpuAttentionPrefillMs.toFixed(1)+" ms · decode "+r.gpuAttentionDecodeMs.toFixed(1)+" ms");
  if(r.gpuGraphFailures)fields.push("graph fallback");
  if(r.gpuIntervals&&Number.isFinite(r.gpuEventMs))fields.push("GPU events "+r.gpuEventMs.toFixed(2)+" ms");
 }
 if(typeof r.nativeBpe==="boolean"&&Number.isFinite(r.encodeMs)&&Number.isFinite(r.detokenizeMs))
  fields.push((r.nativeBpe?"resident":"one-shot")+" BPE","encode "+r.encodeMs.toFixed(2)+" ms","detokenize "+r.detokenizeMs.toFixed(2)+" ms");
 if(Number.isSafeInteger(r.ggmlBlocks)&&r.ggmlBlocks>0&&[512,1024].includes(r.ggmlTile))
  fields.push("prefill "+r.ggmlBlocks+" × up to "+r.ggmlTile+" tokens");
 if(r.ggmlVector===true)fields.push("vector argmax");
 if(r.ggmlKV)fields.push("KV "+r.ggmlKV+(r.ggmlReset?" (reset)":""));
 if(r.ggmlWarmupMs>0)fields.push("worker warmup "+r.ggmlWarmupMs.toFixed(1)+" ms once");
 if(r.ggmlTransitions||r.ggmlNeural)fields.push("transitions "+r.ggmlTransitionKept+"/"+r.ggmlTransitions,
  "neural "+r.ggmlNeuralKept+"/"+r.ggmlNeural);
 if(Number.isFinite(r.prefillCallMs)&&Number.isFinite(r.firstMs)){
  const ms=v=>v.toFixed(2)+" ms";
  if(Number.isFinite(r.tokenizeMs)&&Number.isFinite(r.prepareMs))
   fields.push("tokenize "+ms(r.tokenizeMs),"prepare "+ms(r.prepareMs));
  fields.push("prefill call "+ms(r.prefillCallMs),"first decision "+ms(Math.max(0,r.firstMs-r.prefillCallMs)));
  if(r.specPasses>0&&Number.isFinite(r.specTimeMs)&&Number.isFinite(r.draftTimeMs)){
   fields.push("proposals "+ms(r.draftTimeMs),"verified blocks "+ms(r.specTimeMs),
               "cost pauses "+r.costStops);
   if(r.plainPasses>0&&Number.isFinite(r.plainTimeMs)&&r.specTimeMs>0)
    fields.push("plain "+ms(r.plainTimeMs/r.plainPasses)+"/decision",
                "block "+ms(r.specTimeMs/(r.specPasses+r.ggmlAccepted))+"/decision");
  }
 }
 return fields.map(field=>" · "+field).join("");
}
export function placement(r){
 const fields=[];
 if(r.gpuLayers>0){
  fields.push(r.totalLayers?r.gpuLayers+"/"+r.totalLayers+" layers":r.gpuLayers+" layers on GPU");
  if(r.expertCacheMiB>0&&r.hostExpertMiB>0)
   fields.push(r.expertCacheMiB+" MiB GPU cache for "+r.hostExpertMiB+" MiB host experts");
  else if(r.totalLayers&&r.fitLimitMiB>0)fields.push("auto-fit "+r.fitLimitMiB+" MiB");
  if(r.cacheTargetMiB>0&&r.cacheRequestedMiB>=r.cacheTargetMiB)
   fields.push("cache target "+r.cacheTargetMiB+" of "+r.cacheRequestedMiB+" MiB · weights "+r.weightSetMiB+" MiB · budget "+r.fitLimitMiB+" MiB");
  if(r.activeExperts>0&&r.expertCount>=r.activeExperts)
   fields.push("MoE top-"+r.activeExperts+" of "+r.expertCount+" routed experts");
  if(Number.isFinite(r.gpuModelMiB)&&r.gpuModelMiB>0)fields.push(r.gpuModelMiB.toFixed(1)+" MiB model buffer");
 }
 if(Number.isSafeInteger(r.llamaBatchThreads)&&r.llamaBatchThreads>0)fields.push("prompt CPU threads "+r.llamaBatchThreads);
 if(Number.isFinite(r.llamaPromptMs)&&r.llamaPromptMs>0)fields.push("prompt "+r.llamaPromptMs.toFixed(1)+" ms");
 if(Number.isFinite(r.llamaDecodeRate)&&r.llamaDecodeRate>0)fields.push("decode "+r.llamaDecodeRate.toFixed(2)+" tokens/s");
 return fields.map(field=>" · "+field).join("");
}
export function serverModels(show,reset,active){
 let token="",admin=false,catalog=null,pending=false,poll=0;
 const chat=$("chat-engine"),bench=$("bench-engine");
 const controls=["chat","bench"];
 const cpuContext="cpucontext:hip:gfx1151:0";
 const draftDevice="draft:hip:gfx1151:0",contextDevice="context:hip:gfx1151:0",prefetchDevice="prefetch:hip:gfx1151:0";
 const cooperative=device=>device===cpuContext||device===draftDevice||device===contextDevice||device===prefetchDevice;
 const threaded=d=>["cpu","native:cpu","native:digit16"].includes(d)||d.startsWith("llama:")||d.startsWith("ggml:");
 const profile=area=>({model:$(area+"-engine").value,device:$(area+"-device").value,threads:cooperative($(area+"-device").value)?8:threaded($(area+"-device").value)?Number($(area+"-threads").value):0});
 const simultaneous=document.createElement("button");
 simultaneous.type="button";simultaneous.hidden=true;
 simultaneous.textContent="Run CPU + GPU + NPU";
 $("compare-run").after(simultaneous);
 function mixed(){
  const gpu=catalog?.models.find(m=>m.id===catalog.default)?.devices.find(d=>/^(hip|cuda):/.test(d)&&(catalog.defaultDevice==="cpu"||catalog.defaultDevice===d));
  const npu=catalog?.models.find(m=>m.id===$("compare-engine").value&&m.devices.includes(m.provider+":npu"))?.id;
  simultaneous.hidden=!(admin&&gpu&&npu);
  return {gpu,npu};
 }
 $("compare-engine").addEventListener("change",mixed);
 simultaneous.onclick=async()=>{
  if(pending||active())return;
  const {gpu,npu}=mixed(),out=$("compare-result");
  if(!gpu||!npu||!confirm("Send three independent counting requests? "+catalog.default+" on CPU and "+gpu+", plus "+npu+" on its reported NPU."))return;
  lock(true);
  try{
   out.textContent="Measuring concurrent requests…";
   const r=await call({action:"simultaneous",gpu,npu});
   out.textContent=r.results.map(v=>v.device+" "+(v.tokens/v.seconds).toFixed(2)+" tokens/s").join(" · ")+" · "+r.requestsPerSecond.toFixed(2)+" requests/s · request overlap "+r.overlapSeconds.toFixed(3)+" s · "+r.gpuProjections+" GPU projections · NPU placement reported by provider";
  }catch(e){out.textContent=e.message;}finally{lock(false);}
 };
 function interrupted(error){
  // WebKit can abort either fetch itself or the subsequent response body read.
  return error instanceof TypeError||["AbortError","TimeoutError","NetworkError"].includes(error?.name)||
   /fetch (?:is |was )?aborted|load failed|network connection was lost/i.test(error?.message||"")||error?.retry;
 }
 function projectionTimes(r){
  if(!Number.isFinite(r.uploadMs)||!Number.isFinite(r.computeReturnMs))return "";
  const prefix=(r.mappedInput?" · mapped input ":" · activation upload ")+r.uploadMs.toFixed(1)+" ms"+
   (Number.isFinite(r.waveLaunches)?" · wave32 "+r.waveLaunches+"/"+r.gpuLaunches:"");
  if(r.mappedOutput&&Number.isFinite(r.submitMs)&&Number.isFinite(r.waitMs))
   return prefix+" · lane8 "+r.lane8Launches+" · submit "+r.submitMs.toFixed(1)+" ms · host wait "+Math.max(0,r.waitMs-r.submitMs).toFixed(1)+" ms · host copy "+Math.max(0,r.computeReturnMs-r.waitMs).toFixed(1)+" ms";
  if(r.mappedOutput&&Number.isFinite(r.waitMs))
   return prefix+" · mapped output · launch + sync "+r.waitMs.toFixed(1)+" ms · host copy "+Math.max(0,r.computeReturnMs-r.waitMs).toFixed(1)+" ms";
  return prefix+" · kernel + readback "+r.computeReturnMs.toFixed(1)+" ms";
 }
 async function benchmark(profile,remember=false,resumeId="",workload=$("bench-workload").value){
  profile={...profile,workload};
  const id=resumeId||crypto.randomUUID().replaceAll("-","");
  const started=Date.now(),session=token;
  let action=resumeId?"benchmark-status":"benchmark-start",failures=0;
  if(remember)try{sessionStorage.setItem("strato.benchmark",id);}catch{}
  while(Date.now()-started<(resumeId?630000:inferenceDeadline(profile)+30000)){
   if(session!==token)throw Error("Session changed.");
   try{
    const r=await call(action==="benchmark-start"?{action,id,profile}:{action,id});
    if(!r.pending){
     if(!resumeId&&r.workload&&r.workload!==workload)throw Error("Server returned a different workload.");
     if(remember)try{sessionStorage.removeItem("strato.benchmark");}catch{}
     return r;
    }
    action="benchmark-status";failures=0;
   }catch(e){
    if(!interrupted(e)){
     if(remember)try{sessionStorage.removeItem("strato.benchmark");}catch{}
     throw e;
    }
    if(++failures>=8)throw Error(remember?"Connection interrupted. Reload to retrieve this benchmark.":"Connection interrupted during comparison.");
   }
   if(remember)$("bench-result").textContent=(failures?"Reconnecting · attempt "+failures:"Benchmark running")+" · "+Math.floor((Date.now()-started)/1000)+" s";
   await new Promise(resolve=>setTimeout(resolve,failures?Math.min(5000,500*2**(failures-1)):700));
  }
  throw Error("Benchmark timed out. Check the model service.");
 }
 async function call(data){
  const res=await fetch("/api/v1/server/models",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
    body:JSON.stringify(data),credentials:"omit",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(data.action.startsWith("web-")?20000:data.action.startsWith("benchmark-")?25000:245000)});
  if(!res.ok&&data.action.startsWith("web-"))throw Error("Web request failed ("+res.status+"). Check settings, public URL and supported content.");
  if(!res.ok&&data.action.startsWith("benchmark-")){
   if([408,502,504].includes(res.status))throw Object.assign(Error("Gateway unavailable"),{retry:true});
   if(res.status===404)throw Error("Benchmark expired or server restarted. Run it again.");
   if(res.status===401)throw Error("Session expired. Sign in again.");
   const failure=await res.json().catch(()=>({})),reason=failure?.error;
   if(typeof reason==="string"&&Object.hasOwn(diagnostics,reason))throw Error(diagnostics[reason]+" ("+reason+")");
   if(res.status===429)throw Object.assign(Error("Server busy. Wait for the active request to finish."),{retry:true});
   if(res.status===409)throw Error("The benchmark profile changed. Start a new run.");
   if(typeof reason==="string"&&reason.startsWith("benchmark-hip-")&&Object.hasOwn(hipErrors,reason.slice(14)))
    throw Error("GPU · "+hipErrors[reason.slice(14)]+admissionMessage(reason,failure.admission)+" ("+reason+")");
   if(reason==="benchmark-load")throw Error("Profile selection or model loading failed (HTTP "+res.status+"). Check installation, threads and free memory.");
   if(reason==="benchmark-generation")throw Error("Tokenization or generation failed (HTTP "+res.status+").");
   throw Error(({400:"Invalid benchmark request (HTTP 400). Reload Studio and verify the installed server version.",503:"Worker unavailable during load or generation."})[res.status]||"Benchmark HTTP "+res.status);
  }
  if(!res.ok)throw Error(({400:"Unsupported model, device or settings. Import requires a compatible public single-file GGUF up to 1 GiB (16 imports maximum).",401:"Please sign in again.",403:"Administrator access required.",429:"Server busy. Retry when the current request finishes.",503:"Could not load or verify this model. Check storage, network access and server logs."})[res.status]||"Model service unavailable.");
  return res.json();
 }
 const clearPair=pairedPanel($("pair-report"),$("pair-result"),()=>admin&&token);
 let npuTimer,npuEpoch=0;
 const npuStatus=$("npu-status"),npuChoices=$("npu-choices");
 async function npuPanel(operation,name){
  if(!admin||!token||pending)return;
  if(operation){
   const consent=operation==="install"?"Install or update the FastFlowLM backend from Lemonade’s configured source? Review its license and system requirements.":
    operation==="verify"?"Run a fixed counting prompt on "+name+" and check its reported device before and after generation?":
    operation==="unload"?"Unload "+name+" for all users and keep the weights on disk?":
    operation==="delete"?"Delete the local weights of "+name+" from this server for all users? You will need to download them again.":
    (operation==="download"?"Download and load ":"Load ")+name+" on the server? Review the model license. This may evict other workloads.";
   if(!confirm(consent))return;
  }
  clearTimeout(npuTimer);const epoch=++npuEpoch,session=token;
  const valid=()=>epoch===npuEpoch&&token===session&&admin;
  const inspect=$("npu-inspect");
  inspect.disabled=true;npuChoices.replaceChildren();
  npuStatus.textContent=operation?"Requesting "+operation+"…":"Checking Lemonade…";
  const button=(label,op,id)=>{
   const node=document.createElement("button");node.type="button";node.textContent=label;
   node.onclick=()=>npuPanel(op,id);return node;
  };
  async function poll(){
   try{
    if(!valid())return;
    const job=await call({action:"npu-status"});
    if(!valid())return;
    if(job.status==="running"){
     npuStatus.textContent="Lemonade is working. You can leave this page and check again.";
     npuTimer=setTimeout(poll,3000);return;
    }
    const report=await call({action:"npu-inspect"});
    if(!valid())return;
    const rows=Object.entries(report.recipes);
    npuStatus.textContent=[npuStatusMessage(job),
     report.available?"AMD NPU · "+report.family:"AMD NPU unavailable. Check /dev/accel, service permissions, driver and firmware.",
     ...rows.map(([key,r])=>key+" · "+r.backend+" · "+r.state),
     npuGuidance(report)].filter(Boolean).join(" | ");
    if(["installable","update_required","update_available"].includes(report.recipes.flm?.state))
     npuChoices.append(button("Install or update FastFlowLM","install","flm"));
    for(const item of report.models){
     const line=document.createElement("div");line.className="entry";
     const label=document.createElement("span");
     label.textContent=item.id+" · "+item.recipe+" · "+(item.placement||(item.downloaded?"On disk":"Available"));
     line.append(label);
     if(!item.placement){
      line.append(button(item.downloaded?"Load":"Download and load",item.downloaded?"load":"download",item.id));
      if(item.downloaded&&item.recipe==="flm")line.append(button("Delete from disk","delete",item.id));
     }
     else if(item.placement.split(":")[1].split("|").includes("npu"))line.append(button("Test inference","verify",item.id),button("Unload","unload",item.id));
     npuChoices.append(line);
    }
    if(job.status!=="idle")await refresh();
   }catch(e){if(valid())npuStatus.textContent=e.message+" Check lemond.service and refresh.";}
   finally{if(valid())inspect.disabled=false;}
  }
  try{
   if(operation)await call({action:"npu-manage",operation,name});
   await poll();
  }catch(e){if(valid()){inspect.disabled=false;npuStatus.textContent=e.message;}}
 }
 $("npu-inspect").onclick=()=>npuPanel();
 function defaultLabel(limit){
  $("reply-length").options[0].textContent="Server · "+limit;
 }
 $("gpu-limit-form").onsubmit=async event=>{
  event.preventDefault();
  const input=$("gpu-limit"),status=$("gpu-limit-status"),session=token;
  if(!admin||pending||!input.reportValidity())return;
  input.disabled=true;
  try{
   const r=await call({action:"set-gpu-limit",limitMiB:input.valueAsNumber});
   if(session!==token)return;
   status.textContent="Saved · "+(r.capMiB?r.capMiB+" MiB":"automatic")+" effective ceiling for new loads. Restart Studio to resize the startup worker.";
   await refresh();
  }catch(e){status.textContent=e.message;}finally{input.disabled=false;}
 };
 $("chat-default-form").onsubmit=async event=>{
  event.preventDefault();
  if(!admin||pending)return;
  const input=$("chat-default-tokens"),status=$("chat-default-status");
  if(!input.reportValidity())return;
  input.disabled=true;
  try{
   const r=await call({action:"set-chat-options",outputTokens:input.valueAsNumber});
   defaultLabel(r.outputTokens);
   status.textContent="Saved · "+r.outputTokens+" tokens from the next message.";
  }catch(e){status.textContent=e.message;}finally{input.disabled=false;}
 };
 function lock(value){
  pending=value;simultaneous.disabled=value;
  for(const node of document.querySelectorAll("#server-models button,#run-benchmark,#bench-suite,#bench-workload,#native-race,#ggml-race,#local-race,#use-winner,#compare-run,#compare-engine,#bench-engine,#bench-device,#bench-threads"))node.disabled=value;
 }
 function devices(area,preferred){
  const node=$(area+"-device"),model=catalog.models.find(m=>m.id===$(area+"-engine").value);
  const choices=[...(model?.devices||["cpu"])];
  choices.push(...(model?.ggmlDevices||[]));
  if(area==="chat"){
   choices.push(...llamaChoices(model));
   if(["Qwen3-4B-Q4_K_M","Qwen4-35B-A3B-Q4_K_M"].includes(model?.id)&&model.draftDevice===draftDevice)choices.push(draftDevice);
   if(model?.cpuContextDevice===cpuContext&&choices.includes("ggml:hip:gfx1151:0"))choices.push(cpuContext);
   if(choices.includes(draftDevice)&&model.contextDevice===contextDevice)choices.push(contextDevice);
   if(choices.includes(draftDevice)&&model.prefetchDevice===prefetchDevice)choices.push(prefetchDevice);
  }
  if(area==="bench"){
   const local=llamaChoices(model),peer=$("compare-engine"),old=peer.value;
   choices.push(...local);
   const peers=catalog.models.filter(m=>m.provider&&m.installed);
   peer.replaceChildren(...local.map(d=>new Option(llamaName(d)+" · same GGUF · "+d.slice(6),d)),
    ...peers.map(m=>new Option(m.id+" · "+m.devices[0],m.id)));
   if([...peer.options].some(o=>o.value===old))peer.value=old;
   mixed();
   $("compare-result").textContent=local.length?"":model?.llamaDevices?
    "Install a matching llama.cpp GPU plugin and refresh Server models.":
    peers.length?"":"Configure a local comparison provider and refresh Server models.";
   $("local-race").hidden=localProfiles(model).length<2;
   $("native-race").hidden=!choices.some(d=>/^(hip|cuda):/.test(d));
   $("use-winner").hidden=true;
   $("race-result").textContent="";
  }
  if(area==="chat"&&catalog.adaptive&&model?.id===catalog.default)choices.unshift("auto");
  node.replaceChildren(...choices.map(d=>new Option(d===cpuContext?"GPU answer + CPU message selection (local)":d===prefetchDevice?"GPU + NPU · adaptive incremental draft (experimental)":d===contextDevice?"GPU answer + NPU context summary (local, experimental)":d===draftDevice?"GPU + NPU · verify FLM draft (experimental, up to two GPU runs)":d.startsWith("ggml:")?"StratoTensor · ggml "+(model?.architecture==="MoE"?"MoE · ":"")+d.split(":")[1].toUpperCase()+" · "+d.slice(5):d.startsWith("llama:")?llamaName(d)+" · "+d.slice(6):d==="auto"?"Auto · startup winner":d==="native:digit16"?"StratoTensor CPU · digit16 (+3.02 GiB, experimental)":d==="native:cpu"?"StratoTensor CPU · block (experimental)":d==="cpu"?(model?.runtime?"llama.cpp CPU":"CPU"):model?.provider?d+" (provider reported)":/^(hip|cuda):/.test(d)?"StratoTensor · "+d+" + CPU · experimental":d,d)));
  const suggested=chatPreference(area,model,preferred,choices,catalog.maxThreads);
  if(suggested)$("chat-threads").value=String(suggested.threads);
  node.value=[preferred,suggested?.device,choices.includes("auto")?"auto":model?.runtime?"cpu":catalog.defaultDevice,choices[0]].find(d=>choices.includes(d));
  if(area==="bench"){describeTask();$("ggml-race").hidden=model?.architecture==="MoE"||!node.value.startsWith("ggml:");}
  if(cooperative(node.value))$(area+"-threads").value="8";
  $(area+"-threads").parentElement.hidden=!threaded(node.value);
 }
 for(const area of controls)$(area+"-device").onchange=()=>devices(area,$(area+"-device").value);
 function describeTask(){
  const moe=catalog?.models.find(m=>m.id===bench.value)?.architecture==="MoE";
  const value=$("bench-workload").value;
  $("workload-note").textContent=({
   count:"Repetitive smoke test only. Avoid using it to predict chat speed.",
   rag:"Requires RAG. Tests keyword retrieval and generation from the three highest-ranked records.",
   mcp:"Requires MCP. Runs strato_search_knowledge through a local MCP session on the same records as RAG.",
   moe:moe?"MoE model selected. Run all tasks with the same placement.":"Select Qwen4-35B-A3B-Q4_K_M under Model. Try llama.cpp CPU + GPU auto-fit.",
   analysis:"Investigate a five-day transfer backlog with competing deadlines.",
   italian:"Adapt a museum announcement for families and school staff.",
   long:"Review a long incident log, reconcile conflicting instructions and calculate transfer margins.",
   code:"Repair and test an out-of-order sensor merge."
  })[value];
 }
 $("bench-workload").onchange=describeTask;
 bench.onchange=()=>devices("bench");
 function choose(id){
  if(active())return;
  chat.value=id;devices("chat");
  reset();show("chat");
  $("native-prompt").focus();
 }
 const gb=n=>(n/1e9).toFixed(2)+" GB";
 function monitor(job){
  clearTimeout(poll);
  const el=$("qwen-progress");
  if(!job?.model){el.textContent="";return;}
  if(job.status==="running"){
   el.textContent=job.model+" · "+(job.phase||"starting")+" · "+gb(job.received||0)+" / ~"+gb(job.total)+(job.parts?" · file "+job.part+"/"+job.parts:"");
   poll=setTimeout(pollStatus,5000);
  }else el.textContent=job.model+" · "+(job.message||"Verified and installed");
 }
 async function pollStatus(){
  if(!token)return;
  if(!pending){
   try{
    const data=await call({action:"list"});
    if(!pending){if(data.download?.status==="running")monitor(data.download);else render(data);return;}
   }catch{ /* Generation can temporarily hold the server lock. */ }
  }
  poll=setTimeout(pollStatus,5000);
 }
 async function removeModel(model){
  if(pending||active()){$("engine-message").textContent="Finish the current operation first.";return;}
  if(!confirm("Delete "+model.id+" from shared server storage for all users? This cannot be undone. Saved chats will remain."))return;
  lock(true);
  try{
   const data=await call({action:"remove",model:model.id});
   if(chat.value===model.id)reset();
   render(data);$("engine-message").textContent="Removed · "+model.id;
  }catch(e){$("engine-message").textContent=e.message;}finally{lock(false);}
 }
 async function download(model){
  if(pending||model.installed)return;
  if(catalog.download?.status==="running"&&model.downloadBytes){$("engine-message").textContent="A download is already running.";return;}
  if(!confirm("Download "+model.id+" from "+model.source+" to shared server storage? "+(model.downloadBytes?"About "+gb(model.downloadBytes)+" in "+model.parts+" file(s). ":"")+"Review the model license before use."))return;
  lock(true);$("engine-message").textContent="Downloading and checking SHA-256 · "+model.id;
  try{
   const data=await call({action:"download",model:model.id});
   render(data);$("engine-message").textContent=data.download?.model===model.id?"":"Verified and installed · "+model.id;
  }catch(e){$("engine-message").textContent=e.message;}finally{lock(false);}
 }
 function picker(data){
  const models=downloadChoices(data.models);
  const size=$("qwen-size"),quant=$("qwen-quant"),get=$("qwen-get");
  $("qwen-picker").hidden=!admin||!models.length;
  if(!admin||!models.length)return;
  const family=m=>m.id.slice(0,m.id.lastIndexOf("-Q"));
  const old=size.value;
  size.replaceChildren(...Array.from(new Set(models.map(family)),v=>new Option(v,v)));
  if(models.some(m=>family(m)===old))size.value=old;
  const current=()=>models.find(m=>m.id===quant.value);
  quant.onchange=()=>{get.textContent=current()?.installed?"New chat":"Download to server";};
  size.onchange=()=>{
   const before=quant.value;
   quant.replaceChildren(...models.filter(m=>family(m)===size.value).map(m=>new Option(m.id.slice(size.value.length+1)+(m.downloadBytes?" · ~"+gb(m.downloadBytes):"")+(m.installed?" · installed":""),m.id)));
   if([...quant.options].some(o=>o.value===before))quant.value=before;
   quant.onchange();
  };
  size.onchange();
  get.onclick=()=>{
   const model=current();
   if(!model.installed)return download(model);
   if(!$("native-history").childElementCount||confirm("Start a new chat?"))choose(model.id);
  };
 }
 function render(data){
  catalog=data;
  $("gpu-server-settings").hidden=!admin||!data.memory;
  if(admin&&data.memory){
   const m=data.memory;
   if(document.activeElement!==$("gpu-limit"))$("gpu-limit").value=m.requestedMiB??0;
   $("gpu-pools").textContent=[...(m.pools||[]).map(p=>p.device+(p.unified?" · unified memory":" · dedicated VRAM")),
    "Base reserve "+m.reserveMiB+" MiB",
    ...(m.moeExtraMiB?["MoE reserve "+(m.reserveMiB+m.moeExtraMiB)+" MiB total (+"+m.moeExtraMiB+" MiB)"]:[]),...(m.operatorMiB?["Operator ceiling "+m.operatorMiB+" MiB"]:[])].join(" | ");
  }
  if(data.outputTokens){
   defaultLabel(data.outputTokens);
   $("chat-server-settings").hidden=!admin;
   $("chat-default-tokens").value=data.outputTokens;
  }
  $("npu-admin").hidden=!admin||!data.lemonadeConfigured;
  picker(data);monitor(data.download);
  for(const area of controls){
   const select=$(area+"-engine"),threads=$(area+"-threads");
   const before=select.value,n=Number(threads.value);
   select.replaceChildren(...data.models.filter(m=>m.installed).map(m=>new Option(m.id,m.id)));
   select.value=[...select.options].some(o=>o.value===before)?before:data.default;
   threads.replaceChildren(...Array.from({length:data.maxThreads},(_,i)=>new Option(String(i+1),String(i+1))));
   threads.value=String(n&&n<=data.maxThreads?n:data.threads);
   $(area+"-profile").hidden=false;
   devices(area,before===select.value?$(area+"-device").value:null);
  }
  const list=$("engine-list");list.replaceChildren();
  const note=document.createElement("p");
  note.textContent=["CPU · "+data.maxThreads+" available threads",...(data.detected||[]).map(d=>"Detected · "+d),...(data.warnings||[])].join(" | ");
  list.append(note);
  const pairing=pairedChatMessage(data.pairedChat);
  if(pairing){
   const help=document.createElement("p");
   help.textContent=pairing;
   list.append(help);
  }
  if(Array.isArray(data.gpuPlugins)){
   const plugins=document.createElement("p");
   plugins.textContent="GPU plugins · "+(data.gpuPlugins.join(" · ")||"None installed");
   list.append(plugins);
   if(admin)for(const api of ["hip","cuda"]){
    if(!data.pluginVendors?.includes(api))continue;
    const missing=["ggml-"+api,"native-"+api,"llamacpp-"+api].filter(id=>!data.gpuPlugins.includes(id));
    if(!missing.length)continue;
    const box=document.createElement("details"),title=document.createElement("summary");
    title.textContent="Install "+(api==="hip"?"AMD HIP":"NVIDIA CUDA")+" plugins";
    box.append(title);
    for(const id of missing){
     const line=document.createElement("p"),cmd=document.createElement("code");
     line.textContent=id.startsWith("ggml")?"StratoTensor · ggml direct · chat and benchmarks · ":id.startsWith("native")?"StratoTensor · chat and benchmarks · ":"llama.cpp · chat and benchmarks · ";
     cmd.textContent="dnf install --refresh stratotensor-plugin-"+id;
     line.append(cmd);box.append(line);
    }
    const note=document.createElement("p");
    note.textContent="Run the chosen command as administrator on the server with the "+
      (api==="hip"?"ROCm 7.2":"CUDA 13.1")+" repository enabled. Refresh this list after installation. Restart Studio after an upgrade.";
    box.append(note);list.append(box);
   }
  }
  if(data.pluginRPM&&Array.isArray(data.npuPlugins)){
   const line=document.createElement("p");
   line.textContent="NPU plugins · "+(data.npuPlugins.join(" · ")||"None installed");
   list.append(line);
   if(admin&&!data.npuPlugins.includes("lemonade")){
    const cmd=document.createElement("code");
    cmd.textContent="dnf upgrade --refresh stratotensor-release-early && dnf install --refresh --best stratotensor-plugin-npu-lemonade";
    list.append(cmd);
   }
   if(admin){
    const help=document.createElement("p");
    help.textContent=data.lemonadeConfigured?"Open Manage AMD NPU above to inspect available models.":"After installing the plugin, restart Studio to connect to the local lemond service.";
    list.append(help);
   }
  }
  if(data.memory?.cards?.length||data.memory?.loads?.length){
   const fmt=v=>v==null?"?":(v/2**30).toFixed(2)+" GiB";
   const m=data.memory,line=document.createElement("p");
   line.textContent=["GPU reserve "+m.reserveMiB+" MiB · per worker "+(m.capMiB?m.capMiB+" MiB ceiling":"automatic"),
    ...m.cards.map(c=>c.node+" · VRAM "+fmt(c.vramUsed)+" / "+fmt(c.vramTotal)+" · outside native workers ≈ "+fmt(c.vramOutsideWorkers)+" · GTT "+fmt(c.gttUsed)+" · busy "+(c.busy??"?")+"%"),
    ...m.loads.map(v=>[v.model,v.device,v.bufferMiB!=null?v.bufferMiB.toFixed(1)+" MiB model buffer":
      (v.weights!=null?"weights "+fmt(v.weights)+" · workspace "+fmt(v.workspace)+" · ":"")+
      "free before load "+fmt(v.freeBytes)+" · budget "+v.budgetMiB+" MiB"].filter(Boolean).join(" · "))].join(" | ");
   list.append(line);
  }
  for(const model of data.models){
   if(model.downloadBytes&&!model.installed&&!(admin&&model.partial))continue;
   const row=document.createElement("div");row.className="entry";
   const info=document.createElement("div"),name=document.createElement("strong"),status=document.createElement("small");
   name.textContent=model.id;name.style.overflowWrap="anywhere";
   status.textContent=model.installed?(model.provider?"Provider · ":"Installed · ")+model.devices.join(", "):admin?"Available from Hugging Face":"Ask an administrator to install";
   if(model.operatorManaged)status.textContent+=" · Operator-managed GGUF · "+model.parts+" file(s) · "+gb(model.installedBytes);
   if(model.ggmlDevices?.length)status.textContent+=" · "+model.ggmlDevices.join(" · ");
   if(model.architecture==="MoE")status.textContent+=" · MoE · "+model.parts+" GGUF files · "+gb(model.installedBytes??model.downloadBytes)+(model.installedBytes?" installed":" total")+
    (model.capMiB&&(model.installedBytes??model.downloadBytes)>model.capMiB*1048576?" · GPU limit below model size (Settings)":"");
   if(llamaChoices(model).length)status.textContent+=" · "+llamaChoices(model).map(llamaName).join(" · ");
   if(model.runtime)status.textContent+=" · "+model.runtime+" (included)";
   info.append(name,status);row.append(info);
   const actions=document.createElement("div");actions.className="actions";
   const button=(label,fn)=>{const b=document.createElement("button");b.type="button";b.textContent=label;b.onclick=fn;actions.append(b);};
   if(model.installed){
    button("New chat",()=>{
     if(active()){$("engine-message").textContent="Finish generation first.";return;}
     if($("native-history").childElementCount&&!confirm("Start a new chat?"))return;
     choose(model.id);
    });
    button("Benchmark",()=>{bench.value=model.id;devices("bench");show("benchmarks");});
   }else if(admin)button("Download to server",()=>download(model));
   if(admin&&model.removable)button(model.partial?"Delete partial download":"Delete from server",()=>removeModel(model));
   const link=document.createElement("a");link.href="https://huggingface.co/"+model.source;link.target="_blank";link.rel="noopener noreferrer";link.textContent="Model card";
   if(model.source)actions.append(link);row.append(actions);list.append(row);
  }
 }
 $("compare-run").onclick=async()=>{
  if(pending)return;
  const first=profile("bench"),out=$("compare-result");
  const id=$("compare-engine").value;
  const local=llamaChoices(catalog.models.find(m=>m.id===first.model)).includes(id);
  const peer=catalog.models.find(m=>m.id===id&&m.provider);
  if(!local&&!peer)return;
  if(local?first.device===id:first.model===id){out.textContent="Select a different comparison device or model.";return;}
  const second=local?{model:first.model,device:id,threads:Number($("bench-threads").value)}:
   {model:peer.id,device:peer.devices[0],threads:0};
  if(!confirm(local?"Compare "+first.device+" with "+llamaName(id)+" using the same GGUF?":
   "Compare "+first.model+" with "+second.model+"? Check the checkpoint, quantization and device on both servers."))return;
  lock(true);
  try{
   const rates=[[],[]];
   // The private engines share one worker slot. Warm each once before three runs.
   for(let step=0;step<8;step++){
     const round=local?step%4:Math.floor(step/2);
     const i=local?Math.floor(step/4):(step%2)^(round%2);
     const spec=[first,second][i];
     out.textContent=(round?"Run "+round+"/3":"Warmup")+" · "+spec.model+" · "+spec.device;
     const r=await benchmark(spec);
     if(r.model!==spec.model||r.device!==spec.device||!(r.rate>0))throw Error("Invalid benchmark profile");
     if(round)rates[i].push(r);
   }
   const full=r=>r.tokens/r.callSeconds;
   const [a,b]=rates.map(rows=>rows.sort((x,y)=>full(x)-full(y))[1]);
   const describe=r=>r.model+" ("+r.device+(r.threads?", "+r.threads+" threads":"")+", full call) "+full(r).toFixed(2)+" tokens/s"+placement(r);
   const comparable=local&&rates.flat().every(r=>!r.shortSample&&!(r.repeatedFourGrams>.25)&&r.outputDigest&&r.outputDigest===a.outputDigest&&
    r.tokens===a.tokens&&r.promptTokens===a.promptTokens&&r.finishReason===a.finishReason&&matchedSources(r,a)&&matchedPlan(r.ggufPlan,a.ggufPlan));
   out.textContent="Medians · "+describe(a)+" vs "+describe(b)+(comparable?" · first / second "+(full(a)/full(b)).toFixed(2)+"×"+(local?" · same GGUF":" · external setup unverified"):" · unmatched or unverified outputs or cache profiles, ratio omitted");
   const item=document.createElement("li");item.textContent=out.textContent;$("bench-runs").prepend(item);
   if($("bench-runs").children.length>10)$("bench-runs").lastChild.remove();
  }catch(e){out.textContent=e.message;}finally{lock(false);}
 };
 let winner=null;
 $("use-winner").onclick=()=>{
  if(!winner||pending||active()||bench.value!==winner.model)return;
  if($("native-history").childElementCount&&!confirm("Start a new chat using the measured profile?"))return;
  choose(winner.model);devices("chat",winner.device);
  if(winner.threads)$("chat-threads").value=String(winner.threads);
 };
 $("ggml-race").onclick=async()=>{
  const spec=profile("bench"),out=$("race-result"),session=token;
  if(pending||active()||!spec.device.startsWith("ggml:")||
     !confirm("Check every greedy decision against the CPU, then compare host, GPU and speculative sampling? This reloads the same model for each mode and leaves chat settings unchanged."))return;
  winner=null;$("use-winner").hidden=true;
  lock(true);
  try{
   const runs={verify:[],host:[],graph:[],lookahead:[]};
   for(const mode of ["verify","host","graph","lookahead"]){
    for(let i=0;i<(mode==="verify"?1:4);i++){
     if(session!==token)return;
     out.textContent=spec.device+" · "+(mode==="verify"?"checking token decisions":mode+(i?" · run "+i+"/3":" · warmup"));
     runs[mode].push(await benchmark({...spec,ggmlMode:mode}));
    }
   }
   if(session!==token)return;
   const [a,b,c]=samplingReport(spec,runs.verify[0],runs.host,runs.graph,runs.lookahead);
   const detail=(name,r)=>name+" "+(1000*r.callSeconds).toFixed(1)+" ms"+
     (r.firstMs!=null?" · first "+r.firstMs.toFixed(1)+" ms":"")+
     (r.decodeRate?" · decode "+r.decodeRate.toFixed(2)+" tokens/s":"");
   out.textContent=[spec.model,spec.device,b.ggmlDecisions+" verified decisions","matching text and counts",
     detail("Host",a),detail("GPU",b),"GPU / host throughput "+(a.callSeconds/b.callSeconds).toFixed(3)+"×",
     detail("Lookahead",c)+phaseTiming(c),c.ggmlAccepted+"/"+c.ggmlProposed+" proposals accepted · "+c.ggmlPasses+" decode passes"+
      (c.ggmlPolynomial?" · polynomial "+c.ggmlPolyAccepted+"/"+c.ggmlPolynomial:"")+(c.ggmlMcTrials?" · MC "+c.ggmlMcAccepted+"/"+c.ggmlMcDrawn:""),
     "Lookahead / GPU throughput "+(b.callSeconds/c.callSeconds).toFixed(3)+"×"].join(" | ");
   const item=document.createElement("li");item.textContent=out.textContent;$("bench-runs").prepend(item);
   if($("bench-runs").children.length>10)$("bench-runs").lastChild.remove();
  }catch(e){if(session===token)out.textContent="ggml comparison unavailable · "+e.message;}
  finally{lock(false);}
 };
 $("local-race").onclick=async()=>{
  if(pending||active())return;
  const model=catalog.models.find(m=>m.id===bench.value),profiles=localProfiles(model);
  if(profiles.length<2||!confirm("Compare "+profiles.length+" local profiles on the same GGUF? One warmup and three timed calls each. This may reload the model several times."))return;
  const out=$("race-result"),runs=[],excluded=[],session=token;
  const threads=Number($("bench-threads").value);
  winner=null;$("use-winner").hidden=true;
  lock(true);
  try{
   for(const device of profiles){
    const spec={model:model.id,device,threads:threaded(device)?threads:0},samples=[];
    try{
     for(let i=0;i<4;i++){
      if(session!==token)return;
      out.textContent=device+" · "+(i?"timing "+i+"/3":"warming up");
      samples.push(await benchmark(spec));
     }
     runs.push(localMedian(spec,samples,runs[0]));
    }catch(error){
     if(session!==token)return;
     excluded.push(device+" excluded · "+error.message);
     if(device==="cpu")break;
    }
   }
   if(session!==token)return;
   runs.sort((a,b)=>a.callSeconds-b.callSeconds);
   if(runs.length>1){winner=runs[0];$("use-winner").hidden=false;}
   out.textContent=[model.id,winner?"Matching text and counts · median warm call including tokenization":"No matched pair",
    ...runs.map(r=>r.device+" · "+(r.callSeconds*1000).toFixed(1)+" ms · "+(r.tokens/r.callSeconds).toFixed(2)+" tokens/s"),
    ...excluded].join(" | ");
   const item=document.createElement("li");item.textContent=out.textContent;$("bench-runs").prepend(item);
   if($("bench-runs").children.length>10)$("bench-runs").lastChild.remove();
  }finally{lock(false);}
 };
 $("native-race").onclick=async()=>{
  if(pending||active()||!confirm("Warm up and measure each native profile three times? This loads models and may take several minutes."))return;
  const model=catalog.models.find(m=>m.id===bench.value);
  const out=$("race-result"),runs=[],excluded=[];
  const cpus=model.runtime?["native:digit16","native:cpu"].filter(d=>model.devices.includes(d)):["cpu"];
  // Compare the fastest native CPU plan first. Keep the slower block plan
  // separately selectable without delaying or invalidating the GPU pair.
  const profiles=[cpus.includes($("bench-device").value)?$("bench-device").value:cpus[0],...model.devices.filter(d=>/^(hip|cuda):/.test(d))];
  const threads=Number($("bench-threads").value);
  winner=null;$("use-winner").hidden=true;
  lock(true);
  try{
   let sequence=null,firstSample=null;
   for(const device of profiles){
    const spec={model:model.id,device,threads:cpus.includes(device)?threads:0};
    const samples=[];
    try{
     let signature;
     for(let i=0;i<4;i++){
      out.textContent=device+" · "+(i?"measuring "+i+"/3":"warming up");
      const r=await benchmark(spec);
      if(!matchedSources(r,firstSample??r))throw Error("source checks failed or unverified");
      if(!r.sequence||r.model!==model.id||r.device!==device||!(r.seconds>0)||
          (signature&&signature!==r.sequence))throw Error("inconsistent results");
      firstSample??=r;
      signature=r.sequence;
      if(i)samples.push(r);
     }
     if(!sequence&&cpus.includes(device))sequence=signature;
     if(!sequence||signature!==sequence)throw Error("no matching CPU sequence");
     runs.push(samples.sort((a,b)=>a.seconds-b.seconds)[1]);
    }catch(e){excluded.push(device+" · "+e.message);}
   }
   runs.sort((a,b)=>a.seconds-b.seconds);
   const paired=runs.some(r=>r.gpuProjections>0)&&runs.some(r=>!r.gpuProjections);
   if(paired){winner=runs[0];$("use-winner").hidden=false;}
   out.textContent=[paired?"Median · matching tokens · CPU "+threads+" threads":"No matched CPU/GPU pair",
    ...runs.map(r=>r.device+" "+r.rate.toFixed(2)+" tokens/s · "+(1000*r.seconds).toFixed(1)+" ms"+
     (r.firstMs!=null?" · first "+r.firstMs.toFixed(1)+" ms":"")+(r.decodeRate?" · decode "+r.decodeRate.toFixed(2)+" tokens/s":"")+
     (r.gpuBytes?" · "+(r.gpuBytes/2**20).toFixed(1)+" MiB · "+r.gpuLaunches+" launches":"")+projectionTimes(r)),...excluded].join(" | ");
  }finally{lock(false);}
 };
 let stopping=false;
 $("bench-stop").onclick=()=>{stopping=true;$("bench-stop").disabled=true;};
 $("bench-suite").onclick=async()=>{
  if(pending||active()||!confirm("Warm up, then measure each mixed task three times. Includes RAG and MCP when enabled. This can take several minutes."))return;
  const spec=profile("bench"),session=token,list=$("suite-results"),status=$("suite-status");
  const tasks=["analysis","code","italian","long","rag","mcp"];
  if(catalog.models.find(m=>m.id===spec.model)?.architecture==="MoE")tasks.push("moe");
  let valid=0;
  lock(true);stopping=false;$("bench-stop").hidden=false;$("bench-stop").disabled=false;
  list.replaceChildren();
  try{
   for(const task of tasks){
    const row=document.createElement("li"),runs=[];list.append(row);
    try{
     for(let i=0;i<4;i++){
      if(session!==token)return;
      if(stopping)break;
      status.textContent=spec.model+" · "+spec.device+" · "+task+" · "+(i?"run "+i+"/3":"warmup");
      const r=await benchmark(spec,false,"",task);
      if(session!==token)return;
      if(r.model!==spec.model||r.device!==spec.device||r.threads!==spec.threads)throw Error("Unexpected profile");
      if(i)runs.push(r);
     }
     if(stopping){row.textContent=task+" · stopped";break;}
     const {mid,issues}=suiteMedian(task,runs);
     if(!issues.length)valid++;
     row.textContent=workloadInfo(mid)+" · "+mid.promptTokens+" in · "+mid.tokens+" out · "+
       (1000*mid.callSeconds).toFixed(1)+" ms"+(issues.length?" · excluded · "+issues.join(", "):"");
    }catch(error){
     row.textContent=task+" · "+error.message;
     if(!/benchmark-(rag|mcp)-off/.test(error.message))throw error;
    }
   }
   status.textContent=spec.model+" · "+spec.device+" · "+(stopping?"Stopped":"Median of three warm calls")+" · "+valid+"/"+tasks.length+" eligible tasks";
  }catch(e){status.textContent="Suite interrupted · "+e.message;}
  finally{lock(false);$("bench-stop").hidden=true;}
 };
 $("run-benchmark").onclick=()=>runSingle();
 async function runSingle(resumeId=""){
  if(pending)return;
  if(!resumeId&&active()){$("bench-result").textContent="Finish or stop the active chat before starting a benchmark.";return;}
  lock(true);const status=$("bench-result"),spec=profile("bench");
  status.textContent="Loading model and measuring generation…";
  try{
   const r=await benchmark(spec,true,resumeId);
   status.textContent=workloadInfo(r)+" · "+r.model+" · "+r.device+(r.threads?" · "+r.threads+" CPU threads":"")+" · "+r.timing+(r.indexBytes?" · "+(r.indexBytes/2**30).toFixed(2)+" GiB index":"")+(r.gpuProjections?" · "+r.gpuProjections+" GPU projections":"")+" · "+r.rate.toFixed(2)+" tokens/s · "+r.tokens+" generated in "+r.seconds.toFixed(3)+" s · "+r.promptTokens+" input tokens"+
    (r.callSeconds?" · full call "+(1000*r.callSeconds).toFixed(1)+" ms":"")+placement(r)+phaseTiming(r)+(r.firstMs!=null?" · first token "+r.firstMs.toFixed(1)+" ms":"")+
    (r.decodeRate?" · decode "+r.decodeRate.toFixed(2)+" tokens/s":"")+
    (r.ggmlSelection?" · greedy "+r.ggmlSelection+" · "+r.ggmlDecisions+" decisions":"")+
    (r.ggmlPasses!=null?" · "+r.ggmlAccepted+"/"+r.ggmlProposed+" proposals accepted · "+r.ggmlPasses+" decode passes"+(r.ggmlPolynomial?" · polynomial "+r.ggmlPolyAccepted+"/"+r.ggmlPolynomial:"")+(r.ggmlMcTrials?" · MC "+r.ggmlMcAccepted+"/"+r.ggmlMcDrawn:""):"")+
    (r.gpuLaunches?" · "+r.gpuLaunches+" GPU launches":"")+
    (r.gpuBytes?" · GPU weights "+(r.gpuBytes/2**20).toFixed(1)+" MiB":"")+projectionTimes(r);
   const item=document.createElement("li");item.textContent=status.textContent;
   $("bench-runs").prepend(item);
   if($("bench-runs").children.length>10)$("bench-runs").lastChild.remove();
  }catch(e){status.textContent=e.message;}finally{lock(false);}
 };
 $("chat-benchmark").onclick=()=>{
  bench.value=chat.value;devices("bench",$("chat-device").value);
  $("bench-threads").value=$("chat-threads").value;
  show("benchmarks");
 };
 let prior="";
 chat.onfocus=()=>{prior=chat.value;};
 chat.onchange=()=>{
  if($("native-history").childElementCount&&!confirm("Switch models and start a new chat?")){chat.value=prior;return;}
  devices("chat");prior=chat.value;
  if($("native-history").childElementCount)reset();
 };
 async function refresh(){
  if(!token||pending)return;
  lock(true);
  try{render(await call({action:"list"}));$("engine-message").textContent="";}
  catch(e){$("engine-message").textContent=e.message;}finally{lock(false);}
 }
 $("engine-reload").onclick=refresh;
 const order=$("web-order");
 const names={"open-meteo":"Open-Meteo · daily forecasts, non-commercial API",
  duckduckgo:"DuckDuckGo",brave:"Brave Search",wikipedia:"Wikipedia · IT / EN",
  searxng:"SearXNG · instance defaults",google:"Google via SearXNG",bing:"Bing via SearXNG"};
 function enabledEngines(){
  return [...order.querySelectorAll("input:checked")].map(box=>box.value);
 }
 function updateOrder(){
  const selected=enabledEngines();
  const internal=$("web-internal").checked;
  const defaults=$("web-use-searxng");
  if(defaults)defaults.disabled=internal;
  $("web-probes").hidden=!internal;
  const local=selected.filter(k=>k==="google"||k==="bing");
  for(const id of ["google","bing"]){
   $("web-test-"+id).hidden=!local.includes(id);
   $("web-"+id+"-result").textContent="";
  }
  $("web-fallback-hint").textContent=local.length===1
   ?"Only "+names[local[0]]+" is selected for internal search. Enable "+(local[0]==="google"?"Bing":"Google")+" as well for fallback."
   :local.length?"Internal search order · "+local.map(k=>names[k].split(" ")[0]).join(" → "):"Select Google or Bing above.";
  $("web-endpoint-row").hidden=internal||!selected.some(k=>["google","bing","searxng"].includes(k));
  $("web-brave-info").hidden=!selected.includes("brave");
  for(const row of order.children){
   const [up,down]=row.querySelectorAll("button");
   up.disabled=!row.previousElementSibling;
   down.disabled=!row.nextElementSibling;
  }
 }
 function move(row,target){
  if(!target||target===row)return;
  const rows=[...order.children],down=rows.indexOf(row)<rows.indexOf(target);
  order.insertBefore(row,down?target.nextElementSibling:target);
  updateOrder();
  $("web-move").textContent=names[row.dataset.engine]+" · position "+([...order.children].indexOf(row)+1);
  $("web-status").textContent="Save to apply changes.";
 }
 function renderEngines(settings){
  order.replaceChildren();
  $("web-move").textContent="";
  let dragging=null,target=null;
  function clear(){
   for(const row of order.children)row.classList.remove("moving","above","below");
   dragging=target=null;
  }
  function hover(row){
   if(!dragging)return;
   target?.classList.remove("above","below");
   target=row;
   if(row&&row!==dragging)row.classList.add(dragging.compareDocumentPosition(row)&4?"below":"above");
  }
  function commitMove(){if(dragging)move(dragging,target);clear();}
  for(const id of settings.order){
   const row=document.createElement("li"),label=document.createElement("label");
   const box=document.createElement("input"),grip=document.createElement("span");
   row.dataset.engine=id;
   box.type="checkbox";box.value=id;box.id="web-"+(id==="open-meteo"?"weather":"use-"+id);
   box.checked=id==="open-meteo"?settings.weather:[settings.engine,...settings.fallbacks].includes(id);
   box.onchange=()=>{updateOrder();$("web-status").textContent="Save to apply changes.";};
   label.append(box,document.createTextNode(names[id]));
   grip.textContent="⠿";grip.className="grip";grip.draggable=true;grip.title="Drag to reorder";
   grip.ondragstart=e=>{
    dragging=row;row.classList.add("moving");
    e.dataTransfer.effectAllowed="move";e.dataTransfer.setData("text/plain",id);
   };
   grip.ondragend=clear;
   row.ondragover=e=>{if(dragging){e.preventDefault();hover(row);}};
   row.ondrop=e=>{if(dragging){e.preventDefault();hover(row);commitMove();}};
   grip.onpointerdown=e=>{
    if(e.pointerType==="mouse")return;
    e.preventDefault();grip.setPointerCapture(e.pointerId);
    dragging=row;row.classList.add("moving");
   };
   grip.onpointermove=e=>{
    if(!grip.hasPointerCapture(e.pointerId)||e.pointerType==="mouse")return;
    hover(document.elementFromPoint(e.clientX,e.clientY)?.closest("#web-order li"));
   };
   grip.onpointerup=e=>{if(grip.hasPointerCapture(e.pointerId)&&e.pointerType!=="mouse")commitMove();};
   grip.onpointercancel=e=>{if(e.pointerType!=="mouse")clear();};
   row.append(grip,label);
   for(const up of [true,false]){
    const button=document.createElement("button");
    button.type="button";button.textContent=up?"↑":"↓";
    button.setAttribute("aria-label","Move "+names[id]+(up?" up":" down"));
    button.onclick=()=>{
     move(row,up?row.previousElementSibling:row.nextElementSibling);
     (button.disabled?row.querySelector("button:not(:disabled)"):button).focus();
    };
    row.append(button);
   }
   order.append(row);
  }
  updateOrder();
 }
 $("web-internal").onchange=()=>{
  if($("web-internal").checked){
   $("web-use-searxng").checked=false;
   for(const box of order.querySelectorAll("input"))if(!["google","bing"].includes(box.value))box.checked=false;
  }
  updateOrder();
  $("web-status").textContent="Review checked engines and save to apply.";
 };
 for(const engine of ["google","bing"]){
  const button=$("web-test-"+engine),result=$("web-"+engine+"-result");
  button.onclick=async()=>{
   const session=token;
   button.disabled=true;result.textContent="Testing…";
   try{
    const {status}=await call({action:"web-internal-probe",engine});
    if(session!==token||result.textContent!=="Testing…")return;
    result.textContent=({ok:"Returned usable links.",empty:"No usable links returned.",
     disabled:"Enable web search and save this engine first.",blocked:"Blocked by the domain policy.",
     filtered:"Links returned, but none passed URL and domain checks. Review the allow and deny lists.",
     challenge:"Provider requires verification.",denied:"Provider denied access. Try another enabled engine.",
     rate:"Rate limited. Try later.",temporary:"Provider temporarily unavailable.",timeout:"Request timed out.",
     internal:"Local plugin unavailable."})[status]||"Unexpected response.";
   }catch{if(session===token)result.textContent="Test unavailable.";}
   finally{button.disabled=false;}
  };
 }
 $("web-internal-check").onclick=async()=>{
  const button=$("web-internal-check"),label=$("web-internal-status");
  button.disabled=true;label.textContent="Checking…";
  try{
   const info=await call({action:"web-internal-status"});
   label.textContent=info.ready?"Ready · No search sent":info.installed?"Local engine failed to start.":"Install stratotensor-plugin-searxng.";
  }catch{label.textContent="Local plugin unavailable.";}
  finally{button.disabled=false;}
 };
 async function webOptions(){
  const session=token;
  $("web-hint").hidden=$("web-admin").hidden=$("web-shortcut").hidden=true;
  const config=await call({action:admin?"web-settings":"web-list"});
  if(session!==token||typeof config.enabled!=="boolean")return;
  $("web-hint").hidden=!config.enabled;
  $("web-hint").textContent="Automatic web lookup · Say “without web” to stay local.";
  if(!admin)return;
  $("web-admin").hidden=$("web-shortcut").hidden=false;
  $("web-enabled").checked=config.enabled;
  for(const name of ["allow","deny"])$("web-"+name).value=config[name];
  $("web-seeds").value=config.seeds.join("\n");
  $("web-plugins").value=JSON.stringify(config.plugins,null,2);
  $("web-internal").checked=config.search.internal===true;
  $("web-endpoint").value=config.search.endpoint;
  for(const name of ["sites","links"])$("web-"+name).checked=config.search[name];
  renderEngines(config.search);
  $("web-connectors").replaceChildren();
  for(const name of Object.keys(config.plugins)){
   const label=document.createElement("label"),box=document.createElement("input");
   box.type="checkbox";box.value=name;box.checked=!config.search.disabled.includes(name);
   label.append(box,document.createTextNode(name));$("web-connectors").append(label);
  }
 }
 $("web-save").onclick=async()=>{
  $("web-save").disabled=true;
  try{
   const plugins=JSON.parse($("web-plugins").value);
   const disabled=[...$("web-connectors").querySelectorAll("input:not(:checked)")].map(box=>box.value).filter(k=>Object.hasOwn(plugins,k));
   const [engine="off",...fallbacks]=enabledEngines().filter(k=>k!=="open-meteo");
   const internal=$("web-internal").checked;
   if(internal&&![engine,...fallbacks].some(k=>["google","bing"].includes(k)))
    throw Error("Select Google or Bing for internal SearXNG.");
   const endpoint=internal?"":$("web-endpoint").value.trim();
   if(!$("web-endpoint-row").hidden&&!endpoint)throw Error("Enter a public HTTPS SearXNG endpoint for the selected engines.");
   const search={internal,engine,fallbacks,order:[...order.children].map(row=>row.dataset.engine),endpoint,
    weather:$("web-weather").checked,sites:$("web-sites").checked,links:$("web-links").checked,disabled};
   const config={enabled:$("web-enabled").checked,allow:$("web-allow").value.trim(),deny:$("web-deny").value.trim(),
    seeds:$("web-seeds").value.split("\n").map(v=>v.trim()).filter(Boolean),plugins,search};
   await call({action:"web-save",config});await webOptions();$("web-status").textContent="Saved.";
  }catch(e){$("web-status").textContent=e.message;}
  finally{$("web-save").disabled=false;}
 };
 return {async login(key,user){
   clearPair();++npuEpoch;clearTimeout(npuTimer);npuChoices.replaceChildren();npuStatus.textContent="";
   $("npu-admin").hidden=true;$("npu-inspect").disabled=false;
   catalog=null;token=key;admin=user.role==="admin";$("server-models").hidden=false;await refresh();await webOptions().catch(()=>{});
   let saved;
   try{saved=sessionStorage.getItem("strato.benchmark");}catch{}
   if(saved&&/^[a-f0-9]{32}$/.test(saved)){
    show("benchmarks");await runSingle(saved);
    if(!catalog)await refresh();
   }
  },
  async web(query,choice){
   // The server reads current policy for each turn, even on a long-lived tab.
   try{
    const result=await call({action:"web-auto",query,choice});
    if(Array.isArray(result.hits)&&result.hits.length<=3)return result;
   }catch{}
   return {status:"unavailable",hits:[]};
  },
  canInstall:()=>admin&&!!token,
  async install(repo,revision,file){
   if(pending||!admin||!confirm("Install "+repo+"/"+file+" on this server? Only trusted public ChatML GGUFs up to 1 GiB. Check the license first."))return;
   lock(true);
   const msg=$("engine-message");
   msg.textContent="Checking Hugging Face digest and testing generation…";
   msg.scrollIntoView();
   try{render(await call({action:"import",repo,revision,file}));msg.textContent="Verified and installed · "+file;}
   catch(e){msg.textContent=e.message;}finally{lock(false);}
  },
  inputs:()=>catalog?.models.find(m=>m.id===chat.value)?.inputs||[],
  async limit(){
   const value=$("reply-length").value;
   if(value==="custom")return $("native-budget").valueAsNumber;
   if(value!=="server")return Number(value);
   if(!token)return 256;
   const r=await call({action:"chat-options"});
   defaultLabel(r.outputTokens);
   return r.outputTokens;
  },
  selected:()=>catalog?profile("chat"):null};
}
