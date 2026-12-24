// SPDX-License-Identifier: EUPL-1.2
import {createServer} from "node:http";
import test from "node:test";
import assert from "node:assert/strict";
import {gateway} from "./coordinator.mjs";

const options={clusterId:"47",localTest:true,timeout:1000};
async function peer(t,history,name,respond){
  const server=createServer((req,res)=>{
    req.resume();
    history.push(name+req.url);
    const [status=200,id="47"]=respond(req.url);
    res.writeHead(status);
    res.end(JSON.stringify({header:{cluster_id:id,revision:"5"}}));
  });
  await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
  t.after(()=>server.close());
  return "http://127.0.0.1:"+server.address().port;
}
test("group validation happens before contacting any member",()=>{
  const a="http://127.0.0.1:3210",b="http://127.0.0.1:3211";
  for(const list of [[a],[a,a+"/"],[a,b,"http://example.org"],Array(6).fill(a)])
    assert.throws(()=>gateway(list,options));
  for(const clusterId of [undefined,47,"","-1","18446744073709551616"])
    assert.throws(()=>gateway([a,b],{...options,clusterId}));
});
test("linearizable read moves to a survivor and stays there",async t=>{
  const log=[];
  const a=await peer(t,log,"a",()=>[503]),b=await peer(t,log,"b",()=>[]);
  const rpc=gateway([a,b],options);
  await rpc("kv/range",{key:"YQ=="});
  await rpc("kv/range",{key:"YQ=="});
  await assert.rejects(rpc("kv/range",{serializable:true}));
  assert.deepEqual(log,["a/v3/kv/range","b/v3/kv/range","b/v3/kv/range"]);
});
test("deny foreign clusters, authorization failures and ambiguous write retries",async t=>{
  const log=[];
  let response;
  const a=await peer(t,log,"a",path=>response(path)),b=await peer(t,log,"b",()=>[]);
  const rpc=gateway([a,b],options);
  for(const code of [401,403,409,500,301]){
    response=()=>[code];
    await assert.rejects(rpc("kv/range",{}));
    assert.deepEqual(log.splice(0),["a/v3/kv/range"]);
  }
  response=()=>[200,"48"];
  await assert.rejects(rpc("kv/txn",{}),/Wrong cluster/);
  assert.deepEqual(log.splice(0),["a/v3/maintenance/status"]);
  for(const op of ["kv/txn","lease/grant"]){
    response=path=>path.endsWith("status")?[]:[503];
    await assert.rejects(rpc(op,{}));
    assert.deepEqual(log.splice(0),["a/v3/maintenance/status","a/v3/"+op]);
  }
});
