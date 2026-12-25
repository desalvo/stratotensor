// SPDX-License-Identifier: EUPL-1.2
// A disposable authenticated control server. No model or external requests.
import {exchange} from "../apps/mcp/client.mjs";
import {createControlServer} from "../apps/control/server.mjs";
import {createServer} from "node:http";
import {randomBytes,createHash} from "node:crypto";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
import {performance} from "node:perf_hooks";

const store=await mkdtemp(join(tmpdir(),"strato-counts-"));
const password=randomBytes(24).toString("hex");
const inputs=[["A","Orion",12],["B","Aster",43],["C","Vega",8]];
const expected=inputs.map(([source,,count])=>({source,count}));
const listen=(s,p=0)=>new Promise((resolve,reject)=>{
  s.once("error",reject);
  s.listen(p,"127.0.0.1",()=>resolve(s.address().port));
});
const close=s=>new Promise(resolve=>{s.closeAllConnections();s.close(resolve);});
let server;
try{
  execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],
     {input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:store}});
  const probe=createServer(),port=await listen(probe);
  await close(probe);
  server=createControlServer({port,knowledge:{store,accounts:true},studio:true});
  await listen(server,port);
  const base="http://127.0.0.1:"+port;
  let token="",sid="";
  const send=async(path,body,extra={})=>{
    const response=await fetch(base+path,{method:"POST",redirect:"error",signal:AbortSignal.timeout(15000),
      headers:{"Content-Type":"application/json",...token&&{Authorization:"Bearer "+token},...extra},
      body:JSON.stringify(body)});
    assert.ok(response.ok,path+" failed "+response.status);
    return response;
  };
  const post=async(path,body)=>(await send("/api/v1/"+path,body)).json();
  token=(await post("account/login",{name:"admin",password})).token;
  for(const name of ["mcp","rag"])await post("sandbox/plugin-set",{name,enabled:true});
  const hashes=[];
  for(const [id,name,count] of inputs){
    const text=name+" keeps "+count+" snapshots.";
    hashes.push(createHash("sha256").update(text).digest("hex"));
    await post("knowledge/ingest",{id,label:name,text});
  }
  await post("knowledge/activate",{ids:inputs.map(x=>x[0])});
  const version="2025-11-25";
  const rpc=msg=>send("/mcp",{jsonrpc:"2.0",...msg},{Accept:"application/json, text/event-stream",
      ...sid&&{"Mcp-Session-Id":sid,"Mcp-Protocol-Version":version}});
  const init=await rpc({method:"initialize",id:1,params:{protocolVersion:version,capabilities:{},clientInfo:{name:"counts",version:"1"}}});
  sid=init.headers.get("mcp-session-id");
  assert.ok(sid);await init.json();
  await (await rpc({method:"notifications/initialized"})).arrayBuffer();
  let counter=1;
  const patterns=inputs.map(([,name])=>({prefix:name+" keeps",suffix:"snapshots."}));
  const read=async patterns=>{
    const {result}=await (await rpc({id:++counter,method:"tools/call",
       params:{name:"strato_read_counts",arguments:{patterns}}})).json();
    assert.equal(result.isError,undefined);
    assert.deepEqual(result.structuredContent,JSON.parse(result.content[0].text));
    assert.equal(result.structuredContent.generated_tokens,0);
    return result.structuredContent.results;
  };
  const batch=()=>read(patterns);
  const separate=async()=>{
    const rows=[];
    for(const pattern of patterns)rows.push(...await read([pattern]));
    return rows;
  };
  const reference=await batch();
  assert.deepEqual(reference.map(r=>r.value),expected);
  assert.deepEqual(reference.map(r=>r.evidence.sha256),hashes);
  assert.deepEqual(await separate(),reference);
  // Check authenticated client/server interoperability outside the timed trials.
  for(const preferSse of [false,true]){
    const verified=await exchange({endpoint:base+"/mcp",bearer:token,preferSse,
      action:"strato_read_counts",args:{patterns}});
    assert.deepEqual(verified.results,reference);
  }
  const samples_ms={batch:[],separate:[]};
  const order=[batch,separate];
  for(let trial=0;trial<8;++trial){
    for(const method of order.reverse()){
      const start=performance.now();
      const results=await method();
      samples_ms[method.name].push(performance.now()-start);
      assert.deepEqual(results,reference);
    }
  }
  const median=values=>{
    const sorted=values.slice().sort((x,y)=>x-y);
    return (sorted[3]+sorted[4])/2;
  };
  const median_ms={batch:median(samples_ms.batch),separate:median(samples_ms.separate)};
  console.log(JSON.stringify({classification:"local-mcp-counts",ranking_eligible:false,generated_tokens:0,
    transport:"authenticated HTTP on loopback",inputs,reference,samples_ms,median_ms,
    ratio:median_ms.separate/median_ms.batch},null,2));
}finally{
  if(server?.listening)await close(server);
  await rm(store,{recursive:true,force:true});
}
