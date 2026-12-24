// SPDX-License-Identifier: EUPL-1.2
import {existsSync} from "node:fs";
import {spawnSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {managedRoutes,knowledgeRoutes} from "./knowledge-proxy.mjs";
import {readFile,mkdir,writeFile,rename,unlink,stat} from "node:fs/promises";
import {resolve,join} from "node:path";
import {randomUUID} from "node:crypto";
import {inferenceDeadline,readInferenceStream,validRequestId} from "../shared/inference-stream.mjs";
import {verifyManifest,verifyBundle,fetchBundle,invokePlugin,channels} from "./plugins.mjs";
const args=process.argv.slice(2);
let [cmd,sub,id,channel,source,keyfile]=args;
let preset=null;
if(cmd==="plugin"&&(sub==="list"||args.length===3&&["enable","disable"].includes(sub))){
 if(sub==="list"?args.length!==2:args.length!==3||!["rag","mcp","documents","training"].includes(id))throw Error("Expected plugin list or enable|disable rag|mcp|documents|training");
 preset=sub==="list"?{}:{name:id,enabled:sub==="enable"};
 cmd="sandbox";sub=sub==="list"?"plugins":"plugin-set";
}
const root=resolve(process.env.STRATO_STATE_DIR||".stratotensor-state");
async function bounded(path,max){const s=await stat(path);if(!s.isFile()||s.size>max)throw Error("Invalid or oversized file");return readFile(path,"utf8");}
async function load(path){return JSON.parse(await bounded(path,3*1024*1024));}
async function atomic(path,value){const tmp=path+"."+randomUUID()+".tmp";try{await writeFile(tmp,JSON.stringify(value),{flag:"wx",mode:0o600});await rename(tmp,path);}finally{await unlink(tmp).catch(()=>{});}}
async function main(){
  if(cmd==="searxng"){
    if(!["status","google","bing","google-bing","bing-google","off"].includes(sub)||args.length!==2)
      throw Error("Expected searxng status|google|bing|google-bing|bing-google|off");
    const port=Number(process.env.STRATO_PORT||8765),token=process.env.STRATO_SESSION;
    if(!Number.isInteger(port)||port<1024||port>65535||!/^[a-f0-9]{64}$/.test(token))
      throw Error("Set STRATO_SESSION and a valid control port");
    async function admin(action,config){
      const response=await fetch("http://127.0.0.1:"+port+"/api/v1/server/models",{
        method:"POST",redirect:"error",signal:AbortSignal.timeout(16000),
        headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
        body:JSON.stringify({action,config})});
      if(!response.ok)throw Error("SearXNG admin request failed, HTTP "+response.status);
      return response.json();
    }
    const current=await admin("web-settings");
    const search=current.search;
    if(sub==="status"){
      console.log(JSON.stringify({...await admin("web-internal-status"),selected:search.internal,
        active:current.enabled&&search.internal?[search.engine,...search.fallbacks].filter(k=>["google","bing"].includes(k)):[]}));
      return;
    }
    const engines=sub==="off"?[]:sub.split("-");
    if(!engines.length&&!search.internal)throw Error("Internal search already off");
    current.enabled=engines.length>0;
    Object.assign(search,{internal:current.enabled,endpoint:"",engine:engines[0]||"off",
      fallbacks:engines.slice(1),order:[...engines,...search.order.filter(k=>!engines.includes(k))],weather:false});
    await admin("web-save",current);
    console.log(JSON.stringify({enabled:current.enabled,engines}));
    return;
  }
  if(cmd==="mcp"){
    if(!existsSync(fileURLToPath(new URL("../mcp/client.mjs",import.meta.url))))
      throw Error("Install stratotensor-mcp first");
    const {clientCommand}=await import("../mcp/client.mjs");
    await clientCommand(args.slice(1));
    return;
  }
  if(cmd==="rag"&&(sub==="fit"||sub==="check")){
    if(args.length!==(sub==="fit"?4:3))throw Error("Expected rag fit CORPUS NEW_MODEL or rag check MODEL");
    const tool=fileURLToPath(new URL("../../tools/rag_vectors.py",import.meta.url));
    if(!existsSync(tool))throw Error("Install stratotensor-rag first");
    const run=spawnSync(process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",["-B",tool,sub,...args.slice(2).map(p=>resolve(p))],
      {stdio:"inherit",env:{PATH:"/usr/bin:/bin",PYTHONUTF8:"1"}});
    process.exitCode=run.status??1;return;
  }
  if(cmd==="recovery"){
    const {recovery}=await import("./recovery.mjs");
    console.log(JSON.stringify(await recovery(args.slice(1))));
    return;
  }
  if(cmd==="account"&&["bootstrap","migrate"].includes(sub)){
    const store=process.env.STRATO_KNOWLEDGE_STORE;
    const migrate=sub==="migrate";
    if(!store?.startsWith("/")||(migrate?(!id||args.length>4):(args.length>3||id&&id!=="admin")))
      throw Error("Set absolute STRATO_KNOWLEDGE_STORE and use strato account bootstrap or strato account migrate LOCAL_ADMIN [DISPLACED_LOGIN]");
    const options=migrate?["--migrate",id,...(channel?["--displace",channel]:[])]:[];
    const tool=fileURLToPath(new URL("../../tools/accounts.py",import.meta.url));
    const run=spawnSync(process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",["-B",tool,"--store",store,...options],
      {stdio:"inherit",env:{PATH:"/usr/bin:/bin",PYTHONUTF8:"1"}});
    process.exitCode=run.status??1;return;
  }
  if((cmd==="library"&&sub==="upload"&&args.length===3)||
    (["library","sandbox"].includes(cmd)&&sub==="download"&&args.length===4)||
    (cmd==="knowledge"&&sub==="original"&&args.length===4)){
    const {transfer}=await import("./transfer.mjs");
    console.log(JSON.stringify(await transfer(cmd,sub,id,channel)));return;
  }
  if(cmd==="account"||cmd==="knowledge"||cmd==="sandbox"||cmd==="library"||cmd==="memory"||cmd==="training"){
    const path="/api/v1/"+cmd+"/"+sub;
    if((!preset&&args.length!==2)||!managedRoutes.has(path)&&!knowledgeRoutes.has(path)){
      const ops=[...managedRoutes.keys(),...knowledgeRoutes.keys()].filter(x=>x.startsWith("/api/v1/"+cmd+"/")).map(x=>x.split("/").pop());
      throw Error("Usage: strato "+cmd+" "+ops.join("|")+" < request.json"+(cmd==="account"?" or strato account bootstrap | migrate LOCAL_ADMIN [DISPLACED_LOGIN]":""));
    }
    const port=Number(process.env.STRATO_PORT||8765),headers={"Content-Type":"application/json"};
    if(!Number.isInteger(port)||port<1024||port>65535)throw Error("Invalid STRATO_PORT");
    if(!["login","sso-redeem"].includes(sub)&&!(cmd==="sandbox"&&sub==="redeem"&&!process.env.STRATO_SESSION)){
      const token=process.env.STRATO_SESSION;
      if(!/^[0-9a-f]{64}$/.test(token))throw Error("Set STRATO_SESSION");
      headers.Authorization="Bearer "+token;
    }
    let size=0;const chunks=[];
    if(!preset&&!process.stdin.isTTY)for await(const chunk of process.stdin){
      size+=chunk.length;if(size>2097152)throw Error("Request too large");chunks.push(chunk);
    }
    const response=await fetch("http://127.0.0.1:"+port+path,{method:"POST",headers,body:preset?JSON.stringify(preset):size?Buffer.concat(chunks):"{}",
      redirect:"error",signal:AbortSignal.timeout(sub==="finish"?310000:25000)});
    const data=await response.json();
    if(!response.ok)throw Error("HTTP "+response.status+" "+data.error);
    console.log(JSON.stringify(data));return;
  }
  if(cmd==="server"&&sub==="status"){
    const port=Number(process.env.STRATO_PORT||8765);
    if(!Number.isInteger(port)||port<1024||port>65535)throw Error("Invalid STRATO_PORT");
    const response=await fetch("http://127.0.0.1:"+port+"/api/v1/status",{redirect:"error",signal:AbortSignal.timeout(3000)});
    if(!response.ok)throw Error("Control service unavailable");
    console.log(JSON.stringify(await response.json()));return;
  }
  if(cmd==="server"&&["health","generate","stream","cancel"].includes(sub)){
    if(args.length!==2)throw Error("Usage: strato server health | strato server generate|stream|cancel < request.json");
    const port=Number(process.env.STRATO_PORT||8765),token=process.env.STRATO_SESSION||process.env.STRATO_STUDIO_TOKEN||"";
    delete process.env.STRATO_STUDIO_TOKEN;
    if(!Number.isInteger(port)||port<1024||port>65535||!/^[0-9a-f]{64}$/.test(token))throw Error("Invalid control port or missing Studio credential");
    const headers={Authorization:"Bearer "+token};
    let body;
    if(sub!=="health"){
      const chunks=[];let size=0;
      for await(const chunk of process.stdin){size+=chunk.length;if(size>131072)throw Error("Request too large");chunks.push(chunk);}
      if(!size)throw Error("Missing JSON request on stdin");
      body=Buffer.concat(chunks);headers["Content-Type"]="application/json";
    }
    let streamOptions;
    if(sub==="stream"){
      const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));
      if(!data||typeof data!=="object"||Array.isArray(data))throw Error("Invalid stream input");
      data.request_id??=randomUUID().replaceAll("-","");
      if(!validRequestId(data.request_id)||!Number.isInteger(data.max_new_tokens)||data.max_new_tokens<1||data.max_new_tokens>256)throw Error("Invalid stream ID or budget");
      streamOptions={requestId:data.request_id,maxTokens:data.max_new_tokens};
      body=Buffer.from(JSON.stringify(data));
    }
    if(process.env.STRATO_MEMORY&&["generate","stream"].includes(sub)){
      const mode=process.env.STRATO_MEMORY;
      if(!["off","manual","adaptive"].includes(mode))throw Error("Invalid STRATO_MEMORY");
      if(mode!=="off"){
        if(!process.env.STRATO_SESSION)throw Error("Personal memory requires STRATO_SESSION");
        headers["X-Strato-Memory"]=mode;
      }
    }
    if(process.env.STRATO_CHAT&&["generate","stream"].includes(sub)){
      if(!/^[a-f0-9]{32}$/.test(process.env.STRATO_CHAT))throw Error("Invalid STRATO_CHAT");
      headers["X-Strato-Chat"]=process.env.STRATO_CHAT;
    }
    const response=await fetch("http://127.0.0.1:"+port+"/api/v1/inference/"+sub,{headers,method:body?"POST":"GET",body,redirect:"error",signal:AbortSignal.timeout(inferenceDeadline(body&&JSON.parse(body)?.profile)+15000)});
    if(!response.ok)throw Error("Inference request failed: HTTP "+response.status);
    if(sub==="stream"){
      if(!/^application\/x-ndjson(?:;|$)/i.test(response.headers.get("content-type")||""))throw Error("Invalid stream content type");
      const write=event=>new Promise((resolve,reject)=>process.stdout.write(JSON.stringify(event)+"\n",err=>err?reject(err):resolve()));
      const terminal=await readInferenceStream(response.body,{...streamOptions,onEvent:write});
      await write(terminal);
      if(terminal.type==="error")process.exitCode=1;
      return;
    }
    const chunks=[];let size=0;
    for await(const chunk of response.body){size+=chunk.length;if(size>262144)throw Error("Response too large");chunks.push(chunk);}
    console.log(JSON.stringify(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks)))));return;
  }
  if(cmd==="info"){console.log(JSON.stringify({version:"0.1.0",mode:"headless-preview",channels,guiRequired:false,modelExecution:false}));return;}
  const local=["status","enable","disable","remove","rollback"].includes(sub);
  if(cmd!=="plugin"||(!local&&!["check","install","update","run"].includes(sub))||
      !id||!/^[a-z][a-z0-9-]{0,62}$/.test(id)||!channels.includes(channel)||!source||
      (local ? args.length!==5 : !keyfile||args.length!==6&&(sub!=="run"||args.length!==7)))
    throw Error("Usage: strato plugin status|enable|disable|remove|rollback ID CHANNEL PUBLIC_KEY | plugin check|install|update ID CHANNEL BUNDLE_OR_GITHUB_URL PUBLIC_KEY | plugin run ID CHANNEL CAPABILITY PUBLIC_KEY [JSON_INPUT]");
  const pem=await bounded(local?source:keyfile,16384);
  // One private record and lock per channel. Previous CLIs fail closed on the new format.
  await mkdir(root,{recursive:true,mode:0o700});
  const path=join(root,id+"."+channel+".json"),lock=path+".lock";
  let locked=false;
  try{
    await mkdir(lock,{mode:0o700});locked=true;
    let stored;
    try{stored=await load(path);}catch(e){if(e.code!=="ENOENT")throw e;}
    const policy={id,channel};
    const state=readInstall(stored,pem,policy);
    const {current,previous,highest,enabled}=state;
    const report=(status,manifest,installed=!!current,active=enabled)=>
      console.log(JSON.stringify({action:sub,status,manifest,installed,enabled:active}));
    if(local){
      if(sub==="status"){
        const manifest=current?JSON.parse(current.manifest):null;
        const status=!current?"absent":!enabled?"disabled":manifest.expires<=Date.now()?"expired":"enabled";
        return report(status,manifest);
      }
      if(!current)throw Error("Plugin not installed");
      if(sub==="remove"){
        await atomic(path,installRecord(null,null,highest,false));
        return report("removed",JSON.parse(highest.manifest),false,false);
      }
      if(sub==="rollback"){
        if(!previous)throw Error("No retained version");
        const {manifest}=verifyBundle(previous,pem,policy);
        await atomic(path,installRecord(previous,null,highest,enabled));
        return report("rolled-back",manifest);
      }
      const active=sub==="enable";
      if(active)verifyBundle(current,pem,policy);
      await atomic(path,installRecord(current,previous,highest,active));
      return report(active?"enabled":"disabled",JSON.parse(current.manifest),true,active);
    }
    if(sub==="run"){
      if(!current||!enabled)throw Error("Plugin absent or disabled");
      console.log(JSON.stringify(invokePlugin(current,pem,policy,source,JSON.parse(args[6]||"null"))));return;
    }
    // A scheduled update cannot reverse a removal or an operator rollback.
    if(highest&&sub==="update"&&(!current||current.manifest!==highest.manifest))
      return report(current?"held":"removed",JSON.parse(highest.manifest));
    const input=source.startsWith("https://")?await fetchBundle(source):await load(source);
    const {manifest}=verifyBundle(input,pem,policy);
    const bundle={manifest:input.manifest,signature:input.signature,payload:input.payload};
    if(current&&sameRelease(bundle,current))return report("up-to-date",manifest);
    if(highest&&manifest.sequence<=JSON.parse(highest.manifest).sequence&&!sameRelease(bundle,highest))
      throw Error("Rollback or conflicting release rejected");
    if(sub==="check")return report("available",manifest);
    const active=current?enabled:true;
    await atomic(path,installRecord(bundle,current,bundle,active));
    return report("installed",manifest,true,active);
  }finally{if(locked)await import("node:fs/promises").then(fs=>fs.rmdir(lock));}
}

function sameRelease(a,b){
  return a.manifest===b.manifest && a.signature===b.signature;
}
function installRecord(current,previous,latest,enabled){
  const highest={manifest:latest.manifest,signature:latest.signature};
  return {format:"strato-installed-1",current,previous,highest,enabled};
}
function readInstall(stored,pem,policy){
  if(stored===undefined)return {current:null,previous:null,highest:null,enabled:false};
  const state=stored?.format==="strato-installed-1"?stored:installRecord(stored,null,stored,true);
  const {current,previous,highest,enabled}=state;
  if(typeof enabled!=="boolean"||(!current&&(current!==null||enabled||previous!==null)))
    throw Error("Invalid installed state");
  // An expired release must still be removable and count towards replay protection.
  const historical=b=>({...policy,now:Math.min(Date.now(),JSON.parse(b.manifest).expires-1)});
  const limit=verifyManifest(highest,pem,historical(highest)).sequence;
  if(current){
    const sequence=verifyBundle(current,pem,historical(current)).manifest.sequence;
    if(sequence>limit||(sequence===limit&&!sameRelease(current,highest))||
       (previous!==null&&(sequence!==limit||verifyBundle(previous,pem,historical(previous)).manifest.sequence>=sequence)))
      throw Error("Inconsistent installed sequence");
  }
  return state;
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
