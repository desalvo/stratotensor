// SPDX-License-Identifier: EUPL-1.2
import {test} from "node:test";
import assert from "node:assert/strict";
import {randomBytes,createHash} from "node:crypto";
import {createServer} from "node:http";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {spawn,execFileSync} from "node:child_process";
import {setTimeout as delay} from "node:timers/promises";
import {createControlServer} from "./server.mjs";

test("managed training via CLI and HTTP, actual worker, replay and private downloads",async t=>{
 const store=await mkdtemp(join(tmpdir(),"strato-cpu-"));
 t.after(()=>rm(store,{recursive:true,force:true}));
 const password=randomBytes(20).toString("hex");
 execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],
  {input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:store}});
 const probe=createServer();
 const port=await new Promise(r=>probe.listen(0,"127.0.0.1",()=>r(probe.address().port)));
 await new Promise(r=>probe.close(r));
 const server=createControlServer({port,knowledge:{store,accounts:true},studio:true});
 await new Promise(r=>server.listen(port,"127.0.0.1",r));
 t.after(()=>new Promise(r=>{server.closeAllConnections();server.close(r);}));
 const base="http://127.0.0.1:"+port;
 let key="";
 async function post(route,body={},status=200){
  const res=await fetch(base+"/api/v1/"+route,{method:"POST",body:JSON.stringify(body),
   headers:{"Content-Type":"application/json",...(key?{Authorization:"Bearer "+key}:{})}});
  const value=await res.json();
  assert.equal(res.status,status,route+" "+value.error);return value;
 }
 const cli=(argv,data={})=>new Promise((resolve,reject)=>{
  const child=spawn(process.execPath,["apps/control/cli.mjs",...argv],{env:{STRATO_PORT:String(port),STRATO_SESSION:key}});
  let out="",error="";
  child.stdout.on("data",chunk=>out+=chunk);child.stderr.on("data",chunk=>error+=chunk);
  child.on("error",reject);
  child.on("close",code=>{
   if(code!==0)return reject(Error(error));
   try{resolve(JSON.parse(out));}catch(e){reject(e);}
  });
  child.stdin.end(JSON.stringify(data));
 });
 assert.equal((await fetch(base+"/web/training.mjs")).status,200);
 await post("training/list",{},401);
 key=(await post("account/login",{name:"admin",password})).token;
 const data={name:"Language experiment",mode:"scratch",tokenizer:"char",seed:42,steps:320,dataset:"abac ".repeat(96)};
 await post("training/submit",data,403);
 assert.ok((await cli(["plugin","enable","training"])).training);
 async function until(id,condition){
  const start=Date.now();
  while(Date.now()-start<60000){
   const job=(await post("training/list")).jobs.find(j=>j.id===id);
   assert.notEqual(job.status,"failed");
   if(condition(job))return job;
   await delay(80);
  }
  throw Error("Training deadline");
 }
 const {id}=await cli(["training","submit"],data);
 await until(id,j=>j.step>=20&&j.status==="running");
 const stopped=await post("training/cancel",{id});
 assert.equal(stopped.status,"cancelled");
 assert.ok(stopped.step>=20&&stopped.step<data.steps);
 await post("training/resume",{id});
 const done=await until(id,j=>j.status==="completed");
 assert.ok(done.validation<done.initial&&done.seconds>0&&done.tokens===data.steps*16);
 const checkpoint=await cli(["training","checkpoint"],{id});
 const buffer=Buffer.from(checkpoint.data,"base64");
 assert.equal(createHash("sha256").update(buffer).digest("hex"),done.sha);
 assert.equal(JSON.parse(buffer).step,data.steps);
 assert.ok(!buffer.toString().includes(data.dataset));
 assert.equal((await cli(["training","generate"],{id,prompt:"ab",tokens:8})).text,"ac abac ");
 const repeat=await post("training/submit",data);
 const replay=await until(repeat.id,j=>j.status==="completed");
 assert.equal(replay.sha,done.sha);
 assert.deepEqual(replay.history,done.history);
 const adapted=await post("training/submit",{...data,base:id,mode:"qlora",steps:40,dataset:"acab ".repeat(96)});
 assert.equal(adapted.parent_sha,done.sha);
 assert.ok(adapted.trainable<done.trainable);
 await until(adapted.id,j=>j.status==="completed");
 const scored=await post("training/evaluate",{id:adapted.id,text:"bac aabc"});
 assert.equal(scored.targets,7);
 assert.equal(scored.delta,scored.loss-scored.parent.loss);
 assert.equal(scored.parent.loss,(await cli(["training","evaluate"],{id,text:"bac aabc"})).loss);
 await post("training/evaluate",{id:adapted.id,text:"abac abac"},400);
 await post("training/delete",{id});
 // An identical replay owned by this account still supplies the parent.
 assert.deepEqual((await post("training/evaluate",{id:adapted.id,text:"bac aabc"})).parent,scored.parent);
 await post("training/delete",{id:repeat.id});
 assert.equal((await post("training/evaluate",{id:adapted.id,text:"bac aabc"})).parent,undefined);
 await post("training/checkpoint",{id},404);
 const child=await until(adapted.id,j=>j.status==="completed");
 assert.ok(child.validation<child.initial);
 assert.equal((await cli(["plugin","disable","training"])).training,false);
 await post("training/evaluate",{id:child.id,text:"bac aabc"},403);
 await post("training/generate",{id:child.id,prompt:"ab",tokens:1},403);
 assert.equal((await post("training/checkpoint",{id:child.id})).sha,child.sha);
 console.log("CPU training: resumed and continuous weights matched at step",done.step,done.sha);
});
