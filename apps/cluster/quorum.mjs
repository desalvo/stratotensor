// SPDX-License-Identifier: EUPL-1.2
// Disposable integration lab only. Three local processes with separate Raft logs.
import assert from "node:assert/strict";
import {spawn,execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {once} from "node:events";
import {createHash,randomBytes} from "node:crypto";
import {setTimeout as sleep} from "node:timers/promises";
import {coordinator,gateway} from "./coordinator.mjs";

const dir=await mkdtemp(join(tmpdir(),"strato-quorum-"));
const members=[0,1,2],url=i=>"http://127.0.0.1:"+(19379+10*i);
const peer=i=>"http://127.0.0.1:"+(19380+10*i);
const endpoints=members.map(i=>gateway(url(i),{localTest:true,timeout:2500}));
const view=members.map(i=>coordinator(endpoints[i],"alpha"));
const token=randomBytes(16).toString("hex");
const children=[];
function start(i){
  const child=spawn(process.argv[2]||"etcd",["--name","n"+i,"--data-dir",join(dir,"n"+i),
    "--listen-client-urls",url(i),"--advertise-client-urls",url(i),
    "--listen-peer-urls",peer(i),"--initial-advertise-peer-urls",peer(i),
    "--initial-cluster",members.map(j=>"n"+j+"="+peer(j)).join(","),
    "--initial-cluster-token",token,"--initial-cluster-state","new","--log-level","error","--logger","zap"],
    {stdio:["ignore","ignore","inherit"]});
  children[i]=child;
}
async function kill(i){
  const child=children[i];
  if(child && child.exitCode===null && !child.signalCode){
    const ended=once(child,"exit");
    child.kill("SIGKILL");
    await ended;
  }
}
async function eventually(fn){
  const end=Date.now()+30000;
  for(;;){
    try{return await fn();}
    catch(error){if(Date.now()>=end)throw error;await sleep(300);}
  }
}
const task={id:"race",capability:"inference",origin:"edge",allowedNodes:["edge","fast"],
  memoryBytes:4096,inputBytes:1024,outputBytes:1024,modelBytes:4*1024**3,model:"tiny"};
const edge={id:"edge",ready:true,capabilities:["inference","training","rag","mcp-read"],
  freeBytes:8192,cachedModels:["tiny"],queueMs:0,computeMs:1000};
const remote={...edge,id:"fast",computeMs:5,mbps:8,rttMs:70,cachedModels:[]};
const hash=x=>createHash("sha256").update(x).digest("hex");
try{
  members.forEach(start);
  const statuses=await eventually(async()=>{
    const rows=await Promise.all(endpoints.map(r=>r("maintenance/status",{})));
    assert.equal(new Set(rows.map(r=>r.header.member_id)).size,3);
    assert.ok(rows.every(r=>r.leader && r.leader===rows[0].leader));
    await Promise.all(view.map(v=>v.read("race")));
    return rows;
  });
  const leader=statuses.findIndex(r=>r.header.member_id===r.leader);
  assert.ok(leader>=0);
  const [a,b]=members.filter(i=>i!==leader);
  const revisions=await Promise.all(view.map(v=>v.submit(task)));
  assert.equal(new Set(revisions).size,1);
  await assert.rejects(view[a].submit({...task,model:"other"}),/reused/);
  assert.equal(await coordinator(endpoints[b],"beta").read(task.id),null);
  const claims=await Promise.allSettled(view.map(v=>v.claim(task.id,[edge,remote],3)));
  const owners=claims.filter(c=>c.status==="fulfilled");
  assert.equal(owners.length,1);
  assert.ok(claims.every(c=>c.status==="fulfilled" || /Conflict/.test(c.reason.message)));
  const old=owners[0].value;
  assert.equal(old.node,"edge");
  console.log("Three gateways, isolated scope, one owner, low-bandwidth placement OK");
  await kill(leader);
  await eventually(async()=>assert.equal((await view[a].read(task.id)).state,"pending"));
  await sleep(5500);
  const owner=await view[b].claim(task.id,[{...remote,cachedModels:["tiny"]},edge]);
  assert.equal(owner.node,"fast");
  assert.ok(BigInt(owner.fence)>BigInt(old.fence));
  await assert.rejects(view[a].finish(old,hash("stale")),/Conflict/);
  await assert.rejects(view[a].finish({...owner,node:"edge"},hash("wrong")),/Conflict/);
  await view[a].finish(owner,hash("valid"));
  assert.equal((await view[b].read(task.id)).digest,hash("valid"));
  await assert.rejects(view[b].finish(owner,hash("duplicate")),/Stale/);
  console.log("Leader loss, lease expiry, migration and stale owner rejection OK");
  await kill(b);
  await assert.rejects(view[a].read(task.id));
  await assert.rejects(view[a].submit({...task,id:"minority"}));
  console.log("Minority did not acknowledge reads or writes");
  // A timed-out proposal may commit after recovery. Reconcile by ID.
  start(b);start(leader);
  await eventually(async()=>{
    for(const v of view)assert.equal((await v.read(task.id)).digest,hash("valid"));
  });
  if(await view[a].read("minority"))await view[a].cancel("minority");
  await view[a].submit({...task,id:"cancel"});
  const cancelled=await view[b].claim("cancel",[edge]);
  await view[leader].cancel("cancel");
  await assert.rejects(view[b].finish(cancelled,hash("late")),/Stale/);
  let checkpoint;
  for(const [i,capability] of ["training","inference","rag","mcp-read"].entries()){
    const api=view[i%3];
    await api.submit({...task,id:capability,capability});
    const receipt=await view[(i+1)%3].claim(capability,[edge],120);
    const result=capability==="mcp-read" ?
      execFileSync(process.execPath,["benchmarks/mcp_counts.mjs"],{timeout:90000}) :
      execFileSync("python3",["-IB","apps/cluster/fixture.py",capability],
        {timeout:60000,input:capability==="inference"?checkpoint:undefined});
    if(capability==="training")checkpoint=result;
    await view[(i+2)%3].finish(receipt,hash(result));
    assert.equal((await api.read(capability)).digest,hash(result));
    console.log("Recorded local workload",capability);
  }
  await view[a].submit({...task,id:"active"});
  const active=await view[b].claim("active",[edge]);
  const key=randomBytes(32),archive=await view[leader].backup(key);
  const restored=coordinator(endpoints[b],"recovery");
  const plan=await restored.restore(archive,key,"alpha");
  assert.ok(plan.jobs>=7 && plan.paused===1);
  assert.equal(await restored.read("race"),null);
  assert.ok((await restored.restore(archive,key,"alpha",{apply:true})).applied);
  assert.equal((await restored.read("race")).digest,hash("valid"));
  assert.equal((await restored.read("cancel")).state,"cancelled");
  assert.equal((await restored.read("active")).state,"paused");
  await assert.rejects(restored.claim("active",[edge]),/unavailable/);
  await assert.rejects(restored.finish(active,hash("old")),/scope/);
  await assert.rejects(restored.restore(archive,key,"alpha",{apply:true}),/Conflict/);
  console.log("Quorum recovery, cancellation, encrypted export and isolated restore OK",plan);
}finally{
  await Promise.all(members.map(kill));
  await rm(dir,{recursive:true,force:true});
}
