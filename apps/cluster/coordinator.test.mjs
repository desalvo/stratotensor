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
  for(const extra of [{token:randomBytes(32).toString("hex")},{id:"x/y"},{allowedNodes:[]},{model:"/usr/bin"},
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

import {publish,main} from "./ledger-cli.mjs";
import {chmod,mkdtemp,readFile,readdir,rm,stat,symlink} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";

test("private archive publication never overwrites and rejects unsafe destinations",
  {skip:process.platform==="win32"},async t=>{
  const root=await mkdtemp(join(tmpdir(),"ledger-"));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const key=randomBytes(32);
  const data=encryptSnapshot({scopeId:"alpha",mode:"cluster",revision:2,
    configuration:{format:"strato-job-ledger-v1"},jobs:[{task,state:"pending"}]},key);
  const a=await publish(root,data,key,"alpha");
  const b=await publish(root,data,key,"alpha");
  assert.notEqual(a.name,b.name);
  assert.equal((await stat(join(root,a.name))).mode&0o777,0o600);
  assert.deepEqual(JSON.parse(await readFile(join(root,b.name),"utf8")),data);
  await assert.rejects(publish(root,data,key,"beta"));
  await assert.rejects(publish(root,data,randomBytes(32),"alpha"));
  assert.equal((await readdir(root)).length,2);
  await symlink(root,join(root,"link"));
  await assert.rejects(publish(join(root,"link"),data,key,"alpha"));
  await chmod(root,0o755);
  await assert.rejects(publish(root,data,key,"alpha"),/Private/);
  await assert.rejects(main(["restore","bad","bad","alpha","--force"]),/arguments/);
});

import {checkpointStore} from "./ledger-cli.mjs";
import {createHash} from "node:crypto";
import {writeFile} from "node:fs/promises";
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const here={id:"here",ready:true,capabilities:["training","inference"],freeBytes:1000,
  cachedModels:[],queueMs:0,computeMs:1};
const train={...task,capability:"training"};

// Model atomic revision, absence and owner comparisons locally. The quorum
// suite exercises the same operations with independent etcd voters.
function store(){
  const rows=new Map();
  let rev=1,lease=100;
  return async(path,req)=>{
    if(path==="lease/grant")return {TTL:req.TTL,ID:String(++lease)};
    if(path==="kv/range"){
      const kvs=req.range_end?[...rows.values()].filter(r=>Buffer.from(r.key,"base64").toString()
        .startsWith(Buffer.from(req.key,"base64").toString())):[rows.get(req.key)].filter(Boolean);
      return {kvs,header:{revision:String(rev)}};
    }
    assert.equal(path,"kv/txn");
    for(const c of req.compare){
      const row=rows.get(c.key);
      if(c.target==="MOD"?row?.mod_revision!==c.mod_revision:
         c.target==="VALUE"?row?.value!==c.value:row!==undefined)return {succeeded:false};
    }
    const revision=String(++rev);
    for(const {request_put:put,request_delete_range:del} of req.success){
      if(del)rows.delete(del.key);
      else rows.set(put.key,{...put,mod_revision:revision});
    }
    return {succeeded:true,header:{revision}};
  };
}

test("only one renewal wins and stale workers cannot publish or pause",async()=>{
  const api=coordinator(store(),"local");
  await api.submit(train);
  const lease=await api.claim(train.id,[here]);
  const attempts=await Promise.allSettled([api.renew(lease),api.renew(lease)]);
  const won=attempts.filter(x=>x.status==="fulfilled");
  assert.equal(won.length,1);
  const owner=won[0].value;
  await assert.rejects(api.finish(lease,sha("x")),/Conflict/);
  await assert.rejects(api.pause(lease,sha("x"),()=>Buffer.from("x")),/Conflict/);
  await assert.rejects(api.renew({...owner,node:"other"}),/Conflict/);
  await assert.rejects(api.renew(owner,3601),/duration/);
  await assert.rejects(api.pause(owner,sha("state"),()=>Buffer.from("wrong")),/bytes/);
  await api.pause(owner,sha("state"),()=>Buffer.from("state"));
  await assert.rejects(api.renew(owner),/Stale/);
  await api.cancel(train.id);
  assert.equal((await api.read(train.id)).state,"cancelled");
  await api.submit({...task,id:"other"});
  await assert.rejects(api.pause(await api.claim("other",[here]),sha("data")),/Training/);
});

test("checkpoint archive deduplicates bytes, authenticates dry run and fences resume",async()=>{
  const rpc=store(),api=coordinator(rpc,"origin"),dest=coordinator(rpc,"fresh");
  const bytes=randomBytes(256),checkpoint=sha(bytes),key=randomBytes(32);
  for(const id of ["a","b"]){
    await api.submit({...train,id});
    await api.pause(await api.claim(id,[here]),checkpoint,()=>bytes);
  }
  await assert.rejects(api.backup(key),/store/);
  await assert.rejects(api.backup(key,{loadCheckpoint:()=>Buffer.from("other")}),/bytes/);
  let loads=0,writes=0;
  const archive=await api.backup(key,{loadCheckpoint:()=>{loads++;return bytes;}});
  assert.equal(loads,1);
  assert.ok(!JSON.stringify(archive).includes(bytes.toString("base64")));
  const saveCheckpoint=(name,data)=>{assert.equal(name,checkpoint);assert.deepEqual(data,bytes);writes++;};
  const dry=await dest.restore(archive,key,"origin",{saveCheckpoint});
  assert.equal(dry.paused,2);
  assert.equal(dry.checkpointBytes,256);
  assert.equal(writes,0);
  await assert.rejects(dest.restore(archive,key,"origin",{apply:true}),/store/);
  await assert.rejects(dest.restore(archive,key,"origin",{apply:true,saveCheckpoint:()=>{throw Error("disk");}}),/disk/);
  assert.equal(await dest.read("a"),null);
  await dest.restore(archive,key,"origin",{apply:true,saveCheckpoint});
  assert.equal(writes,1);
  const {revision}=await dest.read("a");
  await assert.rejects(dest.resume("a",revision),/store/);
  await assert.rejects(dest.resume("a",revision,()=>Buffer.from("wrong")),/bytes/);
  await dest.resume("a",revision,()=>bytes);
  await assert.rejects(dest.resume("a",revision,()=>bytes),/Stale/);
  const next=await dest.claim("a",[here]);
  assert.equal(next.checkpoint,checkpoint);
  await dest.finish(next,sha("new"));
  assert.equal((await dest.read("a")).state,"done");
});

test("reject omitted, unrelated or corrupt checkpoint data even with an authentic envelope",async()=>{
  const dest=coordinator(deny,"fresh"),key=randomBytes(32);
  const bytes=randomBytes(24),digest=sha(bytes);
  const state={scopeId:"src",mode:"cluster",revision:2,configuration:{format:"strato-job-ledger-v2"},
    jobs:[{task:train,state:"paused",checkpoint:digest}]};
  for(const checkpoints of [[],[{sha:sha("other"),bytes:bytes.toString("base64")}],
      [{sha:digest,bytes:"YQ=="}],[{sha:digest,bytes:"Z"}]]){
    await assert.rejects(dest.restore(encryptSnapshot({...state,checkpoints},key),key,"src"),/checkpoint/);
  }
});

test("private checkpoint files reject substitution, links and unsafe paths",{skip:process.platform==="win32"},async t=>{
  const dir=await mkdtemp(join(tmpdir(),"blob-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const bytes=randomBytes(300),name=sha(bytes);
  const blobs=checkpointStore(dir);
  await blobs.saveCheckpoint(name,bytes);
  await blobs.saveCheckpoint(name,bytes);
  assert.deepEqual(await blobs.loadCheckpoint(name),bytes);
  assert.deepEqual(await readdir(dir),[name]);
  await assert.rejects(blobs.loadCheckpoint("../data"));
  await writeFile(join(dir,name),"other");
  await assert.rejects(blobs.saveCheckpoint(name,bytes),/digest/);
  await symlink(join(dir,name),join(dir,sha("other")));
  await assert.rejects(blobs.loadCheckpoint(sha("other")));
  await assert.rejects(main(["resume","no","item","42"]),/arguments/);
});

test("job cancellation during checkpoint I/O defeats stale pause and resume",async()=>{
  for(const operation of ["pause","resume"]){
    const api=coordinator(store(),"local");
    await api.submit(train);
    const worker=await api.claim(train.id,[here]);
    const data=Buffer.from("snapshot"),digest=sha(data);
    const cancel=async()=>{await api.cancel(train.id);return data;};
    if(operation==="pause")await assert.rejects(api.pause(worker,digest,cancel),/Conflict/);
    else{
      const rev=await api.pause(worker,digest,()=>data);
      await assert.rejects(api.resume(train.id,rev,cancel),/Conflict/);
    }
    assert.equal((await api.read(train.id)).state,"cancelled");
  }
});
