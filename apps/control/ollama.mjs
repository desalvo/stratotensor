// SPDX-License-Identifier: EUPL-1.2
// One public alias for the configured resident worker. No user-controlled model paths.
import {randomBytes} from "node:crypto";
export const model="stratotensor:latest";
export const routes=new Set(["/api/chat","/api/generate","/api/tags","/api/show"]);
const matches=name=>name===model||name==="stratotensor";
const object=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const only=(x,keys)=>object(x)&&Object.keys(x).every(k=>keys.includes(k));
const validText=s=>typeof s==="string"&&s.trim()&&!/<\|im_(start|end)\|>|[\uD800-\uDFFF]/u.test(s);
const invalid=error=>({status:400,error});

export function parseOllama(path,data){
 if(!object(data)||typeof data.model!=="string"||!data.model)return invalid("model is required");
 if(!matches(data.model))return {status:404,error:"model not found"};
 if(path==="/api/show")return {info:{capabilities:["completion"],details:{},model_info:{}}};
 const chat=path==="/api/chat";
 const keys=["model","stream","options","think",...(chat?["messages"]:["prompt","system"])];
 if(!only(data,keys)||data.think!==undefined&&data.think!==false)return invalid("Only text generation is supported");
 const {stream=true,options={}}=data;
 if(typeof stream!=="boolean"||!only(options,["num_predict","temperature"])||
    options.temperature!==undefined&&options.temperature!==0)return invalid("Use boolean stream and greedy decoding (temperature 0)");
 const {num_predict:max_new_tokens=64}=options;
 if(!Number.isInteger(max_new_tokens)||max_new_tokens<1||max_new_tokens>256)return invalid("num_predict must be an integer from 1 to 256");
 const messages=chat?data.messages:[...(data.system===undefined?[]:[{role:"system",content:data.system}]),{role:"user",content:data.prompt}];
 if(!Array.isArray(messages)||!messages.length||messages.length>32)return invalid("Invalid messages");
 if(messages[0]?.role!=="system")messages.unshift({role:"system",content:"You are a helpful assistant."});
 if(messages.length%2||messages.some((m,i)=>!only(m,["role","content"])||
    m.role!==(i===0?"system":i%2?"user":"assistant")||!validText(m.content)))
  return invalid("Expected optional system and alternating text turns ending in user");
 const body=Buffer.from(JSON.stringify({messages,max_new_tokens,...(stream?{request_id:randomBytes(16).toString("hex")}:{})}));
 const start=process.hrtime.bigint();
 function frame(content,end){
  return {model:data.model,created_at:new Date().toISOString(),
   ...(chat?{message:{role:"assistant",content}}:{response:content}),done:!!end,
   ...(end?{done_reason:end.finish_reason==="eos"?"stop":"length",
    prompt_eval_count:end.prompt_tokens,eval_count:end.generated_tokens,
    total_duration:Number(process.hrtime.bigint()-start)}:{})};
 }
 let sent="";
 function delta(snapshot,final=false){
  // A partial byte sequence may decode as U+FFFD until the next token.
  const stable=final?snapshot:snapshot.replace(/\uFFFD+$/u,"");
  if(!stable.startsWith(sent))throw Error("Non-monotone decoder output");
  const content=stable.slice(sent.length);
  sent=stable;
  return content;
 }
 return {body,stream,frame,delta};
}
