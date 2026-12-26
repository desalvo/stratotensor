// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {createServer} from "node:net";
import {createControlServer} from "./server.mjs";
test("headless service and optional GUI route isolation",async()=>{
 const probe=createServer();await new Promise(r=>probe.listen(0,"127.0.0.1",r));const port=probe.address().port;await new Promise(r=>probe.close(r));
 const server=createControlServer({port,studio:false,devicePath:"/nonexistent/strato-devices"});
 await new Promise(r=>server.listen(port,"127.0.0.1",r));
 try{
  const url="http://127.0.0.1:"+port;
  const s=await fetch(url+"/api/v1/status");assert.equal(s.status,200);assert.equal((await s.json()).modelExecution,false);
  assert.deepEqual(await (await fetch(url+"/api/v1/devices")).json(),{available:false,devices:[]});
  for(const path of ["/","/web","/web/"])assert.equal((await fetch(url+path)).status,404);
  assert.equal((await fetch(url+"/api/v1/status",{method:"POST"})).status,405);
  assert.equal((await fetch(url+"/api/v1/status",{headers:{Origin:"https://bad.example"}})).status,403);
 }finally{server.closeAllConnections();await new Promise(r=>server.close(r));}
});

test("optional Studio serves only explicitly registered browser assets",async()=>{
 const probe=createServer();await new Promise(r=>probe.listen(0,"127.0.0.1",r));const port=probe.address().port;await new Promise(r=>probe.close(r));
 const server=createControlServer({port,studio:true,devicePath:"/nonexistent/strato-devices"});
 await new Promise(r=>server.listen(port,"127.0.0.1",r));
 try{
  const url="http://127.0.0.1:"+port;
  for(const method of ["GET","HEAD"]){
   for(const path of ["/","/web"]){
    const redirect=await fetch(url+path,{method,redirect:"manual"});
    assert.equal(redirect.status,307);
    assert.equal(redirect.headers.get("location"),"/web/");
    assert.equal((await fetch(url+path,{method})).status,200);
   }
  }
  const query=await fetch(url+"/?next=https://other.example");
  assert.equal(query.url,url+"/web/?next=https://other.example");
  assert.equal(query.status,200);
  assert.equal((await fetch(url+"/",{headers:{Origin:"https://bad.example"}})).status,403);
  assert.equal((await fetch(url+"/",{method:"POST"})).status,405);
  assert.equal((await fetch(url+"/api/missing")).status,404);
  const index=await fetch(url+"/web/");
  assert.equal(index.status,200);
  const html=await index.text();
  assert.ok(html.includes("StratoTensor"));
  for(const csp of [index.headers.get("content-security-policy"),html.match(/http-equiv="Content-Security-Policy" content="([^"]+)"/)[1]]){
   assert.match(csp,/; media-src blob:;/);
   assert.match(csp,/; script-src 'self';/);
   assert.match(csp,/; object-src 'none';/);
  }
  assert.ok(index.headers.get("content-security-policy").includes("frame-ancestors 'none'"));
  for(const path of ["/web/app.mjs","/web/inference-session.mjs","/web/knowledge-session.mjs","/shared/workflows.mjs","/shared/inference-stream.mjs","/web/assets/mark.svg"]){assert.equal((await fetch(url+path)).status,200);assert.equal((await fetch(url+path,{headers:{Origin:url}})).status,200);assert.equal((await fetch(url+path,{headers:{Origin:"https://bad.example"}})).status,403);}
  for(const path of ["/control/cli.mjs","/cluster/snapshot.mjs","/web/%2e%2e/control/cli.mjs","/web/README.md"])assert.equal((await fetch(url+path)).status,404);
 }finally{server.closeAllConnections();await new Promise(r=>server.close(r));}
});
