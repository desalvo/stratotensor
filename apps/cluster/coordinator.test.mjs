// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {randomBytes} from "node:crypto";
import {coordinator,gateway} from "./coordinator.mjs";
import {encryptSnapshot} from "./snapshot.mjs";

const task={id:"test",capability:"inference",origin:"here",allowedNodes:["here"],
  memoryBytes:100,inputBytes:50,outputBytes:60,modelBytes:70,model:"tiny"};
const deny=()=>assert.fail("Unexpected RPC");
test("only explicit local test or authenticated gateway",()=>{
  for(const endpoint of ["http://localhost","http://127.0.0.1","https://example.com","file:///tmp/x"])
    assert.throws(()=>gateway(endpoint));
  for(const endpoint of ["http://10.1.1.1","http://a@127.0.0.1","http://127.0.0.1/user"])
    assert.throws(()=>gateway(endpoint,{localTest:true}));
  assert.throws(()=>coordinator(deny,"../other"));
});
test("reject arbitrary payloads, unbounded resources and effectful tools before I/O",async()=>{
  const api=coordinator(deny,"alpha");
  for(const extra of [{token:"x"},{id:"x/y"},{allowedNodes:[]},{model:"/usr/bin"},
      {memoryBytes:Infinity},{capability:"mcp-write"},{command:"x"}])
    await assert.rejects(api.submit({...task,...extra}),/Invalid|Unexpected field/);
  await assert.rejects(api.claim("test",[],0),/duration/);
  await assert.rejects(api.finish({scope:"beta"},"a".repeat(64)),/scope/);
});
test("authenticated dry-run, wrong scope, wrong key and duplicate jobs",async()=>{
  const key=randomBytes(32);
  const seal=jobs=>encryptSnapshot({scopeId:"a",mode:"cluster",revision:2,
    configuration:{format:"strato-job-ledger-v1"},jobs},key);
  const api=coordinator(deny,"b");
  const row={task,state:"pending"}, data=seal([row]);
  assert.deepEqual(await api.restore(data,key,"a"),{jobs:1,paused:1,applied:false,sourceRevision:2});
  await assert.rejects(api.restore(data,key,"x"),/recovery source/);
  await assert.rejects(api.restore(data,randomBytes(32),"a"));
  await assert.rejects(api.restore(seal([row,row]),key,"a"),/Duplicate/);
  await assert.rejects(coordinator(deny,"a").restore(data,key,"a"),/recovery source/);
});
test("reject partial snapshot and never retry an uncertain transaction",async()=>{
  await assert.rejects(coordinator(async()=>({more:true}),"a").backup(randomBytes(32)),/Expected/);
  let calls=0;
  const api=coordinator(async()=>{calls++;throw Error("transport timeout");},"a");
  await assert.rejects(api.submit(task),/timeout/);
  assert.equal(calls,1);
});
