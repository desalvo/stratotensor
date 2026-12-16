// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {spawn} from "node:child_process";
import {fileURLToPath} from "node:url";
import {createControlServer} from "./server.mjs";
const upstreamToken="a".repeat(64),clientToken="b".repeat(64);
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
  assert.equal(req.headers.authorization,"Bearer "+upstreamToken);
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
  assert.equal(req.headers.authorization,"Bearer "+upstreamToken);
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
