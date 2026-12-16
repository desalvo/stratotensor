// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {createMcpHttp} from "./http.mjs";
import {createServer} from "node:net";
import {randomBytes} from "node:crypto";
test("authenticated HTTP session",async()=>{
  const probe=createServer();await new Promise(r=>probe.listen(0,"127.0.0.1",r));
  const port=probe.address().port;await new Promise(r=>probe.close(r));
  const token=randomBytes(32).toString("base64url"),server=createMcpHttp(token,port);
  await new Promise(r=>server.listen(port,"127.0.0.1",r));
  try{
    const url="http://127.0.0.1:"+port+"/mcp";
    const headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json, text/event-stream"};
    const post=(body,h=headers)=>fetch(url,{method:"POST",headers:h,body:JSON.stringify(body)});
    const init={jsonrpc:"2.0",id:1,method:"initialize",params:{protocolVersion:"2025-11-25",capabilities:{},clientInfo:{name:"test",version:"1"}}};
    assert.equal((await post(init,{})).status,401);
    assert.equal((await post(init,{...headers,Origin:"https://bad.example"})).status,403);
    const response=await post(init);assert.equal(response.status,200);
    const sid=response.headers.get("mcp-session-id");assert.ok(sid);await response.json();
    const h={...headers,"Mcp-Session-Id":sid,"MCP-Protocol-Version":"2025-11-25"};
    assert.equal((await post({jsonrpc:"2.0",method:"notifications/initialized"},h)).status,202);
    const list=await post({jsonrpc:"2.0",id:2,method:"tools/list"},h);
    assert.equal((await list.json()).result.tools.length,3);
    assert.equal((await fetch(url,{method:"DELETE",headers:h})).status,204);
    assert.equal((await post({jsonrpc:"2.0",id:3,method:"tools/list"},h)).status,404);
  }finally{server.closeAllConnections();await new Promise(r=>server.close(r));}
});
