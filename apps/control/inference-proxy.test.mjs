// SPDX-License-Identifier: EUPL-1.2
import {randomBytes} from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {spawn} from "node:child_process";
import {fileURLToPath} from "node:url";
import {createControlServer} from "./server.mjs";
const upstreamToken=randomBytes(32).toString("hex"),clientToken=randomBytes(32).toString("hex");
const reply={resident:true,classification:"unqualified-resident-reference",text:"<strong>literal</strong>",finish_reason:"length",tokens:[5,9],prompt_tokens:12,prefill_and_generate_seconds:0.25,prompt_format:"smollm-chatml"};
const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});
async function fixture(t,handler,timeout=5000){
 const upstream=createServer(handler);const upstreamPort=await listen(upstream);
 const probe=createServer();const port=await listen(probe);await close(probe);
 const control=createControlServer({port,studio:true,inference:{port:upstreamPort,token:upstreamToken,clientToken,timeout}});
 await new Promise(r=>control.listen(port,"127.0.0.1",r));
 t.after(async()=>{await close(control);await close(upstream);});
 const base="http://127.0.0.1:"+port;
 const call=(path,options={})=>fetch(base+"/api/v1/inference/"+path,{...options,headers:{Authorization:"Bearer "+clientToken,...options.headers}});
 const generate=(body='{"messages":[],"max_new_tokens":2}',headers={})=>call("generate",{method:"POST",body,headers:{"Content-Type":"application/json",Origin:base,...headers}});
 return {base,call,generate};
}
function json(res,value,status=200){res.writeHead(status,{"Content-Type":"application/json"});res.end(JSON.stringify(value));}
test("explicit bridge, separated bearer credentials, same origin, bounded forwarding",async t=>{
 let count=0;
 const {base,call,generate}=await fixture(t,async(req,res)=>{
  count++;
  assert.ok(req.headers.authorization==="Bearer "+upstreamToken,"Unexpected upstream credential");
  assert.equal(req.headers.origin,undefined);
  if(req.url==="/health")return json(res,{ready:true,mode:"resident-reference"});
  assert.equal(req.url,"/v1/generate");
  let body="";for await(const chunk of req)body+=chunk;
  assert.equal(body,'{"messages":[],"max_new_tokens":2}');
  json(res,reply);
 });
 const status=await (await fetch(base+"/api/v1/status")).json();
 assert.equal(status.inferenceConfigured,true);assert.equal(status.readOnly,false);
 assert.equal(JSON.stringify(status).includes(upstreamToken),false);
 assert.equal((await fetch(base+"/api/v1/inference/health")).status,401);
 assert.equal((await call("health",{headers:{Authorization:"Bearer "+upstreamToken}})).status,401);
 assert.equal((await call("health",{headers:{Origin:"https://bad.example"}})).status,403);
 assert.equal((await generate("{}",{Origin:"null"})).status,403);
 assert.equal((await generate("{}",{"Content-Type":"text/plain"})).status,400);
 assert.equal((await generate("x".repeat(131073))).status,400);
 assert.equal(count,0);
 assert.deepEqual(await (await call("health")).json(),{ready:true,mode:"resident-reference"});
 const result=await generate();assert.equal(result.status,200);
 assert.deepEqual(await result.json(),{text:"<strong>literal</strong>",finish_reason:"length",generated_tokens:2,prompt_tokens:12,seconds:0.25,prompt_format:"smollm-chatml"});
 assert.equal(count,2);
});
test("no concurrent upstream requests; transport timeout fails closed",async t=>{
 let entered,release;const ready=new Promise(r=>entered=r),hold=new Promise(r=>release=r);
 const {call,generate}=await fixture(t,async(req,res)=>{entered();await hold;if(!res.destroyed)json(res,reply);},150);
 const pending=generate();
 await ready;
 assert.equal((await call("health")).status,429);
 assert.equal((await generate()).status,429);
 assert.equal((await pending).status,503);release();
 assert.equal((await call("health")).status,503);
 assert.equal((await generate()).status,503);
});
test("redirects are not followed and invalid upstream response leaves generation closed",async t=>{
 let count=0;const {generate}=await fixture(t,(req,res)=>{count++;res.writeHead(302,{Location:"http://127.0.0.1:1/","Content-Type":"text/html"});res.end("redirect");});
 assert.equal((await generate()).status,503);assert.equal((await generate()).status,503);assert.equal(count,1);
});
test("invalid configuration refuses shared credentials",()=>{
 assert.throws(()=>createControlServer({port:8765,inference:{port:8766,token:upstreamToken,clientToken:upstreamToken}}));
 assert.throws(()=>createControlServer({port:8765,inference:{port:8765,token:upstreamToken,clientToken}}));
});

test("headless CLI forwards stdin using the Studio credential",async t=>{
 const {base}=await fixture(t,async(req,res)=>{
  assert.ok(req.headers.authorization==="Bearer "+upstreamToken,"Unexpected upstream credential");
  if(req.url==="/health")return json(res,{ready:true,mode:"resident-reference"});
  let body="";for await(const chunk of req)body+=chunk;
  assert.deepEqual(JSON.parse(body),{prompt:"Test",max_new_tokens:2});
  json(res,{...reply,prompt_format:"raw-text"});
 });
 const args=[fileURLToPath(new URL("./cli.mjs",import.meta.url)),"server","generate"];
 const child=spawn(process.execPath,args,{env:{...process.env,STRATO_PORT:new URL(base).port,STRATO_STUDIO_TOKEN:clientToken},stdio:["pipe","pipe","pipe"]});
 let out="",err="";child.stdout.on("data",x=>out+=x);child.stderr.on("data",x=>err+=x);
 child.stdin.end(JSON.stringify({prompt:"Test",max_new_tokens:2}));
 const status=await new Promise((resolve,reject)=>{child.on("error",reject);child.on("close",resolve);});
 assert.equal(status,0,err);assert.equal(JSON.parse(out).prompt_format,"raw-text");assert.ok(!out.includes(clientToken)&&!out.includes(upstreamToken));
});

test("stream events, scoped cancellation, reuse and credential separation",async t=>{
 const id="1".repeat(32);let active=null,release;
 const {base,call,generate}=await fixture(t,async(req,res)=>{
  assert.ok(req.headers.authorization==="Bearer "+upstreamToken,"Unexpected upstream credential");
  if(req.url==="/health")return json(res,{ready:true,mode:"resident-reference"});
  let body="";for await(const chunk of req)body+=chunk;
  const data=JSON.parse(body);
  if(req.url==="/v1/cancel"){
   assert.equal(data.request_id,id);assert.equal(active,id);
   json(res,{accepted:true},202);release();return;
  }
  if(req.url==="/v1/generate")return json(res,reply);
  assert.equal(req.url,"/v1/stream");
  active=data.request_id;
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.write(JSON.stringify({type:"start",request_id:id})+"\n");
  res.write(JSON.stringify({type:"token",token_id:5,generated_tokens:1,text:"Caffè"})+"\n");
  await new Promise(r=>release=r);
  active=null;
  res.end(JSON.stringify({type:"done",finish_reason:"cancelled",generated_tokens:1,native_generated_tokens:1,prompt_tokens:12,seconds:.25})+"\n");
 });
 const post=(path,data,headers={})=>call(path,{method:"POST",body:JSON.stringify(data),headers:{"Content-Type":"application/json",Origin:base,...headers}});
 const cancel=(request_id,headers)=>post("cancel",{request_id},headers);
 const response=await post("stream",{request_id:id,prompt:"Test",max_new_tokens:2});
 assert.equal(response.status,200);
 const reader=response.body.getReader(),decoder=new TextDecoder();let output="";
 while(!output.includes('"generated_tokens":1')){const {value,done}=await reader.read();assert.equal(done,false);output+=decoder.decode(value,{stream:true});}
 assert.equal((await generate()).status,429);
 assert.equal((await cancel(id,{Authorization:"Bearer "+upstreamToken})).status,401);
 assert.equal((await cancel(id,{Origin:"https://bad.example"})).status,403);
 assert.equal((await cancel("2".repeat(32))).status,409);
 assert.equal((await cancel(id)).status,202);
 while(true){const {value,done}=await reader.read();if(done)break;output+=decoder.decode(value,{stream:true});}
 output+=decoder.decode();
 const events=output.trim().split("\n").map(x=>JSON.parse(x));
 assert.deepEqual(events.map(x=>x.type),["start","token","done"]);
 assert.equal(events[1].text,"Caffè");assert.equal(events[2].finish_reason,"cancelled");
 assert.equal((await cancel(id)).status,409);
 assert.equal((await generate()).status,200);
});

test("incomplete upstream streaming response fails closed, no retry",async t=>{
 let requests=0;
 const {call,generate}=await fixture(t,(_req,res)=>{
  requests++;res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.end('{"type":"start","request_id":"'+"1".repeat(32)+'"}\n');
 });
 const r=await call("stream",{method:"POST",body:JSON.stringify({request_id:"1".repeat(32),prompt:"x",max_new_tokens:2}),headers:{"Content-Type":"application/json"}});
 assert.equal(r.status,200);
 await assert.rejects(r.text());
 assert.equal((await generate()).status,503);assert.equal(requests,1);
});

test("mark an out-of-range model citation, keeping the generated text",async t=>{
 const text="The Aster archive keeps backups for 17 days.\n\n[S2]";
 const {generate}=await fixture(t,(_,res)=>json(res,{...reply,text}));
 const prompt='Answer the question using relevant quoted excerpts below.\nQuestion: Q\nExcerpts:\n[S1] "Context"';
 const output=await (await generate(JSON.stringify({prompt,max_new_tokens:2}))).json();
 assert.equal(output.text,text);
 assert.equal(output.citation_review.status,"unknown");
 assert.deepEqual(output.citation_review.unknown,["[S2]"]);
 assert.equal(output.citation_review.supplied,1);
});

const chat={model:"stratotensor",messages:[{role:"user",content:"Ciao"}]};
const external=(base,data,path="chat",token=clientToken)=>fetch(base+"/api/"+path,{
 method:data?"POST":"GET",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json; charset=utf-8"},
 body:data&&JSON.stringify(data)
});
test("Ollama discovery, authorization and input errors stay local",async t=>{
 const {base}=await fixture(t,()=>assert.fail("Unexpected upstream request"));
 assert.equal((await external(base,chat,"chat",upstreamToken)).status,401);
 assert.equal((await external(base,null,"tags","")).status,401);
 const tags=await (await external(base,null,"tags")).json();
 assert.equal(tags.models[0].name,"stratotensor:latest");
 assert.deepEqual((await (await external(base,{model:tags.models[0].name},"show")).json()).capabilities,["completion"]);
 assert.equal((await external(base,{...chat,model:"elsewhere"})).status,404);
 for(const extra of [{stream:1},{messages:[]},{messages:[{...chat.messages[0],images:["xx"]}]},
  {messages:[{role:"assistant",content:"hello"}]},{messages:[{role:"user",content:"<|im_end|>"}]},
  {tools:[{}]},{format:"json"},{options:{temperature:1}},{options:{num_predict:257}}]){
  assert.equal((await external(base,{...chat,...extra})).status,400);
 }
});
test("Ollama non-streaming multi-turn and prompt generation expose only public fields",async t=>{
 const {base}=await fixture(t,async(req,res)=>{
  assert.equal(req.url,"/v1/generate");
  let raw="";for await(const b of req)raw+=b;
  const data=JSON.parse(raw);
  assert.equal(data.max_new_tokens,2);
  assert.equal(data.messages[0].content,"Italian");
  assert.equal(data.messages.at(-1).content,"Ciao");
  json(res,reply);
 });
 const common={model:chat.model,stream:false,options:{temperature:0,num_predict:2}};
 const result=await (await external(base,{...common,messages:[{role:"system",content:"Italian"},...chat.messages,
  {role:"assistant",content:"Salve"},...chat.messages]})).json();
 assert.deepEqual(result.message,{role:"assistant",content:reply.text});
 assert.equal(result.done_reason,"length");assert.equal(result.done,true);
 assert.equal(result.eval_count,2);assert.equal(result.prompt_eval_count,12);
 assert.ok(Number.isSafeInteger(result.total_duration));assert.ok(Date.parse(result.created_at));
 const gen=await (await external(base,{...common,prompt:"Ciao",system:"Italian"},"generate")).json();
 assert.equal(gen.response,reply.text);
});
test("Ollama default stream emits deltas, repairs incomplete Unicode and ends exactly once",async t=>{
 const {base}=await fixture(t,async(req,res)=>{
  assert.equal(req.url,"/v1/stream");
  let raw="";for await(const b of req)raw+=b;
  const {request_id,messages}=JSON.parse(raw);
  assert.equal(messages[0].role,"system");
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  for(const x of [{type:"start",request_id},...["caff�","caffè","caffè ☕"].map((text,i)=>({type:"token",text,generated_tokens:i+1,token_id:i})),
   {type:"done",generated_tokens:3,native_generated_tokens:3,finish_reason:"eos",prompt_tokens:7,seconds:.1}]){
   res.write(JSON.stringify(x)+"\n");
  }
  res.end();
 });
 const r=await external(base,chat);
 assert.equal(r.headers.get("content-type"),"application/x-ndjson");
 const frames=(await r.text()).trim().split("\n").map(JSON.parse);
 assert.deepEqual(frames.map(x=>x.message.content),["caff","è"," ☕",""]);
 assert.deepEqual(frames.map(x=>x.done),[false,false,false,true]);
 assert.equal(frames.at(-1).done_reason,"stop");assert.equal(frames.at(-1).eval_count,3);
});
test("Ollama never declares success on a worker error, before or after a delta",async t=>{
 let started=false;
 const {base}=await fixture(t,async(req,res)=>{
  let raw="";for await(const b of req)raw+=b;
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.write(JSON.stringify({type:"start",request_id:JSON.parse(raw).request_id})+"\n");
  if(started)res.write(JSON.stringify({type:"token",generated_tokens:1,text:"a",token_id:0})+"\n");
  res.end(JSON.stringify({type:"error",error:"inference unavailable"})+"\n");
 });
 assert.equal((await external(base,chat)).status,503);
 started=true;
 const lines=(await (await external(base,chat)).text()).trim().split("\n").map(JSON.parse);
 assert.equal(lines[0].done,false);
 assert.deepEqual(lines[1],{error:"inference unavailable"});
});
test("Ollama disconnect cancels only the active stream and the worker can be reused",{timeout:5000},async t=>{
 let id,stream,notify;
 const cancelled=new Promise(r=>notify=r);
 const {base}=await fixture(t,async(req,res)=>{
  let raw="";for await(const b of req)raw+=b;
  const data=JSON.parse(raw);
  if(req.url==="/v1/generate")return json(res,reply);
  if(req.url==="/v1/cancel"){
   assert.equal(data.request_id,id);
   stream.end(JSON.stringify({type:"done",finish_reason:"cancelled",generated_tokens:1,native_generated_tokens:1,prompt_tokens:1,seconds:.1})+"\n");
   json(res,{accepted:true},202);notify();return;
  }
  stream=res;id=data.request_id;
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.write(JSON.stringify({type:"start",request_id:id})+"\n");
  res.write(JSON.stringify({type:"token",text:"A",token_id:1,generated_tokens:1})+"\n");
 });
 const first=await external(base,chat);
 assert.equal((await external(base,chat)).status,429);
 await first.body.cancel();
 await cancelled;
 for(let i=0;i<20;i++){
  const r=await external(base,{...chat,stream:false});
  if(r.status!==429){assert.equal(r.status,200);return;}
  await new Promise(r=>setTimeout(r,10));
 }
 assert.fail("Worker remained busy");
});
test("only authenticated ggml continuations share an opaque per-chat prefix",async()=>{
 const {prefixScope}=await import("./inference-proxy.mjs");
 const key=randomBytes(32),device="ggml:hip:gfx1151:0",chat="1".repeat(32);
 const scope=(session,id=chat,target=device)=>prefixScope(key,session,id,target);
 assert.match(scope("one"),/^[a-f0-9]{64}$/);
 assert.equal(scope("one"),scope("one"));
 assert.notEqual(scope("one"),scope("two"));
 assert.notEqual(scope("one"),scope("one","2".repeat(32)));
 assert.notEqual(scope("one"),prefixScope(randomBytes(32),"one",chat,device));
 assert.equal(scope(""),"");
 assert.equal(scope("one",""),"");
 assert.equal(scope("one",chat,"llama:hip:gfx1151:0"),"");
});

test("managed paired chats keep model selection, ownership, cancellation and storage separate",{timeout:12000},async t=>{
 const {createInferenceProxy}=await import("./inference-proxy.mjs");
 const gpu={model:"Qwen3-4B-Q4_K_M",device:"ggml:hip:gfx1151:0",threads:8};
 const npu={model:"lemonade/qwen3-0.6b-FLM",device:"lemonade:npu",threads:0};
 const streams=new Map(),saved=[];
 function finish(id,reason){
  const {res,profile}=streams.get(id);
  res.end([JSON.stringify({type:"completion",generated_tokens:1,text:reason==="cancelled"?"":profile.model}),
   JSON.stringify({type:"done",finish_reason:reason,generated_tokens:1,native_generated_tokens:1,prompt_tokens:5,seconds:.1}),""].join("\n"));
  streams.delete(id);
 }
 const upstream=createServer(async(req,res)=>{
  let raw="";for await(const chunk of req)raw+=chunk;
  const {request_id:id,profile,action}=JSON.parse(raw);
  if(req.url==="/v1/models"&&action==="chat-options")return json(res,{outputTokens:1});
  if(req.url==="/v1/cancel"){finish(id,"cancelled");return json(res,{accepted:true},202);}
  streams.set(id,{res,profile,headers:req.headers});
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.write(JSON.stringify({type:"start",request_id:id})+"\n");
 });
 const port=await listen(upstream);
 const proxy=createInferenceProxy({port,token:upstreamToken,clientToken,pairedChat:true,timeout:6000});
 const control=createServer((req,res)=>{
  const owner=req.headers.owner;
  proxy.handle(req,res,(status,data)=>json(res,data,status),owner,async text=>{saved.push([owner,text]);});
 });
 const base="http://127.0.0.1:"+await listen(control)+"/api/v1/inference/";
 t.after(async()=>{await close(control);await close(upstream);});
 const post=(path,owner,data,chat)=>fetch(base+path,{method:"POST",body:JSON.stringify(data),
  headers:{owner,"Content-Type":"application/json","X-Strato-Pair":"forged",...(chat?{"X-Strato-Chat":chat}:{})}});
 const start=(id,owner,profile,chat,extra={})=>post("stream",owner,{request_id:id,profile,max_new_tokens:1,
  messages:[{role:"system",content:"Be brief"},{role:"user",content:"Test"}],...extra},chat);
 const cancel=(id,owner)=>post("cancel",owner,{request_id:id});
 const options=data=>proxy.models(data,status=>status);
 const a="1".repeat(32),b="2".repeat(32),c="3".repeat(32),chat="d".repeat(32);
 const read=()=>options({action:"chat-options"});
 assert.deepEqual(await Promise.all([read(),read(),read()]),[200,200,429]);
 const first=await start(a,"alice",gpu,chat);
 assert.equal(first.status,200);
 assert.equal(await options({action:"chat-options"}),200);
 assert.equal(await options({action:"set-chat-options",outputTokens:2}),429);
 assert.equal((await start(b,"bob",gpu)).status,429);
 assert.equal((await start(b,"bob",npu,chat)).status,429);
 assert.equal((await start(a,"bob",npu)).status,429);
 assert.equal((await start(b,"bob",npu,undefined,{media:{}})).status,429);
 assert.equal((await start(b,"bob",{...npu,device:"openai:gpu"})).status,429);
 const second=await start(b,"bob",npu);
 assert.equal(second.status,200);
 const left=streams.get(a),right=streams.get(b);
 assert.deepEqual([left.profile,right.profile],[gpu,npu]);
 for(const {headers} of [left,right]){
  assert.match(headers["x-strato-pair"],/^[a-f0-9]{64}$/);
  assert.equal(headers["x-strato-chat"],undefined);
  assert.equal(headers.owner,undefined);
 }
 assert.notEqual(left.headers["x-strato-pair"],right.headers["x-strato-pair"]);
 assert.notEqual(left.headers["x-strato-pair"],left.headers["x-strato-prefix"]);
 assert.equal(right.headers["x-strato-prefix"],undefined);
 assert.equal((await start(c,"alice",gpu)).status,429);
 assert.equal((await cancel(b,"alice")).status,409);
 assert.equal((await cancel(a,"alice")).status,202);
 assert.match(await first.text(),/"cancelled"/);
 assert.equal(await options({action:"benchmark"}),429);
 assert.equal((await cancel(a,"alice")).status,409);
 const third=await start(c,"alice",gpu);
 assert.equal(third.status,200);
 finish(b,"length");
 assert.match(await second.text(),/qwen3-0.6b-FLM/);
 assert.equal((await cancel(c,"alice")).status,202);
 assert.match(await third.text(),/"cancelled"/);
 assert.deepEqual(saved,[["bob",npu.model]]);
});

test("paired disconnects drain, duplicate stops coalesce, and a broken peer cannot block Stop",{timeout:12000},async t=>{
 const {createInferenceProxy}=await import("./inference-proxy.mjs");
 const gpu="ggml:hip:gfx1151:0",npu="lemonade:npu";
 const a="a".repeat(32),b="b".repeat(32),c="c".repeat(32);
 const streams=new Map(),saved=[],stops=[];
 let notify,ack;
 const disconnected=new Promise(resolve=>{notify=resolve;});
 const upstream=createServer(async(req,res)=>{
  let raw="";for await(const chunk of req)raw+=chunk;
  const {request_id:id}=JSON.parse(raw);
  if(req.url==="/v1/cancel"){
   stops.push(id);
   if(id===a&&stops.length===1){ack=()=>json(res,{accepted:true},202);notify();return;}
   return json(res,{accepted:true},202);
  }
  streams.set(id,res);
  res.writeHead(200,{"Content-Type":"application/x-ndjson"});
  res.write(JSON.stringify({type:"start",request_id:id})+"\n");
 });
 const finish=(id,reason)=>streams.get(id).end([
  JSON.stringify({type:"completion",generated_tokens:1,text:reason==="cancelled"?"":id}),
  JSON.stringify({type:"done",finish_reason:reason,generated_tokens:1,native_generated_tokens:1,prompt_tokens:5,seconds:.1}),""
 ].join("\n"));
 const port=await listen(upstream);
 const proxy=createInferenceProxy({port,token:upstreamToken,clientToken,pairedChat:true,timeout:6000});
 const control=createServer((req,res)=>{
  const owner=req.headers.owner;
  proxy.handle(req,res,(status,data)=>json(res,data,status),owner,async text=>{saved.push([owner,text]);});
 });
 const base="http://127.0.0.1:"+await listen(control)+"/api/v1/inference/";
 t.after(async()=>{await close(control);await close(upstream);});
 const post=(path,owner,data)=>fetch(base+path,{method:"POST",body:JSON.stringify(data),headers:{owner,"Content-Type":"application/json"}});
 const start=(id,owner,device)=>post("stream",owner,{request_id:id,profile:{device},max_new_tokens:1,
  messages:[{role:"system",content:"Be brief"},{role:"user",content:"Test"}]});
 const stop=async(id,owner)=>{
  const response=await post("cancel",owner,{request_id:id});
  await response.text();
  return response.status;
 };
 const first=await start(a,"alice",gpu),second=await start(b,"bob",npu);
 assert.equal(first.status,200);
 assert.equal(second.status,200);
 await first.body.cancel();
 await disconnected;
 const retries=Promise.all([stop(a,"alice"),stop(a,"alice")]);
 assert.equal(await stop(a,"bob"),409);
 ack();
 assert.deepEqual(await retries,[202,202]);
 assert.equal(await stop(a,"alice"),202);
 assert.deepEqual(stops,[a]);
 assert.equal((await start(c,"alice",gpu)).status,429);
 finish(a,"length"); // A late successful provider reply must not be stored.
 let third;
 for(let i=0;i<30;i++){
  third=await start(c,"alice",gpu);
  if(third.status!==429)break;
  await third.text();await new Promise(r=>setTimeout(r,10));
 }
 assert.equal(third.status,200);
 finish(c,"length");
 assert.match(await third.text(),/length/);
 assert.deepEqual(saved,[["alice",c]]);
 const broken=await start(a,"alice",gpu);
 assert.equal(broken.status,200);
 streams.get(a).end("malformed\n");
 await assert.rejects(broken.text());
 assert.equal((await start(c,"alice",gpu)).status,503);
 assert.equal(await stop(b,"alice"),409);
 assert.equal(await stop(b,"bob"),202);
 finish(b,"cancelled");
 assert.match(await second.text(),/cancelled/);
 assert.deepEqual(stops,[a,b]);
 assert.deepEqual(saved,[["alice",c]]);
});
