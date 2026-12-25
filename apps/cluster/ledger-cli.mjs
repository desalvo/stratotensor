// SPDX-License-Identifier: EUPL-1.2
// POSIX administrative utility. All paths and parent directories must be operator-owned.
import {constants} from "node:fs";
import {open,link,unlink,lstat} from "node:fs/promises";
import {join,isAbsolute} from "node:path";
import {createHash,randomUUID} from "node:crypto";
import {pathToFileURL} from "node:url";
import {gateway,coordinator} from "./coordinator.mjs";
import {inspectSnapshot} from "./snapshot.mjs";

function privateMode(info){
  if(typeof process.getuid!=="function" || info.uid!==process.getuid() || (info.mode & 0o077))
    throw Error("Private path required");
}
async function read(path,max,secret=true){
  if(!isAbsolute(path)||!constants.O_NOFOLLOW)throw Error("Expected absolute POSIX path");
  const file=await open(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  try{
    const stat=await file.stat();
    if(secret)privateMode(stat);
    if(!stat.isFile()||stat.size<1||stat.size>max)throw Error("Invalid input");
    const result=await file.readFile();
    if(result.length!==stat.size)throw Error("Input changed");
    return result;
  }finally{await file.close();}
}

const archiveLimit=24*1024*1024;
const checkpointLimit=8*1024*1024;
const sha256=bytes=>createHash("sha256").update(bytes).digest("hex");

// Dedicated operator-owned directory per scope. The ledger contains no paths.
export function checkpointStore(folder){
  async function location(sha){
    if(typeof sha!=="string"||!/^[a-f0-9]{64}$/.test(sha)||!isAbsolute(folder))
      throw Error("Invalid checkpoint path");
    const stat=await lstat(folder);
    privateMode(stat);
    if(!stat.isDirectory())throw Error("Invalid checkpoint directory");
    return join(folder,sha);
  }
  async function loadCheckpoint(sha){
    const bytes=await read(await location(sha),checkpointLimit);
    if(sha256(bytes)!==sha)throw Error("Checkpoint digest mismatch");
    return bytes;
  }
  async function saveCheckpoint(sha,bytes){
    const path=await location(sha);
    if(!Buffer.isBuffer(bytes)||!bytes.length||bytes.length>checkpointLimit||sha256(bytes)!==sha)
      throw Error("Invalid checkpoint");
    const tmp=join(folder,"."+randomUUID()+".tmp");
    const file=await open(tmp,"wx",0o600);
    try{
      try{await file.writeFile(bytes);await file.sync();}finally{await file.close();}
      try{await link(tmp,path);}catch(err){if(err.code!=="EEXIST")throw err;}
      await loadCheckpoint(sha);
      const dir=await open(folder,"r");
      try{await dir.sync();}finally{await dir.close();}
    }finally{await unlink(tmp);}
  }
  return {loadCheckpoint,saveCheckpoint};
}

export async function publish(folder,envelope,key,scope){
  if(!isAbsolute(folder))throw Error("Absolute directory required");
  const stat=await lstat(folder);
  privateMode(stat);
  if(!stat.isDirectory())throw Error("Invalid archive directory");
  const snapshot=inspectSnapshot(envelope,key);
  if(snapshot.scopeId!==scope||!["strato-job-ledger-v1","strato-job-ledger-v2"].includes(snapshot.metadata.configuration?.format))
    throw Error("Unexpected source");
  const name="jobs-"+scope+"-"+snapshot.revision+"-"+randomUUID()+".json";
  const temp=join(folder,"."+name+".tmp");
  const file=await open(temp,"wx",0o600);
  try{
    try{
      await file.writeFile(JSON.stringify(envelope)+"\n");
      await file.sync();
    }finally{await file.close();}
    const saved=inspectSnapshot(JSON.parse(await read(temp,archiveLimit)),key);
    if(saved.revision!==snapshot.revision||saved.scopeId!==scope)throw Error("Archive mismatch");
    await link(temp,join(folder,name));
    const directory=await open(folder,"r");
    try{await directory.sync();}finally{await directory.close();}
    return {name,revision:snapshot.revision,jobs:snapshot.metadata.jobs.length};
  }finally{await unlink(temp);}
}

export async function main([action,configPath,path,source,confirm,...extra]){
  if(extra.length||!path||!["backup","restore","status","resume"].includes(action)||
      (["backup","status"].includes(action)&&(source!==undefined||confirm!==undefined))||
      (action==="resume"&&(!/^[1-9][0-9]{0,18}$/.test(source)||confirm!=="--apply"))||
      (action==="restore"&&(!source||![undefined,"--apply"].includes(confirm))))
    throw Error("Invalid arguments");
  const config=JSON.parse(await read(configPath,16384));
  const store=config.checkpointDir?checkpointStore(config.checkpointDir):{};
  const rpc=gateway(config.endpoint,{
    clusterId:config.clusterId,
    ca:await read(config.ca,65536,false),cert:await read(config.cert,65536,false),
    key:await read(config.clientKey,65536)});
  const ledger=coordinator(rpc,config.scope);
  if(action==="status")return ledger.read(path);
  if(action==="resume")return {revision:await ledger.resume(path,source,store.loadCheckpoint)};
  const key=await read(config.archiveKey,32);
  if(key.length!==32)throw Error("Invalid key size");
  if(action==="backup")return publish(path,await ledger.backup(key,store),key,config.scope);
  const archive=JSON.parse(await read(path,archiveLimit));
  return ledger.restore(archive,key,source,{...store,apply:confirm==="--apply"});
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  main(process.argv.slice(2)).then(r=>console.log(JSON.stringify(r))).catch(()=>{
    console.error("Ledger operation failed. Check private paths, certificates, source and quorum. Reconcile any uncertain restore before retrying.");
    process.exitCode=1;
  });
}
