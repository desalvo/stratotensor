// SPDX-License-Identifier: EUPL-1.2
import {createServer as createTLS} from "node:https";
import {networkPolicy} from "./network.mjs";
import {createInterface} from "node:readline";
import {createServer} from "node:http";
import {randomBytes} from "node:crypto";
import {loadProviders} from "./identity-providers.mjs";
import {createKnowledgeProxy,knowledgeRoutes,managedRoutes} from "./knowledge-proxy.mjs";
import {routes as ollamaRoutes} from "./ollama.mjs";
import {createInferenceProxy} from "./inference-proxy.mjs";
import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {readFile,stat} from "node:fs/promises";
import {resolve,dirname} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
const run=promisify(execFile);
const apps=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const staticFiles=new Map([
 ["/web/assets/cover-lab.jpg","../docs/manuals/assets/cover-lab.jpg"],["/web/","web/index.html"],["/web/index.html","web/index.html"],
 ...["style.css","server-models.mjs","xdna-report.mjs","training.mjs","audio-clip.mjs","workspace.mjs","app.mjs","accounts.mjs","login.mjs","login.css","policies.html","catalog.mjs","workflows.mjs","artifact-export.mjs","inference-session.mjs","knowledge-session.mjs","assets/mark.svg","assets/topology.svg","assets/hero.svg"].map(x=>["/web/"+x,"web/"+x]),
 ...["workflows.mjs","artifact-export.mjs","inference-stream.mjs","citations.mjs"].map(x=>["/shared/"+x,"shared/"+x])
]);
const mime={jpg:"image/jpeg",html:"text/html; charset=utf-8",css:"text/css; charset=utf-8",mjs:"text/javascript; charset=utf-8",svg:"image/svg+xml"};
export function createControlServer({port=8765,network=null,activity=null,studio=false,devicePath="/usr/bin/strato-devices",inference=null,knowledge=null,operator="",contact="",httpAudit=false}={}){
 const managed=knowledge?.accounts===true;
 if(network&&(!managed||!studio))throw Error("Network access requires authenticated Studio");
 network??=networkPolicy(port,null);
 if(managed&&inference?.clientToken!==undefined)throw Error("Unset shared Studio token in accounts mode");
 const proxy=inference?createInferenceProxy(managed?{...inference,clientToken:randomBytes(32).toString("hex")}:inference):null;
 if(!managed&&knowledge&&(knowledge.token===inference?.token||knowledge.token===inference?.clientToken))throw Error("Knowledge credential must be separate");
 const knowledgeProxy=knowledge?createKnowledgeProxy({...knowledge,network,models:proxy?.models}):null;
 if(inference?.port===port)throw Error("Inference upstream port must differ from control port");
 let inventory=null,pending=null;
 async function devices(){
  if(inventory&&Date.now()-inventory.time<5000)return inventory.value;
  if(!pending)pending=(async()=>{
   try{
    const {stdout}=await run(devicePath,[],{timeout:3000,maxBuffer:65536,env:{PATH:"/usr/bin:/bin",LC_ALL:"C"}});
    const rows=stdout.trim().split("\n").filter(Boolean).map(line=>{
     const [id,name,state,...extra]=line.split("\t");
     if(!id||!name||extra.length||!["ready","detected-only"].includes(state))throw Error("Invalid inventory");
     return {id,name,state};
    });
    if(!rows.length||rows.length>256)throw Error("Invalid inventory count");
    return {available:true,devices:rows};
   }catch{return {available:false,devices:[]};}
  })();
  try{const value=await pending;inventory={time:Date.now(),value};return value;}finally{pending=null;}
 }
 const server=(network.tls?createTLS:createServer)({...network.tls,requestTimeout:10000,headersTimeout:5000,maxHeaderSize:8192},async(req,res)=>{
  res.setHeader("Cache-Control","no-store");res.setHeader("X-Content-Type-Options","nosniff");
  res.setHeader("X-Frame-Options","DENY");res.setHeader("Referrer-Policy","no-referrer");
  const reply=(status,data)=>{if(res.destroyed||res.writableEnded)return;res.statusCode=status;res.setHeader("Content-Type","application/json");res.end(JSON.stringify(data));};
  if(httpAudit){
   const started=Date.now(),route=knowledgeRoutes.get(req.url)||managedRoutes.get(req.url)||
    (/^\/api\/v1\/inference\/(health|generate|stream|cancel)$/.test(req.url)?"inference-"+req.url.split("/").pop():
    req.url.startsWith("/api/v1/account/")?"identity":req.url.startsWith("/api/")?"api":"web");
   res.once("close",()=>console.error(JSON.stringify({at:new Date().toISOString(),route,status:res.writableFinished?res.statusCode:499,elapsed_ms:Date.now()-started})));
  }
  const origins=req.headersDistinct.origin||[],origin=network.accept(req);
  if(!origin)return reply(403,{error:"Untrusted host or peer"});
  req.studioOrigin=origin;
  const knowledgeRoute=knowledgeRoutes.has(req.url)||(managed&&managedRoutes.has(req.url));
  const ssoRoute=managed&&/^\/api\/v1\/account\/(start|callback)\//.test(req.url);
  const inferenceRoute=ollamaRoutes.has(req.url)||["/api/v1/inference/health","/api/v1/inference/generate","/api/v1/inference/stream","/api/v1/inference/cancel"].includes(req.url);
  // Module-script fetches use CORS mode and may include the exact same
  // Origin even on loopback. Permit that for explicitly allowlisted assets,
  // never for foreign origins or arbitrary file paths.
  const pathOnly=req.url.split("?",1)[0];
  const landing=studio&&(req.method==="GET"||req.method==="HEAD")&&
   (pathOnly==="/"||pathOnly==="/web"||pathOnly==="/web/");
  const staticRoute=landing||(studio&&req.method==="GET"&&staticFiles.has(req.url));
  if(origins.length&&(origins.length!==1||!(inferenceRoute||knowledgeRoute||ssoRoute||staticRoute)||origins[0]!==origin))return reply(403,{error:"Origin rejected"});
  if(landing){
   // A relative redirect preserves the public scheme and authority behind TLS offload.
   if(pathOnly!=="/web/"){
    res.writeHead(307,{Location:"/web/"+req.url.slice(pathOnly.length)});
    return res.end();
   }
   req.url=pathOnly;
  }
  if(req.url==="/mcp"&&managed){
   try{return await knowledgeProxy.mcp(req,res,reply,port);}catch{return reply(503,{error:"MCP unavailable"});}
  }
  if(ssoRoute)return knowledgeProxy.sso.handle(req,res,reply);
  if(knowledgeRoute){
   if(!knowledgeProxy)return reply(404,{error:"Knowledge bridge disabled"});
   return await knowledgeProxy.handle(req,res,reply);
  }
  if(inferenceRoute){
   if(!proxy)return reply(404,{error:"Inference bridge disabled"});
   const session=managed?await knowledgeProxy.authenticate(req):"";
   if(session===null)return reply(429,{error:"Account store busy"});
   if(managed&&!session)return reply(401,{error:"Unauthorized"});
   const chat=req.headers["x-strato-chat"];
   if(chat!==undefined&&(!managed||!(/^[a-f0-9]{32}$/).test(chat)))return reply(400,{error:"Invalid chat"});
   const mode=req.headers["x-strato-memory"];
   if(mode!==undefined&&(!managed||!["manual","adaptive"].includes(mode)))return reply(400,{error:"Invalid memory mode"});
   const recall=mode?query=>knowledgeProxy.recall(session,mode,query):null;
   const save=managed?async (text,question,excerpts,learn)=>knowledgeProxy.record(session,chat,"reply-"+Date.now()+".txt",text,question,excerpts,learn):null;
   return await proxy.handle(req,res,reply,session,save,recall);
  }
  if(req.method!=="GET"&&!landing)return reply(405,{error:"read-only"});
  if(req.url==="/api/v1/status"){
   const runtime=knowledgeProxy?await knowledgeProxy.runtime():{};
   return reply(200,{schema:1,version:"0.1.0",mode:"standalone-preview",modelExecution:false,inferenceConfigured:Boolean(proxy),knowledgeConfigured:!!runtime.knowledge,ragConfigured:!!runtime.rag,mcpConfigured:!!runtime.mcp,documentsConfigured:!!runtime.documents,trainingConfigured:!!runtime.training,accountsConfigured:managed,avatarsConfigured:managed&&knowledge.avatars!==false,providers:managed?knowledgeProxy.publicProviders:[],knowledgeWebConfigured:!!runtime.knowledge&&knowledgeProxy?.webEnabled===true,knowledgeSheetsConfigured:!!runtime.knowledge&&knowledgeProxy?.sheetsEnabled===true,clusterConnected:false,studioEnabled:studio,readOnly:!proxy&&!knowledgeProxy});
  }
  if(req.url==="/api/v1/devices"){
   if(managed&&!await knowledgeProxy.authenticate(req))return reply(401,{error:"Unauthorized"});
   const result=await devices();
   if(managed&&activity)return reply(200,{...result,activity:activity()});
   return reply(200,result);
  }
  if(!studio||!staticFiles.has(req.url))return reply(404,{error:"not found"});
  try{
   const path=resolve(apps,staticFiles.get(req.url)),s=await stat(path);
   if(!s.isFile()||s.size>2*1024*1024)return reply(404,{error:"asset unavailable"});
   const type=mime[path.split(".").pop()];
   res.setHeader("Content-Type",type);
   res.setHeader("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; media-src blob:; connect-src 'self' https://huggingface.co; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
   if(managed&&path.endsWith("/web/index.html")){
    return res.end((await readFile(path,"utf8")).replace("<html lang=", "<html data-login lang="));
   }
   if(path.endsWith("/web/policies.html")){
    const escape=value=>String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
    const meta={operator:escape(operator),contact:escape(contact),days:knowledge?.auditDays??365};
    return res.end((await readFile(path,"utf8")).replace(/\{\{(operator|contact|days)\}\}/g,(_,k)=>meta[k]));
   }
   res.end(await readFile(path));
  }catch{return reply(404,{error:"asset unavailable"});}
 });
 // No automatic 100 Continue for an unauthenticated or unsupported body.
 server.on("checkContinue",(_req,res)=>{res.writeHead(417,{"Connection":"close","Cache-Control":"no-store"});res.end();});
 if(managed){
  const clean=()=>knowledgeProxy.sweep().catch(()=>console.error("Sandbox cleanup unavailable"));
  const timer=setInterval(clean,15*60*1000);
  timer.unref();
  server.once("listening",clean);
  server.once("listening",knowledgeProxy.wake);
  server.once("close",knowledgeProxy.stop);
  server.once("close",()=>clearInterval(timer));
 }
 server.maxConnections=32;
 return server;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const port=Number(process.env.STRATO_PORT||8765);
 if(!Number.isInteger(port)||port<1024||port>65535)throw Error("Invalid STRATO_PORT");
 const studio=process.env.STRATO_STUDIO==="1";
 const enabled=process.env.STRATO_INFERENCE==="1";
 const token=process.env.STRATO_REFERENCE_TOKEN,clientToken=process.env.STRATO_STUDIO_TOKEN;
 const accounts=process.env.STRATO_ACCOUNTS==="1";
 if(process.env.STRATO_ACCOUNTS!==undefined&&!["0","1"].includes(process.env.STRATO_ACCOUNTS))throw Error("Invalid accounts flag");
 const providers=accounts?await loadProviders(process.env.STRATO_IDENTITY_PROVIDERS):{};
 const knowledge=accounts||process.env.STRATO_KNOWLEDGE==="1"?{accounts,providers,rag:!accounts&&process.env.STRATO_RAG==="1",
  vectorFile:process.env.STRATO_RAG_VECTORS,vectorSha:process.env.STRATO_RAG_SHA256,
  avatars:process.env.STRATO_GRAVATAR===undefined||process.env.STRATO_GRAVATAR==="1",
  auditDays:Number(process.env.STRATO_AUDIT_DAYS??365),store:process.env.STRATO_KNOWLEDGE_STORE,token:process.env.STRATO_KNOWLEDGE_TOKEN,python:process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",webHosts:process.env.STRATO_KNOWLEDGE_WEB_HOSTS||"",sheets:process.env.STRATO_KNOWLEDGE_SHEETS==="1"}:null;
 delete process.env.STRATO_REFERENCE_TOKEN;delete process.env.STRATO_STUDIO_TOKEN;delete process.env.STRATO_KNOWLEDGE_TOKEN;
 const inference=enabled?{port:Number(process.env.STRATO_REFERENCE_PORT||8766),token,clientToken,pairedChat:accounts&&process.env.STRATO_PAIRED_CHAT==="1"}:null;
 // Only the local parent writes this pipe. Never accept device data from a client.
 let activity=null;
 if(accounts&&enabled&&process.env.STRATO_ACTIVITY_PIPE==="1"){
  let latest=null,updated=0;
  const lines=createInterface({input:process.stdin,terminal:false});
  lines.on("line",line=>{
   latest=null;
   if(line.length<=8192)try{latest=JSON.parse(line);updated=performance.now();}catch{}
  });
  lines.on("close",()=>{latest=null;});
  activity=()=>performance.now()-updated<4000?latest:null;
 }
 // Linux ps/top should identify the single Studio web and API listener.
 if(studio&&accounts)process.title="stratotensor";
 const network=accounts&&studio?networkPolicy(port,knowledge.store,process.env):null;
 const server=createControlServer({port,studio,inference,knowledge,activity,network,
  operator:process.env.STRATO_OPERATOR_NAME,contact:process.env.STRATO_OPERATOR_CONTACT,
  httpAudit:process.env.STRATO_HTTP_AUDIT==="1",devicePath:process.env.STRATO_DEVICE_BINARY||"/usr/bin/strato-devices"});
 const bind=network?.bind||"127.0.0.1";
 server.listen(port,bind,()=>console.error("StratoTensor control preview on "+(bind==="127.0.0.1"?"loopback":bind)+":"+port));
}
