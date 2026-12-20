// SPDX-License-Identifier: EUPL-1.2
import {inferenceDeadline,readInferenceStream,validRequestId} from "../shared/inference-stream.mjs";
export function turnSpeed(turn){
 const rate=n=>Number.isFinite(n)&&n>0?n.toFixed(2)+" tok/s":"n/a";
 const fresh=turn.prompt_tokens-(turn.reused_tokens||0);
 return ["Prompt · "+fresh+" new · "+(turn.prompt_estimated?"≈ ":"")+rate(turn.prompt_tps),
         "Response · "+turn.generated_tokens+" tokens · "+rate(turn.response_tps)];
}
const encoder=new TextEncoder();
const marker=/<\|im_(?:start|end)\|>/;
const validText=s=>typeof s==="string"&&s.trim().length>0&&!marker.test(s);
export function conversationRequest(history,prompt,n,system="You are a helpful assistant."){
 if(!Array.isArray(history)||history.length>30||history.length%2||!validText(prompt)||!validText(system)||!Number.isInteger(n)||n<1||n>1024)throw Error("Invalid conversation or token budget; start a new conversation if full.");
 if(history.some((m,i)=>!m||m.role!==(i%2?"assistant":"user")||!validText(m.content)))throw Error("Conversation contains an unsupported turn. Start a new conversation.");
 const messages=[{role:"system",content:system},...history.map(({role,content})=>({role,content})),{role:"user",content:prompt}];
 const rendered=messages.reduce((total,x)=>total+encoder.encode("<|im_start|>"+x.role+"\n"+x.content+"<|im_end|>\n").length,encoder.encode("<|im_start|>assistant\n").length);
 if(rendered>16384)throw Error("Conversation exceeds the 16 KiB limit; start a new conversation.");
 return {messages,max_new_tokens:n};
}
export function localCredential(value){return typeof value==="string"&&/^[0-9a-f]{64}$/.test(value);}
export async function inferenceCall(path,credential,body){
 if(!localCredential(credential)||!["health","generate","cancel"].includes(path))throw Error("Enter the operator-provided 64-digit Studio credential.");
 const options={method:body?"POST":"GET",headers:{Authorization:"Bearer "+credential},credentials:"omit",cache:"no-store",redirect:"error",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(inferenceDeadline(body?.profile)+15000)};
 if(body){options.headers["Content-Type"]="application/json";options.body=JSON.stringify(body);}
 const response=await fetch("/api/v1/inference/"+path,options);
 if(!response.ok){
  const messages={400:"Unsupported request or model context exceeded. Shorten the conversation or start a new one.",401:"Studio credential rejected.",429:"Inference is busy.",503:"Local inference unavailable. Check the service."};
  throw Error(messages[response.status]||"Local inference unavailable.");
 }
 const reader=response.body.getReader(),chunks=[];let size=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>262144)throw Error("Response too large");chunks.push(value);}}finally{await reader.cancel();}
 const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
 return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}

export async function inferenceStream(credential,body,requestId,onEvent,chat,memory){
 if(!localCredential(credential)||!validRequestId(requestId))throw Error("Invalid stream credentials or request ID.");
 const response=await fetch("/api/v1/inference/stream",{method:"POST",
  headers:{Authorization:"Bearer "+credential,"Content-Type":"application/json",...(body.media?{"X-Strato-Media":"1"}:{}),...(chat?{"X-Strato-Chat":chat}:{}),...(memory?{"X-Strato-Memory":memory}:{})},
  body:JSON.stringify({...body,request_id:requestId}),credentials:"omit",cache:"no-store",
  redirect:"error",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(inferenceDeadline(body?.profile)+15000)});
 if(!response.ok||!/^application\/x-ndjson(?:;|$)/i.test(response.headers.get("content-type")||""))throw Error(response.status===400?"Unsupported attachment, model or context length.":response.status===429?"Inference is busy.":"Stream unavailable. Check the local services.");
 try{return await readInferenceStream(response.body,{requestId,maxTokens:body.max_new_tokens,onEvent});}
 catch{throw Error("Incomplete inference stream. Check the local services before retrying.");}
}
