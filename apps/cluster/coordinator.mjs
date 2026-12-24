// SPDX-License-Identifier: EUPL-1.2
// Trusted scheduler only. No user payloads, commands, secrets or effectful tools.
import http from "node:http";
import https from "node:https";
import {place} from "./planner.mjs";
import {encryptSnapshot,inspectSnapshot} from "./snapshot.mjs";

const encode = value => Buffer.from(value).toString("base64");
const decode = value => Buffer.from(value,"base64").toString("utf8");
const id = value => {
  if(typeof value !== "string" || !/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}$/.test(value))
    throw Error("Invalid identifier");
  return value;
};
function ticket(input){
  if(!input || !Array.isArray(input.allowedNodes) || !input.allowedNodes.length ||
     input.allowedNodes.length>32 || !["inference","training","rag","mcp-read"].includes(input.capability))
    throw Error("Invalid task");
  const task={id:id(input.id),capability:input.capability,origin:id(input.origin),
    allowedNodes:[...new Set(input.allowedNodes.map(id))].sort(),model:id(input.model),
    memoryBytes:input.memoryBytes,inputBytes:input.inputBytes,outputBytes:input.outputBytes,
    modelBytes:input.modelBytes};
  if(Object.keys(input).some(k=>!Object.hasOwn(task,k)))throw Error("Unexpected field");
  place(task,[]);
  return task;
}
function digest(value){
  if(typeof value!=="string" || !/^[a-f0-9]{64}$/.test(value))throw Error("Invalid result digest");
  return value;
}
function record(input){
  const task=ticket(input.task);
  if(input.state==="done")return {task,state:"done",digest:digest(input.digest)};
  if(!["pending","cancelled","paused"].includes(input.state))throw Error("Invalid job state");
  return {task,state:input.state};
}
const missing = key => ({key,target:"VERSION",result:"EQUAL",version:"0"});
const unchanged = (key,mod_revision) => {
  if(typeof mod_revision!=="string" || !/^[1-9][0-9]{0,18}$/.test(mod_revision))
    throw Error("Invalid fence");
  return {key,target:"MOD",result:"EQUAL",mod_revision};
};
const put = (key,data,lease) => ({request_put:{key,value:encode(JSON.stringify(data)),lease}});
const remove = key => ({request_delete_range:{key}});

// Use a dedicated authenticated gateway. Plaintext is reserved for loopback tests.
// A transport error leaves the outcome unknown. Never replay a mutation here.
class TemporaryFailure extends Error {}
function member(endpoint,{ca,cert,key,localTest=false,timeout=5000}={}){
  const url=new URL(endpoint);
  const local=localTest && url.protocol==="http:" && url.hostname==="127.0.0.1";
  if(url.origin+"/"!==url.href || (!local && (url.protocol!=="https:" || !ca || !cert || !key)) ||
     !Number.isInteger(timeout) || timeout<100 || timeout>30000)throw Error("Invalid gateway configuration");
  const tls=local ? {} : {ca,cert,key,rejectUnauthorized:true,minVersion:"TLSv1.2"};
  return async function rpc(path,body){
    if(!["kv/range","kv/txn","lease/grant","maintenance/status"].includes(path))throw Error("Unknown RPC");
    const payload=Buffer.from(JSON.stringify(body));
    if(payload.length>1024*1024)throw Error("Request too large");
    const response=await new Promise((resolve,reject)=>{
      const req=(local?http:https).request(new URL("/v3/"+path,url),{
        ...tls,agent:false,method:"POST",signal:AbortSignal.timeout(timeout),
        headers:{"content-type":"application/json","content-length":payload.length}
      },resolve);
      req.on("error",reject);
      req.end(payload);
    });
    let size=0;
    const chunks=[];
    for await(const chunk of response){
      size+=chunk.length;
      if(size>1024*1024)throw Error("Reply too large");
      chunks.push(chunk);
    }
    if([502,503,504].includes(response.statusCode))throw new TemporaryFailure("Gateway offline");
    if(response.statusCode!==200)throw Error("Coordinator unavailable");
    const data=JSON.parse(Buffer.concat(chunks).toString("utf8"));
    if(data.error || !data.header?.revision)throw Error("Invalid gateway response");
    return data;
  };
}

// Fail over only reads. When configured as a group, verify cluster identity
// before sending any mutation, including first-use restore or submission.
export function gateway(endpoint,options={}){
  if(typeof endpoint==="string")return member(endpoint,options);
  const {clusterId}=options;
  if(!Array.isArray(endpoint)||endpoint.length<2||endpoint.length>5||
     endpoint.some(x=>typeof x!=="string")||new Set(endpoint.map(x=>new URL(x).origin)).size!==endpoint.length||
     typeof clusterId!=="string"||!(/^[1-9][0-9]{0,19}$/).test(clusterId)||BigInt(clusterId)>18446744073709551615n)
    throw Error("Invalid gateway group");
  const peers=endpoint.map(address=>member(address,options));
  let preferred=0;
  async function select(path,body){
    const start=preferred;
    for(let i=0;i<peers.length;i++){
      const index=(start+i)%peers.length;
      try{
        const data=await peers[index](path,body);
        if(data.header.cluster_id!==clusterId)throw Error("Wrong cluster");
        preferred=index;
        return {data,index};
      }catch(err){
        if(i+1===peers.length||(!(err instanceof TemporaryFailure)&&
           !["ECONNREFUSED","ECONNRESET","ETIMEDOUT","EHOSTUNREACH","ENETUNREACH","EAI_AGAIN","ABORT_ERR"].includes(err.code)))
          throw err;
      }
    }
  }
  return async (path,body)=>{
    if(path==="maintenance/status"||path==="kv/range"&&[undefined,false].includes(body.serializable))
      return (await select(path,body)).data;
    if(path!=="kv/txn"&&path!=="lease/grant")throw Error("Unsupported group RPC");
    const {index}=await select("maintenance/status",{});
    const reply=await peers[index](path,body);
    if(reply.header.cluster_id!==clusterId)throw Error("Uncertain write, cluster changed");
    return reply;
  };
}

export function coordinator(rpc,scope){
  const root="/stratotensor/v1/"+id(scope)+"/";
  const jobs=root+"jobs/";
  const jobKey=name=>encode(jobs+id(name));
  const lockKey=name=>encode(root+"locks/"+id(name));
  async function commit(compare,success){
    const reply=await rpc("kv/txn",{compare,success});
    if(reply.succeeded!==true)throw Error("Conflict or expired fence");
    return reply.header.revision;
  }
  function parse(row){
    const job=record(JSON.parse(decode(row.value)));
    if(row.key!==jobKey(job.task.id))throw Error("Job identity mismatch");
    return {...job,revision:row.mod_revision};
  }
  async function read(name){
    const data=await rpc("kv/range",{key:jobKey(name)});
    return data.kvs?.length ? parse(data.kvs[0]) : null;
  }
  async function submit(input){
    const task=ticket(input),key=jobKey(task.id);
    const reply=await rpc("kv/txn",{compare:[missing(key)],success:[put(key,{task,state:"pending"})],
      failure:[{request_range:{key}}]});
    if(reply.succeeded===true)return reply.header.revision;
    const prior=parse(reply.responses[0].response_range.kvs[0]);
    if(JSON.stringify(prior.task)!==JSON.stringify(task))throw Error("Job ID reused");
    return prior.revision;
  }
  async function claim(name,nodes,ttl=60){
    if(!Number.isInteger(ttl)||ttl<3||ttl>3600)throw Error("Invalid lease duration");
    const job=await read(name);
    if(job?.state!=="pending")throw Error("Job unavailable");
    const choice=place(job.task,nodes);
    if(!choice)throw Error("No eligible node");
    const lease=await rpc("lease/grant",{TTL:String(ttl)});
    if(typeof lease.ID!=="string" || !/^-?[1-9][0-9]{0,18}$/.test(lease.ID) ||
       Number(lease.TTL)!==ttl)throw Error("Invalid lease");
    const lock=lockKey(name);
    const fence=await commit([unchanged(jobKey(name),job.revision),missing(lock)],
      [put(lock,{node:choice.node},lease.ID)]);
    return {scope,name,node:choice.node,fence,jobRevision:job.revision};
  }
  async function finish(receipt,hash){
    const {name,fence,jobRevision,node}=receipt;
    if(receipt.scope!==scope)throw Error("Wrong scope");
    const job=await read(name),lock=lockKey(name);
    if(job?.state!=="pending" || job.revision!==jobRevision)throw Error("Stale job");
    return commit([unchanged(jobKey(name),jobRevision),unchanged(lock,fence),
      {key:lock,target:"VALUE",result:"EQUAL",value:encode(JSON.stringify({node:id(node)}))}],
      [put(jobKey(name),{task:job.task,state:"done",digest:digest(hash)}),remove(lock)]);
  }
  async function cancel(name){
    const job=await read(name);
    if(job?.state!=="pending")throw Error("Job unavailable");
    return commit([unchanged(jobKey(name),job.revision)],
      [put(jobKey(name),{task:job.task,state:"cancelled"}),remove(lockKey(name))]);
  }
  async function backup(key){
    // One linearizable read. '/' increments to '0' for the exclusive prefix end.
    const data=await rpc("kv/range",{key:encode(jobs),range_end:encode(root+"jobs0"),limit:"49"});
    if(data.more || !data.kvs?.length || data.kvs.length>48)throw Error("Expected 1..48 jobs");
    return encryptSnapshot({scopeId:scope,mode:"cluster",revision:Number(data.header.revision),
      configuration:{format:"strato-job-ledger-v1"},jobs:data.kvs.map(row=>record(parse(row)))},key);
  }
  async function restore(envelope,key,expectedScope,{apply=false}={}){
    const state=inspectSnapshot(envelope,key),items=state.metadata?.jobs;
    if(state.scopeId!==id(expectedScope)||state.scopeId===scope||state.mode!=="cluster"||
       state.metadata?.configuration?.format!=="strato-job-ledger-v1"||
       !Array.isArray(items)||!items.length||items.length>48)throw Error("Invalid recovery source");
    const rows=items.map(record);
    if(new Set(rows.map(r=>r.task.id)).size!==rows.length)throw Error("Duplicate job");
    for(const row of rows)if(row.state==="pending")row.state="paused";
    const summary={jobs:rows.length,paused:rows.filter(r=>r.state==="paused").length,
      sourceRevision:state.revision,applied:false};
    if(apply!==true)return summary;
    const empty={...missing(encode(root)),range_end:encode(root.slice(0,-1)+"0")};
    const revision=await commit([empty],rows.map(r=>put(jobKey(r.task.id),r)));
    return {...summary,applied:true,revision};
  }
  return {submit,read,claim,finish,cancel,backup,restore};
}
