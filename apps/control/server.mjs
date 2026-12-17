// SPDX-License-Identifier: EUPL-1.2
// Loopback-only development control service; inference is explicitly opt-in. Not a public API.
import {createServer} from "node:http";
import {randomBytes} from "node:crypto";
import {loadProviders} from "./identity-providers.mjs";
import {createKnowledgeProxy,knowledgeRoutes,managedRoutes} from "./knowledge-proxy.mjs";
import {createInferenceProxy} from "./inference-proxy.mjs";
import {execFile} from "node:child_process";
import {promisify} from "node:util";
import {readFile,stat} from "node:fs/promises";
import {resolve,dirname} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
const run=promisify(execFile);
const apps=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const staticFiles=new Map([
 ["/web/","web/index.html"],["/web/index.html","web/index.html"],
 ...["style.css","app.mjs","accounts.mjs","catalog.mjs","workflows.mjs","artifact-export.mjs","inference-session.mjs","knowledge-session.mjs","assets/mark.svg","assets/topology.svg","assets/hero.svg"].map(x=>["/web/"+x,"web/"+x]),
 ...["workflows.mjs","artifact-export.mjs","inference-stream.mjs"].map(x=>["/shared/"+x,"shared/"+x])
]);
const mime={html:"text/html; charset=utf-8",css:"text/css; charset=utf-8",mjs:"text/javascript; charset=utf-8",svg:"image/svg+xml"};
export function createControlServer({port=8765,studio=false,devicePath="/usr/bin/strato-devices",inference=null,knowledge=null}={}){
 const managed=knowledge?.accounts===true;
 if(managed&&inference?.clientToken!==undefined)throw Error("Unset shared Studio token in accounts mode");
 const proxy=inference?createInferenceProxy(managed?{...inference,clientToken:randomBytes(32).toString("hex")}:inference):null;
 if(!managed&&knowledge&&(knowledge.token===inference?.token||knowledge.token===inference?.clientToken))throw Error("Knowledge credential must be separate");
 const knowledgeProxy=knowledge?createKnowledgeProxy(knowledge):null;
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
 const server=createServer({requestTimeout:10000,headersTimeout:5000,maxHeaderSize:8192},async(req,res)=>{
  res.setHeader("Cache-Control","no-store");res.setHeader("X-Content-Type-Options","nosniff");
  res.setHeader("X-Frame-Options","DENY");res.setHeader("Referrer-Policy","no-referrer");
  const reply=(status,data)=>{if(res.destroyed||res.writableEnded)return;res.statusCode=status;res.setHeader("Content-Type","application/json");res.end(JSON.stringify(data));};
  const hosts=req.headersDistinct.host||[],origins=req.headersDistinct.origin||[];
  if(hosts.length!==1||!["127.0.0.1:"+port,"localhost:"+port].includes(hosts[0]))return reply(403,{error:"loopback only"});
  const knowledgeRoute=knowledgeRoutes.has(req.url)||(managed&&managedRoutes.has(req.url));
  const ssoRoute=managed&&/^\/api\/v1\/account\/(start|callback)\//.test(req.url);
  const inferenceRoute=["/api/v1/inference/health","/api/v1/inference/generate","/api/v1/inference/stream","/api/v1/inference/cancel"].includes(req.url);
  // Module-script fetches use CORS mode and may include the exact same
  // Origin even on loopback. Permit that for explicitly allowlisted assets,
  // never for foreign origins or arbitrary file paths.
  const staticRoute=studio&&req.method==="GET"&&staticFiles.has(req.url);
  if(origins.length&&(origins.length!==1||!(inferenceRoute||knowledgeRoute||ssoRoute||staticRoute)||origins[0]!=="http://"+hosts[0]))return reply(403,{error:"loopback only"});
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
   return await proxy.handle(req,res,reply,session);
  }
  if(req.method!=="GET")return reply(405,{error:"read-only"});
  if(req.url==="/api/v1/status")return reply(200,{schema:1,version:"0.1.0",mode:"standalone-preview",modelExecution:false,inferenceConfigured:Boolean(proxy),knowledgeConfigured:Boolean(knowledgeProxy),accountsConfigured:managed,providers:managed?knowledgeProxy.publicProviders:[],knowledgeWebConfigured:knowledgeProxy?.webEnabled===true,knowledgeSheetsConfigured:knowledgeProxy?.sheetsEnabled===true,clusterConnected:false,studioEnabled:studio,readOnly:!proxy&&!knowledgeProxy});
  if(req.url==="/api/v1/devices")return reply(200,await devices());
  if(!studio||!staticFiles.has(req.url))return reply(404,{error:"not found"});
  try{
   const path=resolve(apps,staticFiles.get(req.url)),s=await stat(path);
   if(!s.isFile()||s.size>2*1024*1024)return reply(404,{error:"asset unavailable"});
   const type=mime[path.split(".").pop()];
   res.setHeader("Content-Type",type);
   res.setHeader("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self' https://huggingface.co; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
   res.end(await readFile(path));
  }catch{return reply(404,{error:"asset unavailable"});}
 });
 // No automatic 100 Continue for an unauthenticated or unsupported body.
 server.on("checkContinue",(_req,res)=>{res.writeHead(417,{"Connection":"close","Cache-Control":"no-store"});res.end();});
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
 const knowledge=accounts||process.env.STRATO_KNOWLEDGE==="1"?{accounts,providers,store:process.env.STRATO_KNOWLEDGE_STORE,token:process.env.STRATO_KNOWLEDGE_TOKEN,python:process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",webHosts:process.env.STRATO_KNOWLEDGE_WEB_HOSTS||"",sheets:process.env.STRATO_KNOWLEDGE_SHEETS==="1"}:null;
 delete process.env.STRATO_REFERENCE_TOKEN;delete process.env.STRATO_STUDIO_TOKEN;delete process.env.STRATO_KNOWLEDGE_TOKEN;
 const inference=enabled?{port:Number(process.env.STRATO_REFERENCE_PORT||8766),token,clientToken}:null;
 const server=createControlServer({port,studio,inference,knowledge,devicePath:process.env.STRATO_DEVICE_BINARY||"/usr/bin/strato-devices"});
 server.listen(port,"127.0.0.1",()=>console.error("StratoTensor control preview on loopback:"+port));
}
