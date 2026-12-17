// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createSession} from "./protocol.mjs";
const req=(method,params={},id=1)=>({jsonrpc:"2.0",id,method,params});
const init=req("initialize",{protocolVersion:"2025-11-25",capabilities:{},clientInfo:{name:"test",version:"1"}});
const notification={jsonrpc:"2.0",method:"notifications/initialized"};
test("handshake and read-only tool discovery",()=>{
  const d=createSession();
  assert.equal(d(req("tools/list")).error.code,-32000);
  assert.equal(d(init).result.protocolVersion,"2025-11-25");
  assert.equal(d(notification),null);
  const ts=d(req("tools/list")).result.tools;
  assert.equal(ts.length,3);assert.ok(ts.every(t=>t.annotations.readOnlyHint));
  assert.equal(d(req("tools/call",{name:"shell",arguments:{}})).error.code,-32602);
});
test("bounded search and export",()=>{
  const d=createSession();d(init);d(notification);
  const call=(name,args)=>d(req("tools/call",{name,arguments:args})).result;
  const r=call("strato_search_text",{query:"retrieval",sources:[{name:"notes",text:"retrieval and inference"}]});
  assert.equal(JSON.parse(r.content[0].text)[0].source,"notes");
  assert.equal(call("strato_export_text",{title:"Test",text:"Hello",format:"txt"}).isError,undefined);
  assert.equal(call("strato_export_text",{title:"Test",text:"Hello",format:"exe"}).isError,true);
  assert.equal(call("strato_search_text",{query:"q",sources:[{name:"bad",text:"a".repeat(262145)}]}).isError,true);
});
test("actual stdio JSON-RPC framing",()=>{
  const p=spawnSync(process.execPath,[new URL("./server.mjs",import.meta.url).pathname],{env:{...process.env,STRATO_MCP:"1"},input:[init,notification,req("tools/list",{},2)].map(x=>JSON.stringify(x)).join("\n")+"\n",encoding:"utf8",timeout:5000});
  assert.equal(p.status,0,p.stderr);
  const messages=p.stdout.trim().split("\n").map(JSON.parse);
  assert.equal(messages.length,2);assert.equal(messages[1].id,2);assert.equal(messages[1].result.tools.length,3);
});
