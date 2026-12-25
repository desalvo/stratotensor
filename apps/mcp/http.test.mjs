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

test("managed owners have separate session quotas and cannot reuse or delete another session",async t=>{
  const tokens=[randomBytes(32).toString("base64url"),randomBytes(32).toString("base64url")];
  const probe=createServer();
  await new Promise(resolve=>probe.listen(0,"127.0.0.1",resolve));
  const port=probe.address().port;
  await new Promise(resolve=>probe.close(resolve));
  const server=createMcpHttp(null,port,{authorize:req=>tokens.find(s=>"Bearer "+s===req.headers.authorization)});
  await new Promise(resolve=>server.listen(port,"127.0.0.1",resolve));
  t.after(()=>{server.closeAllConnections();server.close();});
  const init={jsonrpc:"2.0",method:"initialize",id:1,params:{protocolVersion:"2025-11-25",capabilities:{},clientInfo:{}}};
  const send=async(i,method="POST",sid=null,accept="text/event-stream, application/json")=>{
    const response=await fetch("http://127.0.0.1:"+port+"/mcp",{method,headers:{
      authorization:"Bearer "+tokens[i],accept,"content-type":"application/json",
      ...sid&&{"Mcp-Session-Id":sid,"MCP-Protocol-Version":"2025-11-25"}},
      body:method==="POST"?JSON.stringify(sid?{jsonrpc:"2.0",method:"ping",id:2}:init):undefined});
    await response.arrayBuffer();
    return response;
  };
  for(const accept of ["application/json, text/event-stream;q=0","application/jsonp, text/event-stream"]){
    assert.equal((await send(0,"POST",null,accept)).status,406);
  }
  const first=await send(0);
  assert.match(first.headers.get("content-type"),/^text\/event-stream/);
  const sid=first.headers.get("mcp-session-id");
  assert.ok(sid);
  for(let i=1;i<8;i++)assert.equal((await send(0)).status,200);
  assert.equal((await send(0)).status,429);
  assert.equal((await send(1)).status,200);
  for(const method of ["POST","DELETE"])assert.equal((await send(1,method,sid)).status,404);
  assert.equal((await send(0,"DELETE",sid)).status,204);
  assert.equal((await send(0)).status,200);
});
