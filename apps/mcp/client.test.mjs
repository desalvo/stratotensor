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
