// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {createServer} from "node:net";
import {mkdtemp,rm,stat} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {randomBytes,createHash} from "node:crypto";
import {createControlServer} from "./server.mjs";
const token=randomBytes(32).toString("hex"),other=randomBytes(32).toString("hex");
async function start(knowledge){
 const probe=createServer();await new Promise(r=>probe.listen(0,"127.0.0.1",r));const port=probe.address().port;await new Promise(r=>probe.close(r));
 const server=createControlServer({port,studio:true,knowledge:knowledge?{...knowledge,rag:true}:null});await new Promise(r=>server.listen(port,"127.0.0.1",r));
 return {server,url:"http://127.0.0.1:"+port,close:async()=>{server.closeAllConnections();await new Promise(r=>server.close(r));}};
}
const python=process.env.STRATO_TEST_PYTHON||"/usr/bin/python3";
test("persistent knowledge bridge fixed routes, independent authorization, source digest, CRUD and bounds",async()=>{
 const root=await mkdtemp(join(tmpdir(),"strato-knowledge-")),store=join(root,"store");
 const config={store,token,python};
 let control=await start(config);
 const call=(action,body={},options={})=>fetch(control.url+"/api/v1/knowledge/"+action,{method:"POST",
  headers:{Authorization:"Bearer "+token,"Content-Type":"application/json",Origin:control.url,...options.headers},body:options.raw??JSON.stringify(body)});
 try{
  assert.equal((await (await fetch(control.url+"/api/v1/status")).json()).knowledgeConfigured,true);
  assert.equal((await fetch(control.url+"/web/knowledge-session.mjs",{headers:{Origin:control.url}})).status,200);
  assert.equal((await call("list",{}, {headers:{Authorization:"Bearer "+other}})).status,401);
  assert.equal((await call("ingest-url",{id:"web",label:"Page",url:"https://example.org/"})).status,403);
  assert.equal((await call("ingest-url",{id:"web",label:"Page",url:"https://example.org/"},{headers:{Authorization:"Bearer "+other}})).status,401);
  for(const route of ["preview-sheet","ingest-sheet"])assert.equal((await call(route)).status,403);
  assert.equal((await call("refresh-url",{id:"web",revision:"a".repeat(64)})).status,403);
  assert.equal((await call("list",{}, {headers:{Origin:"https://bad.example"}})).status,403);
  assert.equal((await call("list",{path:"/etc/passwd"})).status,400);
  assert.equal((await call("list",{},{raw:'{"path":1,"path":2}'})).status,400);
  assert.equal((await call("search",{query:"x"},{raw:'{"query":"x","query":"y"}'})).status,400);
  assert.equal((await call("ingest",{id:"../bad",label:"X",text:"abc"})).status,400);
  assert.equal((await call("ingest",{id:"doc",label:"Notes",text:"x".repeat(262145)})).status,400);
  assert.equal((await call("ingest",{id:"doc",label:"Notes",text:"\ud800"})).status,400);
  const raw="Caffè e tè. 🌌 astronomia <strong>galattica</strong>";
  const add=await call("ingest",{id:"doc",label:"Notes",text:raw});
  assert.equal(add.status,200);const receipt=await add.json();
  assert.equal(receipt.sha256,createHash("sha256").update(raw).digest("hex"));
  assert.equal(receipt.changed,true);
  assert.equal((await (await call("ingest",{id:"doc",label:"Notes",text:raw})).json()).changed,false);
  const data=await (await call("search",{query:"caffe OR galattica"})).json();
  assert.equal((await (await call("search",{query:"caffe",source_id:"doc"})).json()).hits.length,1);
  assert.deepEqual((await (await call("search",{query:"caffe",source_id:"other"})).json()).hits,[]);
  for(const source_id of ["",null,["doc"],"../file"]){
   assert.equal((await call("search",{query:"caffe",source_id})).status,400);
  }
  assert.equal(data.hits.length,1);const hit=data.hits[0];
  assert.equal(hit.sha256,receipt.sha256);assert.equal(hit.text,[...raw].slice(hit.start,hit.end).join(""));
  await control.close();control=await start(config);
  const sources=(await (await call("list")).json()).sources;
  assert.equal(sources[0].sha256,receipt.sha256);
  assert.equal((await stat(store)).mode&0o777,0o700);
  assert.equal((await stat(join(store,"knowledge.sqlite3"))).mode&0o777,0o600);
  assert.equal((await call("ingest",{id:"doc",label:"Replacement",text:"Orione"})).status,200);
  assert.equal((await (await call("search",{query:"galattica"})).json()).hits.length,0);
  assert.equal((await (await call("delete",{id:"doc"})).json()).deleted,true);
  assert.deepEqual((await (await call("list")).json()).sources,[]);
  assert.equal((await fetch(control.url+"/api/v1/knowledge/list",{headers:{Authorization:"Bearer "+token}})).status,405);
  assert.equal((await call("arbitrary",{})).status,403); // unknown Origin-bearing route refused
 }finally{await control.close();await rm(root,{recursive:true,force:true});}
});
test("knowledge disabled by default and credentials cannot overlap inference",async()=>{
 const control=await start(null);
 try{
  assert.equal((await (await fetch(control.url+"/api/v1/status")).json()).knowledgeConfigured,false);
  assert.equal((await fetch(control.url+"/api/v1/knowledge/list",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:"{}"})).status,404);
 }finally{await control.close();}
 assert.throws(()=>createControlServer({inference:{port:8766,token:other,clientToken:token},knowledge:{store:"/tmp/index",token}}),/separate/);
 assert.throws(()=>createControlServer({knowledge:{store:"relative",token}}),/Invalid knowledge/);
});

test("operator web allowlist is opt-in and rejects forbidden targets before transport",async()=>{
 const root=await mkdtemp(join(tmpdir(),"strato-web-"));
 const control=await start({store:join(root,"store"),token,python,webHosts:"example.org"});
 try{
  assert.equal((await (await fetch(control.url+"/api/v1/status")).json()).knowledgeWebConfigured,true);
  const refresh=await fetch(control.url+"/api/v1/knowledge/refresh-url",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json",Origin:control.url},body:JSON.stringify({id:"gone",revision:"a".repeat(64)})});
  assert.equal(refresh.status,409);
  for(const url of ["http://127.0.0.1/","https://other.example/","file:///etc/passwd","https://example.org:8080/"]){
   const r=await fetch(control.url+"/api/v1/knowledge/ingest-url",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json",Origin:control.url},body:JSON.stringify({id:"web",label:"Page",url})});
   assert.equal(r.status,400);
  }
 }finally{await control.close();await rm(root,{recursive:true,force:true});}
});

test("spreadsheet bridge requires authentication, enforces preview binding and preserves sources",async()=>{
 const root=await mkdtemp(join(tmpdir(),"strato-sheets-"));
 const control=await start({store:join(root,"store"),token,python,sheets:true});
 const call=(action,body,key=token)=>fetch(control.url+"/api/v1/knowledge/"+action,{method:"POST",
  headers:{Authorization:"Bearer "+key,"Content-Type":"application/json",Origin:control.url},body:JSON.stringify(body)});
 try{
  assert.equal((await (await fetch(control.url+"/api/v1/status")).json()).knowledgeSheetsConfigured,true);
  assert.equal((await call("preview-sheet",{},other)).status,401);
  assert.equal((await call("preview-sheet",{format:"ods",data:"YWJj",sheet:""})).status,400);
  assert.equal((await call("preview-sheet",{format:"xlsx",data:Buffer.alloc(1048577).toString("base64"),sheet:""})).status,400);
  for(const format of ["xlsx","ods"]){
   const file=execFileSync(python,["-B",fileURLToPath(new URL("../../tests/workbook_fixture.py",import.meta.url)),format]);
   const upload={format,data:file.toString("base64"),sheet:"Survey"};
   const preview=await call("preview-sheet",upload);
   assert.equal(preview.status,200);
   const {text,original_sha256,sha256}=await preview.json();
   assert.match(text,/Torino/);assert.doesNotMatch(text,/Restricted/);
   assert.equal(original_sha256,createHash("sha256").update(file).digest("hex"));
   assert.equal(sha256,createHash("sha256").update(text).digest("hex"));
   assert.deepEqual((await (await call("list",{})).json()).sources,[]);
   const body={...upload,id:"sheet",label:"Survey",original_sha256,sha256};
   assert.equal((await call("ingest-sheet",body)).status,200);
   assert.equal((await call("ingest-sheet",{...body,sheet:"Internal"})).status,400);
   const {hits}=await (await call("search",{query:"Torino",source_id:"sheet"})).json();
   assert.equal(hits[0].source_format,format);
   assert.match(hits[0].text,/AA[45] \[cached\]/);
   assert.equal((await call("delete",{id:"sheet"})).status,200);
  }
 }finally{await control.close();await rm(root,{recursive:true,force:true});}
});
