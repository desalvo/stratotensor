// SPDX-License-Identifier: EUPL-1.2
import {randomBytes} from "node:crypto";
import {test} from "node:test";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {spawn,execFileSync} from "node:child_process";
import {createControlServer} from "./server.mjs";
import {readInferenceStream} from "../shared/inference-stream.mjs";

const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});

test("personalization is opt-in, scoped to the current user turn and absent from saved prompts",async t=>{
 const store=await mkdtemp(join(tmpdir(),"strato-memory-"));
 t.after(()=>rm(store,{recursive:true,force:true}));
 const password=randomBytes(20).toString("hex");
 execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],
  {input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:store}});
 const prompts=[];
 let rejectOnce=false,cancel=false;
 const model=createServer(async(req,res)=>{
  assert.equal(req.headers["x-strato-memory"],undefined);
  let raw="";for await(const chunk of req)raw+=chunk;
  const data=JSON.parse(raw);
  prompts.push(data.messages);
  if(rejectOnce){
   rejectOnce=false;res.writeHead(400,{"Content-Type":"application/json"});res.end("{}");return;
  }
  if(req.url==="/v1/stream"){
   res.writeHead(200,{"Content-Type":"application/x-ndjson"});
   res.end([
    {type:"start",request_id:data.request_id},
    {type:"token",generated_tokens:1,text:"I prefer blue",token_id:1},
    {type:"done",finish_reason:cancel?"cancelled":"eos",generated_tokens:1,native_generated_tokens:1,
     prompt_tokens:4,seconds:.02}
   ].map(x=>JSON.stringify(x)+"\n").join(""));return;
  }
  assert.equal(req.url,"/v1/generate");
  res.writeHead(200,{"Content-Type":"application/json"});
  res.end(JSON.stringify({resident:true,classification:"unqualified-resident-reference",prompt_format:"smollm-chatml",
   text:"I prefer blue",finish_reason:"eos",tokens:[5],prompt_tokens:2,prefill_and_generate_seconds:.45}));
 });
 const upstream=await listen(model);t.after(()=>close(model));
 const probe=createServer(),port=await listen(probe);await close(probe);
 const control=createControlServer({port,knowledge:{store,accounts:true},inference:{port:upstream,token:randomBytes(32).toString("hex")}});
 await new Promise(r=>control.listen(port,"127.0.0.1",r));t.after(()=>close(control));
 let key="";
 const requestId="a".repeat(32);
 async function post(op,body={},mode="",status=200){
  const r=await fetch("http://127.0.0.1:"+port+"/api/v1/"+op,{method:"POST",
   headers:{"Content-Type":"application/json",...(key?{Authorization:"Bearer "+key}:{}),...(mode?{"X-Strato-Memory":mode}:{})},
   body:JSON.stringify(body)});
  assert.equal(r.status,status,op);
  if(op==="inference/stream"&&r.ok)return readInferenceStream(r.body,{requestId,maxTokens:8});
  return r.json();
 }
 const ask=(prompt,mode="adaptive",stream=false)=>post(stream?"inference/stream":"inference/generate",{
  messages:[{role:"system",content:"Friendly."},{role:"user",content:prompt}],max_new_tokens:8,
  ...(stream?{request_id:requestId}:{})
 },mode);
 const external=()=>fetch("http://127.0.0.1:"+port+"/api/chat",{method:"POST",
  headers:{"Content-Type":"application/json",Authorization:"Bearer "+key},
  body:JSON.stringify({model:"stratotensor",messages:[{role:"user",content:"Hello"}],stream:false})});
 assert.equal((await external()).status,401);
 await post("memory/list",{},"",401);
 key=(await post("account/login",{name:"admin",password})).token;
 const answer=await (await external()).json();
 assert.equal(answer.message.content,"I prefer blue");
 assert.equal(answer.file,undefined);
 await post("memory/recall",{},"",405);
 await post("memory/list",{uid:1},"",400);
 await ask("My name is June");
 assert.deepEqual((await post("memory/list")).items,[]);
 const cli=(args,data={})=>new Promise((resolve,reject)=>{
  const child=spawn(process.execPath,["apps/control/cli.mjs",...args],{env:{STRATO_PORT:String(port),STRATO_SESSION:key,STRATO_MEMORY:"adaptive"}});
  let result="";
  child.stdout.on("data",chunk=>result+=chunk);
  child.on("error",reject);
  child.on("close",code=>code===0?resolve(JSON.parse(result)):reject(Error("CLI failed")));
  child.stdin.end(JSON.stringify(data));
 });
 assert.equal((await cli(["memory","mode"],{mode:"adaptive"})).mode,"adaptive");
 const first=await ask("Preferisco risposte brevi.");
 assert.equal(first.file.memory,"saved");
 assert.equal(first.memory_used,0);
 assert.equal((await cli(["memory","list"])).items[0].text,"Preferisco risposte brevi");
 const generated=await cli(["server","generate"],{messages:[{role:"system",content:"Friendly."},{role:"user",content:"Hi"}],max_new_tokens:8});
 assert.equal(generated.memory_used,1);
 assert.match(prompts.at(-1)[1].content,/risposte brevi/);
 const next=await ask("What is a comet?","adaptive",true);
 assert.equal(next.memory_used,1);
 assert.equal(prompts.at(-1)[0].content,"Friendly.");
 assert.match(prompts.at(-1)[1].content,/Preferisco risposte brevi/);
 const saved=await post("sandbox/history",{id:next.file.chat});
 assert.equal(saved.turns[0].question,"What is a comet?");
 assert.ok(!JSON.stringify(saved).includes("Preferisco"));
 await ask("My name is Joe","");
 assert.equal(prompts.at(-1)[1].content,"My name is Joe");
 await ask("Mi chiamo Gloria\n\n[StratoTensor attachment]\nI prefer tea");
 cancel=true;
 const stopped=await ask("My name is Lisa","adaptive",true);
 assert.equal(stopped.file,undefined);
 cancel=false;
 assert.equal((await post("memory/list")).items.length,1);
 for(const stream of [false,true]){
  rejectOnce=true;
  const short=await ask("Context limit", "adaptive", stream);
  assert.equal(short.memory_used,0);
  assert.equal(prompts.at(-1)[1].content,"Context limit");
  assert.match(prompts.at(-2)[1].content,/risposte brevi/);
 }
 await post("memory/clear",{confirm:true});
 await ask("Mi chiamo Luigi");
 assert.equal(prompts.at(-1)[1].content,"Mi chiamo Luigi");
 assert.deepEqual((await post("memory/list")).items,[]);
});
