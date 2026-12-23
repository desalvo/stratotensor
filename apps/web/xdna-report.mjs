// SPDX-License-Identifier: EUPL-1.2
// Read-only local replay. Never send the file or display free-form JSON strings.
const valid=condition=>{if(!condition)throw Error("Invalid paired report");};
const count=(n,max)=>Number.isSafeInteger(n)&&n>0&&n<=max;
const order=["serial","parallel","parallel","serial","parallel","serial","serial","parallel"];
const layers=new Map([["Qwen3-4B-Q4_K_M",37],["Qwen4-35B-A3B-Q4_K_M",41]]);
const middle=values=>{
 const sorted=[...values].sort((a,b)=>a-b);
 return (sorted[1]+sorted[2])/2;
};

function activeWindow({gpu:g,npu:n}){
 const a=g.window,b=n.window,lo=Math.max(g.start,n.start),hi=Math.min(g.end,n.end);
 if(![a,b].every(v=>v&&Number.isSafeInteger(v.begin)&&Number.isSafeInteger(v.finish)&&
    lo<=v.begin&&v.begin<v.finish&&v.finish<=hi)||Math.max(a.begin,b.begin)>=Math.min(a.finish,b.finish))return false;
 const busy=a.gpuBusy,d=b.deviceCommands;
 return Array.isArray(busy)&&busy.length===2&&busy.every(v=>typeof v?.scope==="string"&&
  /^renderD[0-9]+$/.test(v.scope)&&v.scope===busy[0].scope&&count(v.percent,100))&&
  d?.scope==="accel0"&&count(d.submitted,Number.MAX_SAFE_INTEGER)&&count(d.completed,Number.MAX_SAFE_INTEGER);
}

export function replayPair(data){
 const {gpu,npu,rows}=data;
 valid(data.schema==="studio-xdna-pair-1"&&typeof data.source==="string"&&/^[a-f0-9]{40}$/.test(data.source)&&
  !("stage" in data)&&!("error" in data)&&data.status!=="incomplete"&&Array.isArray(rows)&&rows.length===8);
 valid(gpu.ready===true&&gpu.workload==="analysis"&&layers.has(gpu.model)&&gpu.layers===layers.get(gpu.model));
 valid(npu.ready===true&&npu.available===true&&npu.family==="XDNA2"&&npu.workload==="italian"&&
  typeof npu.model==="string"&&npu.model.length>0&&Array.isArray(npu.loaded));
 const loaded=npu.loaded.filter(r=>r.downloaded===true&&r.placement==="lemonade:npu");
 valid(loaded.length===1&&loaded[0].id===npu.model);
 let previous=0;
 const samples=rows.map(({mode,gpu:g,npu:n},i)=>{
  valid(mode===order[i]);
  for(const [call,first,budget] of [[g,rows[0].gpu,192],[n,rows[0].npu,64]]){
   valid(count(call.start,Number.MAX_SAFE_INTEGER)&&count(call.end-call.start,210e9-1)&&Number.isSafeInteger(call.end));
   valid(count(call.input,1048576)&&count(call.generated,budget)&&typeof call.digest==="string"&&
    /^[a-f0-9]{64}$/.test(call.digest)&&(call.stop==="eos"||(call.stop==="length"&&call.generated===budget)));
   valid(["input","generated","digest","stop"].every(k=>call[k]===first[k]));
  }
  const start=Math.min(g.start,n.start),end=Math.max(g.end,n.end);
  const overlap=Math.min(g.end,n.end)-Math.max(g.start,n.start);
  valid(start>=previous&&end-start<420e9&&
    (mode==="parallel"?overlap>0:overlap<=0&&(g.start<n.start)===(i%2===0)));
  previous=end;
  return {mode,pair:end-start,gpu:g.end-g.start,npu:n.end-n.start,
   gpuRate:g.generated*1e9/(g.end-g.start),npuRate:n.generated*1e9/(n.end-n.start)};
 });
 const metric=(key,scale=1e9)=>{
  const median=mode=>middle(samples.filter(s=>s.mode===mode).map(s=>s[key]))/scale;
  return {serial:median("serial"),parallel:median("parallel")};
 };
 const engine=k=>rows.filter(r=>Number.isFinite(r[k].engineMs)&&r[k].engineMs>0&&r[k].engineMs<1e12).length;
 const deviceWindows=rows.every(r=>"window" in r.gpu&&"window" in r.npu)?
  rows.filter(r=>r.mode==="parallel"&&activeWindow(r)).length:null;
 return {deviceWindows,moe:gpu.layers===41,gpuRate:metric("gpuRate",1),npuRate:metric("npuRate",1),
  pair:metric("pair"),gpu:metric("gpu"),npu:metric("npu"),gpuSamples:engine("gpu"),npuSamples:engine("npu")};
}

const npuReasons=new Map([
 ["load-model","Load one downloaded chat model in Manage AMD NPU. Wait for lemonade:npu before retrying."],
 ["download-model","Download and load one chat model in Manage AMD NPU."],
 ["need-one-local-xdna2-npu-model","Check that exactly one downloaded model is running on lemonade:npu."],
 ["daemon-or-catalog","Check lemond and refresh the local catalog."],
 ["plugin","Check the installed Lemonade plugin."],
 ["npu-unavailable","Check NPU device access in the service account."],
 ["need-xdna2","The trial requires XDNA2."],
 ["install-flm","Install FastFlowLM in Manage AMD NPU."],
 ["update-flm","Update FastFlowLM in Manage AMD NPU."],
 ["flm-action-required","Check FastFlowLM setup in Lemonade."],
 ["no-eligible-model","Check the local catalog for a compatible chat model."]
]);

export function npuDiagnostic(data){
 if(data?.schema!=="studio-xdna-pair-1"||data.stage!=="npu-ready"||data.status!=="incomplete"||
    !Array.isArray(data.rows)||data.rows.length!==0||typeof data.source!=="string"||
    !/^[a-f0-9]{40}$/.test(data.source)||"gpu" in data||"error" in data||data.npu?.ready!==false)return null;
 const advice=npuReasons.get(data.npu.reason);
 return advice?"NPU not ready. "+advice:null;
}

// A failed admission carries no timing evidence. Recompute the deficit
// and validate the gfx1151 shared-memory bound before displaying numbers.
export function gpuDiagnostic(data){
 if(data?.schema!=="studio-xdna-pair-1"||data.stage!=="gpu-ready"||data.status!=="incomplete"||
    !Array.isArray(data.rows)||data.rows.length!==0||typeof data.source!=="string"||
    !/^[a-f0-9]{40}$/.test(data.source))return null;
 const gpu=data.gpu;
 if(!gpu&&data.error==="ValueError"&&data.npu?.ready===true)
  return "GPU startup failed before any pair was measured. This report has no specific GPU error.";
 if(gpu?.ready!==false||!layers.has(gpu.model))return null;
 const reasons=new Map([
  ["binary","Check the installed ggml HIP plugin for gfx1151."],
  ["moeplugin","The ggml HIP plugin needs Qwen4 MoE support."],
  ["missing-weights","Check that all model parts are installed."],
  ["weights","Model verification failed."],
  ["policy","Check the saved GPU limit and the server memory settings."],
  ["placement","The expected GPU layers were not confirmed."]]);
 if(gpu.reason!=="budget")return reasons.has(gpu.reason)?"GPU startup failed. "+reasons.get(gpu.reason):null;
 const {weightsMiB:w,budgetMiB:b,capMiB:c,reserveMiB:r,gpuFreeMiB:f,hostAvailableMiB:h}=gpu.admission;
 valid([w,b,c,r,f].every(v=>Number.isSafeInteger(v)&&v>=0&&v<=2**31)&&
  (h===null||Number.isSafeInteger(h)&&h>=0&&h<=2**31)&&w>b&&c>0&&
  b===Math.max(0,Math.min(c,Math.min(f,h??f)-r)));
 return "GPU load refused before measurement. Weights "+w+" MiB · budget "+b+" MiB · shortfall "+(w-b)+
  " MiB. HIP free "+f+" MiB · host/CT available "+(h===null?"unknown":h+" MiB")+
  " · reserve "+r+" MiB · cap "+c+" MiB.";
}

export function pairedPanel(input,output,active){
 let epoch=0;
 const clear=()=>{++epoch;input.value="";output.replaceChildren();};
 input.onchange=async()=>{
  const file=input.files[0];
  clear();
  if(!file||!active())return;
  const id=epoch;
  try{
   valid(count(file.size,262144));
   const report=JSON.parse(await file.text());
   const diagnostic=npuDiagnostic(report)??gpuDiagnostic(report);
   if(id!==epoch||!active())return;
   if(diagnostic){output.textContent=diagnostic;return;}
   const data=replayPair(report);
   const title=document.createElement("h4");
   title.textContent=(data.moe?"Qwen4 MoE · 41 GPU layers":"Qwen3 dense · 37 GPU layers")+
    " · median time for four pairs per mode";
   output.append(title);
   for(const [label,key] of [["Both requests","pair"],["GPU request","gpu"],["NPU request","npu"]]){
    const {serial,parallel}=data[key],change=100*(parallel/serial-1);
    const line=document.createElement("div"),name=document.createElement("strong"),value=document.createElement("span");
    line.className="entry";name.textContent=label;
    value.textContent=serial.toFixed(3)+" s serial → "+parallel.toFixed(3)+" s parallel ("+
     (change>0?"+":"")+change.toFixed(1)+"%)";
    line.append(name,value);output.append(line);
   }
   const rates=document.createElement("p");
   const rateText=r=>r.serial.toFixed(2)+" → "+r.parallel.toFixed(2);
   rates.textContent="Median whole-call rates (serial → parallel) · GPU "+rateText(data.gpuRate)+
    " decisions/s · NPU "+rateText(data.npuRate)+" tokens/s";
   output.append(rates);
   if(data.deviceWindows!==null){
    const evidence=document.createElement("p");
    evidence.textContent="GPU busy and XDNA command activity in "+data.deviceWindows+
     "/4 parallel windows. Device readings can include other clients.";
    output.append(evidence);
   }
   const note=document.createElement("p");
   note.textContent="Positive engine-time samples · GPU "+data.gpuSamples+"/8 · NPU "+data.npuSamples+
    "/8. Request overlap alone cannot establish simultaneous hardware execution.";
   output.append(note);
  }catch{
   if(id===epoch&&active())output.textContent="Cannot compare these requests. Check the report size, schedule, model placement and matching outputs.";
  }
 };
 return clear;
}
