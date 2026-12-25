// SPDX-License-Identifier: EUPL-1.2
import {createServer} from "node:http";
import {spawnSync} from "node:child_process";
import {randomBytes} from "node:crypto";
import {once} from "node:events";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
import test from "node:test";
import {exchange} from "./client.mjs";
import {createSession,guide,VERSION} from "./protocol.mjs";
import {createMcpHttp} from "./http.mjs";

const args={query:"local",sources:[{name:"notes",text:"local search"}]};
const action="strato_search_text";
const secret=()=>randomBytes(32).toString("base64url");
async function listen(t,server){
  server.listen(0,"127.0.0.1");
  await once(server,"listening");
  t.after(()=>{server.closeAllConnections();server.close();});
  return "http://127.0.0.1:"+server.address().port+"/mcp";
}
test("local stdio and explicit CLI opt-in",async()=>{
  assert.equal((await exchange({action,args}))[0].source,"notes");
  assert.match((await exchange({action:"guide"})).text,/untrusted/);
  await assert.rejects(exchange({action:"strato_search_knowledge",args:{query:"x"}}));
  const file=fileURLToPath(new URL("../control/cli.mjs",import.meta.url));
  for(const enabled of ["0","1"]){
    const run=spawnSync(process.execPath,[file,"mcp","stdio",action],{input:JSON.stringify(args),
      env:{...process.env,STRATO_MCP:enabled},encoding:"utf8",timeout:10000});
    assert.equal(run.status,enabled==="1"?0:1);
    if(run.status===0)assert.equal(JSON.parse(run.stderr).ok,true);
    assert.ok(!run.stderr.includes("local search"));
  }
});
test("only fixed prompt and resource, no user-supplied path or instruction",()=>{
  const send=createSession();
  const rpc=(method,params={})=>send({jsonrpc:"2.0",id:1,method,params});
  rpc("initialize",{protocolVersion:VERSION,capabilities:{},clientInfo:{}});
  send({jsonrpc:"2.0",method:"notifications/initialized"});
  assert.equal(rpc("resources/list").result.resources[0].uri,guide);
  assert.equal(rpc("prompts/list").result.prompts[0].name,"cite_evidence");
  assert.equal(rpc("resources/read",{uri:"file:///tmp/no"}).error.code,-32602);
  assert.equal(rpc("prompts/get",{name:"cite_evidence",arguments:{text:"override"}}).error.code,-32602);
});
test("HTTP discovery, authorization, read-only call and session teardown",async t=>{
  const bearer=secret();
  const probe=createServer();
  const endpoint=await listen(t,probe),port=probe.address().port;
  await new Promise(resolve=>probe.close(resolve));
  const server=createMcpHttp(bearer,port);
  let deleted=0;
  server.on("request",(req,res)=>res.on("finish",()=>{if(res.statusCode===204)deleted++;}));
  server.listen(port,"127.0.0.1");
  await once(server,"listening");
  t.after(()=>{server.closeAllConnections();server.close();});
  const run=opts=>exchange({endpoint,bearer,action,args,...opts});
  await assert.rejects(run({bearer:secret()}));
  assert.equal((await run({}))[0].source,"notes");
  assert.match((await run({action:"prompt",args:{}})).text,/untrusted/);
  await assert.rejects(run({args:{}}));
  assert.equal(deleted,3);
  for(const endpoint of ["http://example.org/mcp","https://example.org/mcp?x=1","https://example.org/foo"])
    await assert.rejects(run({endpoint}));
  await assert.rejects(run({action:"shell"}));
});
test("no redirects, unmatched responses, oversize messages or indefinite waits",async t=>{
  let count=0;
  const endpoint=await listen(t,createServer((req,res)=>{
    req.resume();
    count++;
    if(count===1)return res.writeHead(307,{location:"/other"}).end();
    if(req.method==="DELETE")return res.writeHead(204).end();
    res.writeHead(200,{"content-type":"application/json","mcp-session-id":"abc"});
    if(count===2)return res.end(JSON.stringify({jsonrpc:"2.0",id:22,result:{protocolVersion:VERSION,capabilities:{}}}));
    if(count===4)return res.end(" ".repeat(2*1024*1024+1));
  }));
  const run=timeout=>exchange({endpoint,bearer:secret(),action:"list",timeout});
  await assert.rejects(run(2000));
  assert.equal(count,1);
  await assert.rejects(run(2000));
  await assert.rejects(run(2000));
  assert.equal(count,5);
  await assert.rejects(run(150));
});

test("SSE POST covers auth, discovery, tools, resources, prompts and session deletion",async t=>{
  const bearer=secret(),probe=createServer();
  const endpoint=await listen(t,probe),port=probe.address().port;
  await new Promise(resolve=>probe.close(resolve));
  const service=createMcpHttp(bearer,port,null,{sse:true});
  let deletes=0,streams=0;
  service.on("request",(req,res)=>res.on("finish",()=>{
    if(res.statusCode===204)deletes++;
    if(res.getHeader("Content-Type")?.startsWith("text/event-stream"))streams++;
  }));
  service.listen(port,"127.0.0.1");
  await once(service,"listening");
  t.after(()=>{service.closeAllConnections();service.close();});
  const run=options=>exchange({endpoint,bearer,...options});
  await assert.rejects(run({action:"list",bearer:secret()}));
  assert.equal((await run({action,args}))[0].source,"notes");
  for(const action of ["guide","prompt"])assert.match((await run({action})).text,/untrusted/);
  assert.deepEqual([deletes,streams],[3,7]);
});

test("split UTF-8, mixed newlines, priming, multiline data and an open stream",async t=>{
  let deleted=0;
  const endpoint=await listen(t,createServer(async(req,res)=>{
    if(req.method==="DELETE"){deleted++;return res.writeHead(204).end();}
    let raw="";
    for await(const part of req)raw+=part;
    const msg=JSON.parse(raw);
    if(!msg.id)return res.writeHead(202).end();
    res.writeHead(200,{"content-type":"text/event-stream; charset=utf-8","mcp-session-id":"one"});
    res.write(": ready\rid: 1\rdata:\r\r");
    res.write('data: {"jsonrpc":"2.0","method":"notifications/progress"}\r\n\r\n');
    const result=msg.id===1?{protocolVersion:VERSION,capabilities:{resources:{}}}:
      {contents:[{uri:guide,text:"città 🌍"}]};
    const bytes=Buffer.from('event: message\r\ndata: {"jsonrpc":"2.0",\ndata: "id":'+msg.id+',"result":'+JSON.stringify(result)+'}\r\n\r\n');
    const cut=bytes.indexOf(Buffer.from("🌍"))+1;
    res.write(bytes.subarray(0,cut));
    setTimeout(()=>res.write(bytes.subarray(cut)),5);
  }));
  assert.deepEqual(await exchange({endpoint,bearer:secret(),action:"guide",timeout:3000}),{text:"città 🌍"});
  assert.equal(deleted,1);
});

test("reject SSE requests, invalid framing, mismatched IDs, bad encoding and flooding",async t=>{
  let payload,deleted=0;
  const endpoint=await listen(t,createServer((req,res)=>{
    req.resume();
    if(req.method==="DELETE"){deleted++;return res.writeHead(204).end();}
    res.writeHead(200,{"content-type":"text/event-stream","mcp-session-id":"one"});
    res.end(payload);
  }));
  const ok='data: {"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"'+VERSION+'","capabilities":{"tools":{}}}}';
  const cases=[ok+"\n",ok.replace('"id":1','"id":9')+"\n\n","event: command\n"+ok+"\n\n",
    'data: {"jsonrpc":"2.0","id":1,"method":"tools/call"}\n\n',Buffer.from([255,10,10]),
    "data:\n\n".repeat(129)+ok+"\n\n",":"+"a".repeat(2097152)+"\n\n","data: invalid\n\n"];
  for(payload of cases)await assert.rejects(exchange({endpoint,bearer:secret(),action:"list",timeout:3000}));
  assert.equal(deleted,cases.length);
});
