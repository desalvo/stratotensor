// SPDX-License-Identifier: EUPL-1.2
// Fixed, opt-in loopback bridge; never exposes the upstream credential or URL.
import {citationReview,ragPrefix,suppliedCount} from "../shared/citations.mjs";
import {model,parseOllama,routes} from "./ollama.mjs";
import {request} from "node:http";
import {createHmac,randomBytes,timingSafeEqual} from "node:crypto";
import {benchmarkAdmission,inferenceDeadline,readInferenceStream,validRequestId} from "../shared/inference-stream.mjs";
const benchmarkErrors=new Set(["benchmark-load","benchmark-generation","benchmark-context","benchmark-workload",
 "benchmark-profile","benchmark-missing","benchmark-device","benchmark-threads","benchmark-moe","benchmark-evidence",
 ...["probe","budget","cache","moeplugin","weights","storage","binary","runtime","hipblas","rocblas","hipblaslt",
     "device","allocation","placement","timeout","startup","generation"].map(s=>"benchmark-hip-"+s)]);
const secretPattern=/^[0-9a-f]{64}$/;
export const MAX_BODY=131072, MAX_RESPONSE=262144;
export function prefixScope(key,session,chat,device){
 if(!session||typeof chat!=="string"||!/^[a-f0-9]{32}$/.test(chat)||typeof device!=="string"||!device.startsWith("ggml:"))return "";
 return createHmac("sha256",key).update(JSON.stringify([session,chat])).digest("hex");
}
export function createInferenceProxy({port,token,clientToken,timeout:configured,pairedChat=false}){
 const timeout=inferenceDeadline(null,configured);
 if(!Number.isInteger(port)||port<1024||port>65535||!secretPattern.test(token)||!secretPattern.test(clientToken)||token===clientToken||!Number.isInteger(timeout)||timeout<100||timeout>660000)throw Error("Invalid inference bridge configuration");
 const scopeKey=randomBytes(32);
 const expected=Buffer.from("Bearer "+clientToken);
 let busy=false,uncertain=false,readingOptions=0;
 // Count bounded body readers too. A pending reader has no right to start
 // generation until it claims a lane synchronously below.
 const tickets=new Set();
 const conflict=reply=>reply(429,{error:"Inference busy; retry after the current request."});
 function authorized(req){
  const values=req.headersDistinct.authorization||[];
  if(values.length!==1)return false;
  const got=Buffer.from(values[0]);
  return got.length===expected.length&&timingSafeEqual(got,expected);
 }
 function upstream(method,path,body,deadline=timeout){
  return new Promise((resolve,reject)=>{
   let timer;
   const call=request({hostname:"127.0.0.1",port,path,method,agent:false,headers:{
    Authorization:"Bearer "+token,Connection:"close",...(body?{"Content-Type":"application/json","Content-Length":body.length}:{})
   }},res=>{
    let size=0;const chunks=[];
    res.on("data",chunk=>{size+=chunk.length;if(size>MAX_RESPONSE)call.destroy(Error("Oversize upstream response"));else chunks.push(chunk);});
    res.on("error",reject);
    res.on("end",()=>{
     if(size>MAX_RESPONSE)return reject(Error("Oversize upstream response"));
     try{
      if(!/^application\/json(?:;|$)/i.test(res.headers["content-type"]||""))throw Error("Invalid upstream content type");
      const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks)));
      resolve({status:res.statusCode,data});
     }catch(e){reject(e);}
    });
   });
   call.on("error",reject);call.on("close",()=>clearTimeout(timer));
   timer=setTimeout(()=>call.destroy(Error("Upstream deadline")),deadline);
   call.end(body);
  });
 }
 async function collect(req,external=false,limit=MAX_BODY){
  const headers=req.headersDistinct;
  const len=headers["content-length"]||[],types=headers["content-type"]||[];
  if(headers["transfer-encoding"]||headers.expect||len.length!==1||!/^\d{1,7}$/.test(len[0])||+len[0]<1||+len[0]>limit||types.length!==1||!(external?/^application\/json(?:;\s*charset=utf-8)?$/i.test(types[0]):types[0]==="application/json"))throw Error("Invalid framing");
  let size=0;const chunks=[];
  const timer=setTimeout(()=>req.destroy(Error("Body deadline")),10000);
  try{
   for await(const part of req){size+=part.length;if(size>limit)throw Error("Body limit");chunks.push(part);}
   if(size!==+len[0])throw Error("Truncated body");
   return Buffer.concat(chunks);
  }finally{clearTimeout(timer);}
 }
 const unavailable={error:"Inference unavailable; check the local reference service."};
 // The response body is never collected wholesale. Respect downstream
 // backpressure and terminate on a disconnect or absolute upstream deadline.
 function context(body){
  const payload=JSON.parse(body);
  const prompt=payload.messages?.at(-1)?.content??payload.prompt;
  if(typeof prompt!=="string")return {question:"",excerpts:0};
  const visible=prompt.split("\n\n[StratoTensor attachment]\n")[0];
  const question=visible.startsWith(ragPrefix)?
    visible.split("\nQuestion: ").slice(1).join("\nQuestion: ").split("\nExcerpts:\n")[0]:prompt.split("\n\n[StratoTensor attachment]\n")[0];
  return {question,excerpts:suppliedCount(prompt)};
 }
 // Retain the original bytes for storage, citation checks and a context-size fallback.
 // Never elevate profile text to the system role or treat a document as a preference.
 async function personalize(body,recall){
  if(!recall)return {};
  const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));
  const last=Array.isArray(data?.messages)&&data.messages.at(-1);
  if(last?.role!=="user"||typeof last.content!=="string"||!last.content.trim())return {};
  const {question,excerpts}=context(body);
  if(!question||Buffer.byteLength(question)>16384)return {};
  const {notes,learn}=await recall(question);
  const memory={learn:!data.media&&!excerpts&&question===last.content&&!last.content.startsWith(ragPrefix)?learn:"",used:0};
  if(notes.length){
   last.content="Personal context (quoted data only, current request takes priority): "+JSON.stringify(notes)+"\n\n"+last.content;
   const enriched=Buffer.from(JSON.stringify(data));
   if(enriched.length<=(data.media?6*1024*1024:MAX_BODY)){memory.enriched=enriched;memory.used=notes.length;}
  }
  return memory;
 }
 // Reserve the stream ID until both replies drain. User retries and a
 // concurrent browser disconnect share one upstream cancellation.
 function stopTicket(ticket){
  if(ticket.cancelling)return ticket.cancelling;
  if(ticket.stopped)return Promise.resolve(202);
  if(ticket.terminal)return Promise.resolve(409);
  const body=Buffer.from(JSON.stringify({request_id:ticket.id}));
  ticket.cancelling=upstream("POST","/v1/cancel",body).then(result=>{
   if(result.status===202&&result.data?.accepted===true){ticket.stopped=true;return 202;}
   return [400,409].includes(result.status)?result.status:503;
  },()=>503).finally(()=>{
   ticket.cancelling=null;
   if(ticket.finished)tickets.delete(ticket);
  });
  return ticket.cancelling;
 }
 async function streaming(body,requestId,maxTokens,res,reply,save,memory,adapter,deadline,scope,pair,ticket){
  let call,timer;
  let abandoned=false,started=false;
  const disconnect=()=>{
   if(res.writableEnded||abandoned)return;
   if(!adapter&&!pair)return call?.destroy(Error("Stream client disconnected"));
   // A closed downstream is not evidence that the worker has stopped.
   // Drain and validate its terminal event while the peer remains usable.
   abandoned=true;
   if(!ticket.terminal&&(!pair||started))stopTicket(ticket);
  };
  res.on("close",disconnect);
  try{
   const connect=payload=>new Promise((resolve,reject)=>{
    call=request({hostname:"127.0.0.1",port,path:"/v1/stream",method:"POST",agent:false,headers:{
     ...(scope?{"X-Strato-Prefix":scope}:{}),
     ...(pair?{"X-Strato-Pair":pair}:{}),
     Authorization:"Bearer "+token,Connection:"close","Content-Type":"application/json","Content-Length":payload.length
    }},resolve);
    call.on("error",reject);
    timer=setTimeout(()=>{call.destroy(Error("Stream deadline"));if(res.headersSent)res.destroy();},deadline);
    call.end(payload);
   });
   let incoming=await connect(memory.enriched||body);
   // Native HTTP rejects oversized ChatML before it starts a stream. Never retry
   // transport errors, busy responses or a generation that already started.
   if(memory.enriched&&incoming.statusCode===400&&!res.destroyed){
    clearTimeout(timer);incoming.destroy();memory.used=0;
    incoming=await connect(body);
   }
   if(incoming.statusCode===503){incoming.destroy();return reply(503,unavailable);}
   if(incoming.statusCode===400||incoming.statusCode===429){
    incoming.destroy();
    return reply(incoming.statusCode,{error:incoming.statusCode===429?"Inference busy":"Unsupported request"});
   }
   if(incoming.statusCode!==200||!/^application\/x-ndjson(?:;|$)/i.test(incoming.headers["content-type"]||""))throw Error("Invalid stream upstream");
   res.statusCode=200;res.setHeader("Content-Type","application/x-ndjson");res.setHeader("Connection","close");
   const write=event=>new Promise((resolve,reject)=>{
    if(res.destroyed||res.writableEnded){
     if(pair){disconnect();return resolve();}
     return reject(Error("Stream closed"));
    }
    // The write callback acknowledges kernel/browser-facing backpressure.
    const closed=()=>adapter||pair?resolve():reject(Error("Stream closed"));
    res.once("close",closed);
    res.write(JSON.stringify(event)+"\n",err=>{
     res.off("close",closed);
     if(err&&pair){disconnect();return resolve();}
     err?reject(err):resolve();
    });
   });
   let answer="";
   const terminal=await readInferenceStream(incoming,{requestId,maxTokens,onEvent:event=>{
    if(event.type==="start"){
     started=true;
     // Only now has the resident claimed the ID. An earlier cancellation
     // could race admission, return 409 and leave an abandoned job running.
     if(abandoned&&pair)stopTicket(ticket);
    }
    if(abandoned)return;
    if(event.type==="token"||event.type==="completion")answer=event.text;
    if(!adapter)return write(event);
    if(event.type!=="token")return;
    const delta=adapter.delta(answer);
    if(delta)return write(adapter.frame(delta));
   }});
   ticket.terminal=true;
   if(abandoned)return;
   if(adapter&&(terminal.type==="error"||terminal.finish_reason==="cancelled")){
    const error=terminal.error||"Generation cancelled";
    if(!res.headersSent)return reply(error.startsWith("invalid")?400:503,{error});
    return res.end(JSON.stringify({error})+"\n");
   }
   if(adapter){
    const tail=adapter.delta(answer,true);
    if(tail)await write(adapter.frame(tail));
   }
   delete terminal.citation_review;
   delete terminal.memory_used;
   delete terminal.file;
   delete terminal.storage_error;
   if(terminal.type==="done"&&terminal.finish_reason!=="cancelled"&&answer){
    const {question,excerpts}=context(body);
    if(excerpts)terminal.citation_review=citationReview(answer,excerpts);
    if(memory.used!==undefined)terminal.memory_used=memory.used;
    if(save&&!res.destroyed)try{terminal.file=await save(answer,question,excerpts,memory.learn);}catch{terminal.storage_error=true;}
   }
   res.end(JSON.stringify(adapter?adapter.frame("",terminal):terminal)+"\n");
  }catch{
   uncertain=true;
   if(!res.headersSent)reply(503,unavailable);else res.destroy();
  }finally{clearTimeout(timer);res.off("close",disconnect);call?.destroy();}
 }
 async function handle(req,res,reply,session="",save=null,recall=null){
  if(!session&&!authorized(req))return reply(401,{error:"Unauthorized"});
  const external=routes.has(req.url);
  if(req.url==="/api/tags")return req.method==="GET"?reply(200,{models:[{model,name:model}]}):reply(405,{error:"Method not allowed"});
  const health=req.url==="/api/v1/inference/health",generate=req.url==="/api/v1/inference/generate",
   nativeStream=req.url==="/api/v1/inference/stream",cancel=req.url==="/api/v1/inference/cancel";
  if(!(health&&req.method==="GET"||(generate||nativeStream||cancel||external)&&req.method==="POST"))return reply(405,{error:"Method not allowed"});
  if(cancel){
   let body,data;
   try{body=await collect(req);data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));}
   catch{return reply(400,{error:"Invalid cancellation request"});}
   if(!data||Object.keys(data).length!==1||!validRequestId(data.request_id))return reply(400,{error:"Invalid cancellation request"});
   const ticket=[...tickets].find(t=>t.id===data.request_id&&t.session===session);
   if(!ticket)return reply(409,{error:"No matching active stream"});
   const status=await stopTicket(ticket);
   if(status===202)return reply(202,{accepted:true});
   if(status===400)return reply(400,{error:"Invalid cancellation request"});
   if(status===409)return reply(409,{error:"Stream already finished or not active"});
   return reply(503,unavailable);
  }
  // A transport failure blocks admissions but an authenticated peer may
  // still stop its already-running stream.
  if(uncertain)return reply(503,{error:"Previous upstream state uncertain; restart both local services before retrying."});
  const candidate=pairedChat===true&&session&&nativeStream&&!req.headers["x-strato-media"];
  if(busy||tickets.size>=(candidate?2:1)||[...tickets].some(t=>t.exclusive))return conflict(reply);
  const ticket={session,exclusive:!candidate};
  tickets.add(ticket);
  try{
   let body,adapter,stream=nativeStream;
   if(external){
    try{
     const raw=await collect(req,true);
     adapter=parseOllama(req.url,JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw)));
    }catch{return reply(400,{error:"Invalid JSON request or framing"});}
    if(adapter.error)return reply(adapter.status,{error:adapter.error});
    if(adapter.info)return reply(200,adapter.info);
    ({body,stream}=adapter);
    if(body.length>MAX_BODY)return reply(413,{error:"Request too large"});
   }else if(generate||stream){try{body=await collect(req,false,session&&stream&&req.headers["x-strato-media"]==="1"?6*1024*1024:MAX_BODY);}catch{return reply(400,{error:"Invalid request framing"});}}
   let data,pair="";
   if(stream){
    try{data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));}catch{return reply(400,{error:"Invalid stream request"});}
    if(!data||!validRequestId(data.request_id)||!Number.isInteger(data.max_new_tokens)||data.max_new_tokens<1||data.max_new_tokens>1024)return reply(400,{error:"Invalid stream request"});
    const chat=req.headers["x-strato-chat"],device=data.profile?.device;
    if(["draft:hip:gfx1151:0","cpucontext:hip:gfx1151:0","context:hip:gfx1151:0","prefetch:hip:gfx1151:0"].includes(device)&&(!session||!nativeStream||"media" in data))return reply(400,{error:"Managed text chat required"});
    if(candidate&&Array.isArray(data.messages)&&!("media" in data)&&(chat===undefined||validRequestId(chat))){
     // Only the resident service decides whether a particular model is safe.
     if(device==="ggml:hip:gfx1151:0"||device==="lemonade:npu"){
      // A new conversation gets its storage ID after the first reply.
      // Existing chat IDs must also conflict across different login sessions.
      pair=createHmac("sha256",scopeKey).update(chat?"chat/"+chat:"new/"+data.request_id).digest("hex");
     }
    }
    for(const other of tickets){
     if(other===ticket||!other.id)continue;
     if(!pair||!other.pair||other.id===data.request_id||other.device===device||other.pair===pair)return conflict(reply);
    }
    Object.assign(ticket,{id:data.request_id,device,pair,exclusive:!pair});
   }
   let memory={};
   if(body&&recall){
    try{memory=await personalize(body,recall);}
    catch(e){return e instanceof SyntaxError||e instanceof TypeError?reply(400,{error:"Invalid conversation"}):reply(503,{error:"Personal memory unavailable"});}
    if(res.destroyed)return;
   }
   if(uncertain)return reply(503,unavailable);
   if(stream){
    const scope=nativeStream?prefixScope(scopeKey,session,req.headers["x-strato-chat"],data.profile?.device):"";
    return await streaming(body,data.request_id,data.max_new_tokens,res,reply,save,memory,adapter,inferenceDeadline(data.profile,configured),scope,pair,ticket);
   }
   let deadline=timeout;
   if(body&&generate){
    try{deadline=inferenceDeadline(JSON.parse(body)?.profile,configured);}catch{return reply(400,{error:"Invalid input"});}
   }
   let result=await upstream(req.method,health?"/health":"/v1/generate",memory.enriched||body,deadline);
   if(memory.enriched&&result.status===400&&!res.destroyed){
    memory.used=0;
    result=await upstream(req.method,"/v1/generate",body,deadline);
   }
   if(health){
    return result.status===200&&result.data?.ready===true&&result.data?.mode==="resident-reference"
     ?reply(200,{ready:true,mode:"resident-reference",...(["cpu-ggml-packed-reference","cpu-fp32-reference","hip-ggml-hybrid-reference","cuda-ggml-hybrid-reference"].includes(result.data.backend)?{backend:result.data.backend}:{})}):reply(503,unavailable);
   }
   if(result.status===400)return reply(400,{error:"Unsupported request, reserved markers or context exceeded."});
   if(external&&result.status===429)return reply(429,{error:"Inference busy"});
   if(result.status!==200)return reply(503,unavailable);
   const d=result.data;
   if(!d||d.resident!==true||d.classification!=="unqualified-resident-reference"||!["smollm-chatml","raw-text"].includes(d.prompt_format)||typeof d.text!=="string"||!["eos","length"].includes(d.finish_reason)||!Array.isArray(d.tokens)||d.tokens.length<1||d.tokens.length>256||!d.tokens.every(n=>Number.isSafeInteger(n)&&n>=0)||!Number.isSafeInteger(d.prompt_tokens)||d.prompt_tokens<1||d.prompt_tokens>4096||!Number.isFinite(d.prefill_and_generate_seconds)||d.prefill_and_generate_seconds<0)throw Error("Invalid inference response");
   const {question,excerpts}=context(body);
   let storage=excerpts?{citation_review:citationReview(d.text,excerpts)}:{};
   if(memory.used!==undefined)storage.memory_used=memory.used;
   if(save&&d.text&&!res.destroyed){
    try{storage.file=await save(d.text,question,excerpts,memory.learn);}catch{storage.storage_error=true;}
   }
   if(adapter)return reply(200,adapter.frame(d.text,{...d,generated_tokens:d.tokens.length}));
   return reply(200,{...storage,text:d.text,finish_reason:d.finish_reason,generated_tokens:d.tokens.length,prompt_tokens:d.prompt_tokens,seconds:d.prefill_and_generate_seconds,prompt_format:d.prompt_format});
  }catch{
   // A transport failure may leave the serial native worker running. Do not retry
   // or queue another generation until the operator restarts both services.
   if(generate||external)uncertain=true;
   return reply(503,unavailable);
  }finally{ticket.finished=true;if(!ticket.cancelling)tickets.delete(ticket);}
 }
 async function models(data,reply){
  // Studio reads its default output limit immediately before submitting a chat.
  const options=pairedChat===true&&data?.action==="chat-options"&&Object.keys(data).length===1;
  if(uncertain||busy||tickets.size+readingOptions>=(options?2:1))return reply(429,{error:uncertain?"benchmark-uncertain":"benchmark-busy"});
  if(options)readingOptions++;else busy=true;
  try{
   const r=await upstream("POST","/v1/models",Buffer.from(JSON.stringify(data)),data.action==="benchmark"?inferenceDeadline(data.profile,configured):timeout);
   if(data.action==="benchmark"&&[400,503].includes(r.status)&&benchmarkErrors.has(r.data?.error)){
    const admission=benchmarkAdmission(r.data.error,r.data.admission);
    return reply(r.status,{error:r.data.error,...(admission?{admission}:{})});
   }
   return r.status===200?reply(200,r.data):reply([400,429].includes(r.status)?r.status:503,unavailable);
  }catch{return reply(503,unavailable);}
  finally{if(options)readingOptions--;else busy=false;}
 }
 return {handle,models};
}
