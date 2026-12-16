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
  assert.equal((await fetch(url+"/web/")).status,404);
  assert.equal((await fetch(url+"/api/v1/status",{method:"POST"})).status,405);
  assert.equal((await fetch(url+"/api/v1/status",{headers:{Origin:"https://bad.example"}})).status,403);
 }finally{server.closeAllConnections();await new Promise(r=>server.close(r));}
});
