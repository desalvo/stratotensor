// SPDX-License-Identifier: EUPL-1.2
// Shared strict NDJSON reader. Text records are complete snapshots, not deltas:
// a byte-fallback UTF-8 character may change when its next token arrives.
import {citationReview} from "./citations.mjs";
// Copy only bounded public counters. Never forward a worker log or model path.
export function benchmarkAdmission(error,a){
 if(!["benchmark-hip-budget","benchmark-hip-cache"].includes(error)||
    !["host","shared","gpu"].includes(a?.pool))return null;
 const {pool,weightsMiB,reserveMiB,budgetMiB,capMiB,cacheMinMiB}=a;
 if(![weightsMiB,reserveMiB,budgetMiB,capMiB].every(n=>Number.isSafeInteger(n)&&n>=0&&n<=2**31)||
    cacheMinMiB!==(error==="benchmark-hip-cache"?256:0)||!weightsMiB||
    (capMiB&&budgetMiB>capMiB))return null;
 return {pool,weightsMiB,reserveMiB,budgetMiB,capMiB,cacheMinMiB};
}
// Private workers verify complete pinned GGUF sets before startup.
export function inferenceDeadline(profile,configured){
 if(configured!==undefined)return configured;
 if(typeof profile?.model==="string"&&/^Local-[a-zA-Z0-9][a-zA-Z0-9_.-]{0,62}$/.test(profile.model))return 600000;
 return typeof profile?.model==="string"&&/^Qwen(?:3-(?:1\.7|4|8|14|32)B|4-35B-A3B)-(?:Q2_K|Q4_K_M|Q8_0)$/.test(profile.model)?600000:240000;
}
export const MAX_STREAM=8*1024*1024,MAX_LINE=262144;
export const validRequestId=id=>typeof id==="string"&&/^[0-9a-f]{32}$/.test(id);
const int=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
export async function readInferenceStream(chunks,{requestId,maxTokens,onEvent=()=>{}}){
 if(!validRequestId(requestId)||!int(maxTokens,1,1024))throw Error("Invalid stream request");
 const decoder=new TextDecoder("utf-8",{fatal:true}),encoder=new TextEncoder();let size=0,pending="",started=false,aggregate=false,count=0,terminal=null,lastText="";
 async function line(raw){
  if(!raw||encoder.encode(raw).byteLength>MAX_LINE||terminal)throw Error("Invalid stream framing");
  const x=JSON.parse(raw);
  if(!x||typeof x!=="object"||Array.isArray(x))throw Error("Invalid stream event");
  if(x.type==="start"&&!started&&x.request_id===requestId){
   started=true;await onEvent({type:"start",request_id:requestId});return;
  }
  if(!started)throw Error("Missing stream start");
  if(x.type==="completion"&&!count&&int(x.generated_tokens,1,maxTokens)&&typeof x.text==="string"){
   aggregate=true;count=x.generated_tokens;lastText=x.text;await onEvent({type:"completion",generated_tokens:count,text:lastText});return;
  }
  if(!aggregate&&x.type==="token"&&x.generated_tokens===count+1&&int(x.generated_tokens,1,maxTokens)&&int(x.token_id,0,999999)&&typeof x.text==="string"){
   count++;lastText=x.text;await onEvent({type:"token",token_id:x.token_id,generated_tokens:count,text:x.text});return;
  }
  if(x.type==="error"&&["invalid or unsupported generation request","inference unavailable","draft verification failed"].includes(x.error)){
   terminal={type:"error",error:x.error};return;
  }
  // Stop during model startup or placement checks. No token was produced,
  // so never forward throughput, draft counters or storage metadata.
  if(x.type==="done"&&x.finish_reason==="cancelled"&&!count&&x.generated_tokens===0&&
     x.native_generated_tokens===0&&x.prompt_tokens===0&&x.seconds===0){
   terminal={type:"done",finish_reason:"cancelled",generated_tokens:0,native_generated_tokens:0,prompt_tokens:0,seconds:0};return;
  }
  if(x.type==="done"&&["length","eos","cancelled"].includes(x.finish_reason)&&x.generated_tokens===count&&
     int(x.native_generated_tokens,1,maxTokens)&&int(x.prompt_tokens,1,aggregate?1048576:4096)&&Number.isFinite(x.seconds)&&x.seconds>=0&&
     (x.finish_reason==="cancelled"?x.native_generated_tokens>=count&&x.native_generated_tokens<=count+1:
      count===x.native_generated_tokens&&count>0&&(x.finish_reason!=="length"||count===maxTokens||(!aggregate&&x.context_limited===true&&count+x.prompt_tokens<=4096)))){
   terminal={type:"done",...(x.context_limited===true?{context_limited:true}:{}),...(x.storage_error===true?{storage_error:true}:{}),
    ...(validRequestId(x.file?.id)&&validRequestId(x.file?.chat)?{file:{id:x.file.id,chat:x.file.chat,...(Number.isSafeInteger(x.file.turn)&&x.file.turn>0?{turn:x.file.turn}:{})}}:{}),finish_reason:x.finish_reason,generated_tokens:count,native_generated_tokens:x.native_generated_tokens,prompt_tokens:x.prompt_tokens,seconds:x.seconds};
   if(x.finish_reason!=="cancelled"){
    const c=x.outline;
    if(aggregate&&!x.draft&&["compare","summary","fact"].includes(c?.intent)&&
       Array.isArray(c.sources)&&int(c.sources.length,1,3)&&new Set(c.sources).size===c.sources.length&&
       c.sources.every(i=>int(i,1,6)))terminal.outline={intent:c.intent,sources:[...c.sources]};
    if(aggregate&&!x.draft&&c?.intent==="unavailable"&&Array.isArray(c.sources)&&!c.sources.length&&
       ["empty","size","json","container","count","type","current","range","duplicate","late"].includes(c.issue))
     terminal.outline={intent:"unavailable",sources:[],issue:c.issue};
    const d=x.draft;
    if(aggregate&&d?.incremental===true&&d.prefetch===true&&d.draftMs===0&&
       Number.isFinite(d.gpuMs)&&d.gpuMs>0&&d.gpuMs<660000&&
       int(d.proposed,0,maxTokens-2)&&int(d.accepted,0,Math.min(d.proposed,count))&&
       d.bypassed===(d.proposed===0)){
     terminal.draft={incremental:true,prefetch:true,gpuMs:d.gpuMs,draftMs:0,proposed:d.proposed,
                     accepted:d.accepted,bypassed:d.bypassed,overlapped:d.overlapped===true};
     if(d.bypassed&&["short","cooldown","empty","late","prefix"].includes(d.skipReason))
      terminal.draft.skipReason=d.skipReason;
    }else if(aggregate&&d?.incremental===undefined&&int(d?.proposed,0,maxTokens-2)&&int(d.accepted,0,Math.min(d.proposed,count))&&
       Number.isFinite(d.gpuMs)&&d.gpuMs>0&&d.gpuMs<660000&&
       ((Number.isFinite(d.draftMs)&&d.draftMs>0&&d.draftMs<660000)||
        (d.draftMs===0&&d.bypassed===true&&!d.proposed&&!d.accepted))){
     terminal.draft={proposed:d.proposed,accepted:d.accepted,gpuMs:d.gpuMs,draftMs:d.draftMs};
     if(d.prefetch===true){
      terminal.draft.prefetch=true;
      terminal.draft.overlapped=d.overlapped===true;
     }
     if(d.bypassed===true&&!d.proposed){
      terminal.draft.bypassed=true;
      if(["short","late","cooldown"].includes(d.skipReason)||(d.prefetch===true&&d.skipReason==="empty")||
         (d.skipReason==="prefix"&&(d.draftMs>0||d.prefetch===true)&&!d.expired))terminal.draft.skipReason=d.skipReason;
     }
     else if(d.expired===true&&!d.proposed)terminal.draft.expired=true;
    }
    for(const k of ["prompt_tps","response_tps"])
     if(Number.isFinite(x[k])&&x[k]>0&&x[k]<1e9)terminal[k]=x[k];
    if(terminal.prompt_tps&&x.prompt_estimated===true)terminal.prompt_estimated=true;
   }
   if(x.finish_reason!=="cancelled"&&int(x.reused_tokens,1,x.prompt_tokens-1))terminal.reused_tokens=x.reused_tokens;
   if(x.finish_reason!=="cancelled"&&int(x.memory_used,0,3))terminal.memory_used=x.memory_used;
   if(terminal.file&&["saved","updated","confirmed","full"].includes(x.file.memory))terminal.file.memory=x.file.memory;
   if(x.finish_reason!=="cancelled"&&int(x.citation_review?.supplied,1,3))
    terminal.citation_review=citationReview(lastText,x.citation_review.supplied);
   return;
  }
  throw Error("Invalid or inconsistent inference stream event");
 }
 for await(const chunk of chunks){
  size+=chunk.byteLength;if(size>MAX_STREAM)throw Error("Inference stream exceeds limit");
  pending+=decoder.decode(chunk,{stream:true});
  let nl;while((nl=pending.indexOf("\n"))>=0){const raw=pending.slice(0,nl);pending=pending.slice(nl+1);await line(raw);}
  if(pending.length>MAX_LINE)throw Error("Oversize stream line");
 }
 pending+=decoder.decode();
 if(pending||!terminal)throw Error("Incomplete inference stream");
 return terminal;
}
