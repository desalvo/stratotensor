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

export function replayPair(data){
 const {gpu,npu,rows}=data;
 valid(data.schema==="studio-xdna-pair-1"&&typeof data.source==="string"&&/^[a-f0-9]{40}$/.test(data.source)&&
  !("stage" in data)&&!("error" in data)&&Array.isArray(rows)&&rows.length===8);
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
  return {mode,pair:end-start,gpu:g.end-g.start,npu:n.end-n.start};
 });
 const metric=key=>{
  const median=mode=>middle(samples.filter(s=>s.mode===mode).map(s=>s[key]))/1e9;
  return {serial:median("serial"),parallel:median("parallel")};
 };
 const engine=k=>rows.filter(r=>Number.isFinite(r[k].engineMs)&&r[k].engineMs>0&&r[k].engineMs<1e12).length;
 return {pair:metric("pair"),gpu:metric("gpu"),npu:metric("npu"),gpuSamples:engine("gpu"),npuSamples:engine("npu")};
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
   const data=replayPair(JSON.parse(await file.text()));
   if(id!==epoch||!active())return;
   const title=document.createElement("h4");
   title.textContent="Four serial and four parallel pairs · median request times";
   output.append(title);
   for(const [label,key] of [["Both requests","pair"],["GPU request","gpu"],["NPU request","npu"]]){
    const {serial,parallel}=data[key],change=100*(parallel/serial-1);
    const line=document.createElement("div"),name=document.createElement("strong"),value=document.createElement("span");
    line.className="entry";name.textContent=label;
    value.textContent=serial.toFixed(3)+" s serial → "+parallel.toFixed(3)+" s parallel ("+
     (change>0?"+":"")+change.toFixed(1)+"%)";
    line.append(name,value);output.append(line);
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
