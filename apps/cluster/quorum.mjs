// SPDX-License-Identifier: EUPL-1.2
// Disposable integration lab only. Three local processes with separate Raft logs.
import assert from "node:assert/strict";
import {spawn,execFileSync} from "node:child_process";
import {mkdtemp,rm,writeFile,readFile,mkdir,readdir} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {once} from "node:events";
import {createHash,randomBytes} from "node:crypto";
import {setTimeout as sleep} from "node:timers/promises";
import https from "node:https";
import {constrainedLink} from "./lab-link.mjs";
import {checkpointStore} from "./ledger-cli.mjs";
import {coordinator,gateway} from "./coordinator.mjs";

const dir=await mkdtemp(join(tmpdir(),"strato-quorum-"));
// Ephemeral lab certificates. No shared or long-lived private keys.
const path=file=>join(dir,file);
const openssl=(...args)=>execFileSync("openssl",args,{cwd:dir,stdio:"ignore"});
async function issue(name,purpose){
  openssl("req","-new","-newkey","rsa:2048","-nodes","-subj","/CN="+name,
    "-keyout",name+".key","-out",name+".csr");
  await writeFile(path(name+".ext"),"basicConstraints=CA:FALSE\nsubjectAltName=IP:127.0.0.1\nextendedKeyUsage="+purpose+"\n");
  openssl("x509","-req","-in",name+".csr","-CA","ca.crt","-CAkey","ca.key","-CAcreateserial",
    "-days","1","-extfile",name+".ext","-out",name+".crt");
}
const members=[0,1,2],url=i=>"https://127.0.0.1:"+(19379+10*i);
const peer=i=>"http://127.0.0.1:"+(19380+10*i);
const tls=["--cert-file",path("server.crt"),"--key-file",path("server.key"),
  "--trusted-ca-file",path("ca.crt"),"--client-cert-auth=true"];
const token=randomBytes(16).toString("hex");
const children=[];
function start(i){
  const child=spawn(process.argv[2]||"etcd",[...tls,"--name","n"+i,"--data-dir",join(dir,"n"+i),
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
  openssl("req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=labCA",
    "-addext","basicConstraints=critical,CA:TRUE","-keyout","ca.key","-out","ca.crt");
  await issue("server","serverAuth,clientAuth");
  await issue("scheduler","clientAuth");
  const ca=await readFile(path("ca.crt"));
  const credentials={ca,cert:await readFile(path("scheduler.crt")),key:await readFile(path("scheduler.key"))};
  const endpoints=members.map(i=>gateway(url(i),{...credentials,timeout:2500}));
  const view=members.map(i=>coordinator(endpoints[i],"alpha"));
  members.forEach(start);
  const statuses=await eventually(async()=>{
    const rows=await Promise.all(endpoints.map(r=>r("maintenance/status",{})));
    assert.equal(new Set(rows.map(r=>r.header.member_id)).size,3);
    assert.ok(rows.every(r=>r.leader && r.leader===rows[0].leader));
    await Promise.all(view.map(v=>v.read("race")));
    return rows;
  });
  const anonymous=await new Promise(resolve=>{
    const req=https.get(url(0)+"/health",{ca,agent:false,signal:AbortSignal.timeout(3000)},res=>{
      res.resume();resolve("http-"+res.statusCode);
    });
    req.on("error",err=>resolve(err.code));
  });
  assert.match(anonymous,/CERTIFICATE_REQUIRED|HANDSHAKE_FAILURE|ECONNRESET|ALERT_BAD_CERTIFICATE/);
  console.log("Verified scheduler client certificate and rejected anonymous TLS",anonymous);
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
  const clusterId=statuses[leader].header.cluster_id;
  const group=gateway([leader,a,b].map(url),{...credentials,timeout:2500,clusterId});
  const routed=coordinator(group,"alpha");
  assert.equal((await routed.read(task.id)).state,"pending");
  await kill(leader);
  await eventually(async()=>assert.equal((await view[a].read(task.id)).state,"pending"));
  assert.equal((await routed.read(task.id)).state,"pending");
  await routed.backup(randomBytes(32));
  console.log("Pinned multi-endpoint read and encrypted backup after leader loss OK");
  await sleep(5500);
  const owner=await view[b].claim(task.id,[{...remote,cachedModels:["tiny"]},edge]);
  assert.equal(owner.node,"fast");
  assert.ok(BigInt(owner.fence)>BigInt(old.fence));
  await assert.rejects(view[a].finish(old,hash("stale")),/Conflict/);
  await assert.rejects(view[a].finish({...owner,node:"edge"},hash("wrong")),/Conflict/);
  await routed.finish(owner,hash("valid"));
  assert.equal((await view[b].read(task.id)).digest,hash("valid"));
  await assert.rejects(view[b].finish(owner,hash("duplicate")),/Stale/);
  console.log("Leader loss, lease expiry, migration and stale owner rejection OK");
  await kill(b);
  await assert.rejects(view[a].read(task.id));
  await assert.rejects(routed.read(task.id));
  await assert.rejects(routed.backup(randomBytes(32)));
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
  const link=await constrainedLink(19379+10*a,async port=>{
    const slow=coordinator(gateway("https://127.0.0.1:"+port,{...credentials,timeout:6000}),"alpha");
    assert.equal((await slow.read("race")).digest,hash("valid"));
    await slow.submit({...task,id:"limited-link"});
    const worker=await slow.claim("limited-link",[edge,remote],60);
    assert.equal(worker.node,"edge");
    await slow.finish(worker,hash("over slow link"));
    assert.equal((await view[b].read("limited-link")).digest,hash("over slow link"));
  });
  assert.ok(link.bytesUp>0&&link.bytesDown>0&&link.elapsedMs>=500);
  console.log("Constrained mutual TLS ledger path",JSON.stringify(link));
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
  await writeFile(path("archive.key"),key,{mode:0o600});
  const config={endpoint:[b,a,leader].map(url),clusterId,ca:path("ca.crt"),cert:path("scheduler.crt"),
    clientKey:path("scheduler.key"),archiveKey:path("archive.key")};
  for(const scope of ["alpha","fresh"]){
    await writeFile(path(scope+".json"),JSON.stringify({...config,scope}),{mode:0o600});
  }
  const cli=(...args)=>JSON.parse(execFileSync(process.execPath,["apps/cluster/ledger-cli.mjs",...args],
    {timeout:15000}));
  const saved=cli("backup",path("alpha.json"),dir);
  const args=["restore",path("fresh.json"),path(saved.name),"alpha"];
  assert.equal(cli(...args).applied,false);
  const fresh=coordinator(endpoints[a],"fresh");
  assert.equal(await fresh.read("race"),null);
  assert.equal(cli(...args,"--apply").applied,true);
  assert.equal((await fresh.read("active")).state,"paused");
  console.log("Authenticated CLI archive, dry run and explicit restore OK");
  // Dedicated scope and private checkpoint roots prevent mixing tenants.
  const source=coordinator(endpoints[a],"train"),target=coordinator(endpoints[b],"restored");
  const sourceDir=path("source-blobs"),targetDir=path("target-blobs");
  for(const [scope,checkpointDir] of [["train",sourceDir],["restored",targetDir]]){
    await mkdir(checkpointDir,{mode:0o700});
    await writeFile(path(scope+".json"),JSON.stringify({...config,scope,checkpointDir}),{mode:0o600});
  }
  await source.submit({...task,id:"restart",capability:"training"});
  const lease=await source.claim("restart",[edge],60);
  const extended=await coordinator(group,"train").renew(lease,120);
  assert.ok(BigInt(extended.fence)>BigInt(lease.fence));
  await assert.rejects(source.finish(lease,hash("stale")),/Conflict/);
  const partial=execFileSync("python3",["-IB","apps/cluster/fixture.py","pause"],{timeout:30000});
  await checkpointStore(sourceDir).saveCheckpoint(hash(partial),partial);
  await source.pause(extended,hash(partial),checkpointStore(sourceDir).loadCheckpoint);
  await assert.rejects(source.renew(extended),/Stale/);
  const pack=cli("backup",path("train.json"),dir);
  const restoreArgs=["restore",path("restored.json"),path(pack.name),"train"];
  assert.equal(cli(...restoreArgs).checkpoints,1);
  assert.deepEqual(await readdir(targetDir),[]);
  assert.equal(cli(...restoreArgs,"--apply").paused,1);
  const recovered=cli("status",path("restored.json"),"restart");
  assert.equal(recovered.state,"paused");
  await assert.rejects(target.claim("restart",[edge]),/unavailable/);
  cli("resume",path("restored.json"),"restart",recovered.revision,"--apply");
  const moved=await target.claim("restart",[{...remote,cachedModels:["tiny"]}],60);
  assert.equal(moved.node,"fast");
  const input=await checkpointStore(targetDir).loadCheckpoint(moved.checkpoint);
  const resumed=execFileSync("python3",["-IB","apps/cluster/fixture.py","resume"],{input,timeout:30000});
  assert.deepEqual(resumed,checkpoint);
  await coordinator(group,"restored").finish(moved,hash(resumed));
  assert.equal((await target.read("restart")).digest,hash(checkpoint));
  console.log("Lease rotation, fenced checkpoint, private restore and deterministic CPU migration OK");
  if(process.env.STRATO_LAB_TIMER==="1"){
    assert.equal(process.env.HOME,"/home/stratoledger");
    const units=join(process.env.HOME,".config/systemd/user");
    const service="stratotensor-ledger.service",timer="stratotensor-ledger.timer";
    const store=path("scheduled");
    await mkdir(store,{mode:0o700});
    await mkdir(units,{recursive:true});
    const template=async name=>readFile("docs/examples/"+name,"utf8");
    const unit=(await template(service)).replace("/usr/bin/node",process.execPath)
      .replace("/usr/share/stratotensor",process.cwd())
      .replace("%h/.config/stratotensor/ledger.json",path("alpha.json"))
      .replace("%h/.local/state/stratotensor/ledger",store);
    await writeFile(join(units,service),unit,{flag:"wx"});
    await writeFile(join(units,timer),(await template(timer))
      .replace("OnCalendar=daily","OnActiveSec=1s")
      .replace("RandomizedDelaySec=15min","AccuracySec=1s"),{flag:"wx"});
    const ctl=(...args)=>execFileSync("systemctl",["--user",...args],{timeout:10000});
    ctl("daemon-reload");
    ctl("start",timer);
    try{
      await eventually(async()=>{
        const files=(await readdir(store)).filter(f=>f.endsWith(".json"));
        assert.equal(files.length,1);
        assert.equal(cli("restore",path("fresh.json"),join(store,files[0]),"alpha").jobs,plan.jobs);
      });
      console.log("Scheduled encrypted archive authenticated with systemd user timer");
    }finally{
      ctl("stop",timer,service);
    }
  }
  console.log("Quorum recovery, cancellation, encrypted export and isolated restore OK",plan);
}finally{
  await Promise.all(members.map(kill));
  await rm(dir,{recursive:true,force:true});
}
