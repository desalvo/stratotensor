// SPDX-License-Identifier: EUPL-1.2
// Fixed authenticated local index routes. No arbitrary paths, shells or queries.
import {validateProviders,federation} from "./identity-providers.mjs";
import {gravatar} from "./avatar.mjs";
import {spawn} from "node:child_process";
import {randomBytes,createHash,createHmac,timingSafeEqual} from "node:crypto";
import {existsSync} from "node:fs";
import {isAbsolute} from "node:path";
import {fileURLToPath} from "node:url";
const adapter=fileURLToPath(new URL("../../tools/knowledge_rpc.py",import.meta.url));
const sheetActions=["preview-sheet","ingest-sheet"];
export const knowledgeRoutes=new Map(["list","search","ingest","delete","ingest-url","refresh-url",...sheetActions].map(action=>["/api/v1/knowledge/"+action,action]));
const operations=["resume","login","sso-redeem","me","logout","change-password","mfa-start","mfa-confirm","mfa-disable",
 "audit","audit-verify","avatar-preference","directory","add","approve","edit","disable","remove","reset-password","reset-mfa","group-add","group-edit","group-remove"];
export const managedRoutes=new Map([
 ["/api/v1/server/models","server-models"],
 ["/api/v1/server/network","server-network"],
 ...["submit","list","cancel","resume","checkpoint","generate","evaluate","delete"].map(op=>["/api/v1/training/"+op,"training-"+op]),
 ...["list","mode","save","forget","clear"].map(op=>["/api/v1/memory/"+op,"memory-"+op]),
 ...["context","quota","list","begin","append","finish","read","save","delete"].map(op=>["/api/v1/library/"+op,"sandbox-lib-"+op]),
 ...["export","chats","history","share-chat","revoke-chat","delete-chat","plugins","plugin-set","configure","policy","purge","list","download","share","redeem","revoke","delete"].map(op=>["/api/v1/sandbox/"+op,"sandbox-"+op]),
 ...operations.map(op=>["/api/v1/account/"+op,op==="login"?op:"account-"+op]),
 ...["original","activate","share","sharing","rag-search","rag-quotes","mcp-search"].map(op=>["/api/v1/knowledge/"+op,op])
]);
const MAX_BODY=6*256*1024+4096,MAX_REPLY=2*1024*1024;
const unavailable={error:"Local knowledge index unavailable."};
const invalid={error:"Invalid or rejected knowledge request."};
const secret=/^[0-9a-f]{64}$/;
const host=/^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

export function createKnowledgeProxy({network=null,models=null,store,token,python="/usr/bin/python3",webHosts="",sheets=false,rag=false,accounts=false,vectorFile="",vectorSha="",providers={},auditDays=365,avatars=true}){
 if(typeof sheets!=="boolean"||typeof store!=="string"||!isAbsolute(store)||typeof python!=="string"||!isAbsolute(python)||typeof accounts!=="boolean"||(accounts?token!==undefined:typeof token!=="string"||!secret.test(token)))throw Error("Invalid knowledge configuration");
 if(typeof webHosts!=="string"||webHosts.length>4096||(webHosts&&(webHosts.split(",").length>32||webHosts.split(",").some(x=>!host.test(x)))))throw Error("Invalid web host allowlist");
 if(!Number.isInteger(auditDays)||auditDays<1||auditDays>3650||typeof avatars!=="boolean")throw Error("Invalid account policy");
 const mcpInstalled=()=>existsSync(new URL("../mcp/http.mjs",import.meta.url))&&existsSync(new URL("../mcp/protocol.mjs",import.meta.url));
 const plugins=validateProviders(providers);
 const sso=federation(providers);
 const publicProviders=Object.entries(plugins).map(([id,p])=>({id,type:p.type}));
 function session(req){
  const values=req.headersDistinct.authorization||[];
  return values.length===1&&/^Bearer [0-9a-f]{64}$/.test(values[0])?values[0].slice(7):"";
 }
 function envelope(key,body){
  return Buffer.concat([Buffer.from('{"token":"'+key+'","body":'),body,Buffer.from('}')]);
 }
 const benchmarks=new Map();
 const fingerprint=value=>createHash("sha256").update(value).digest("hex");
 function prune(map){
  for(const [id,entry] of map)if(entry.until<=Date.now())map.delete(id);
 }
 // The browser holds a handle and an independent HttpOnly proof. Bind them
 // to the accepted origin. SQLite keeps only the original session digest,
 // so a control-service restart need not discard valid sessions.
 const validHandle=id=>typeof id==="string"&&/^[0-9a-f]{32}$/.test(id);
 const cookieName=id=>"studio-"+fingerprint(id).slice(0,32);
 const browserKey=(origin,id,proof)=>createHmac("sha256",Buffer.from(proof,"hex"))
  .update("studio-session-v1\0"+origin+"\0"+id).digest("hex");
 function cookie(res,origin,id,value,ttl){
  res.setHeader("Set-Cookie",cookieName(id)+"="+value+"; Path=/api/v1/account/resume; HttpOnly; SameSite=Strict"+
   (origin.startsWith("https:")?"; Secure":"")+(ttl===undefined?"":"; Max-Age="+ttl));
 }
 function browserLogin(req){
  const mode=req.headers["x-studio-tab"];
  if(!req.studioOrigin||req.headers.origin!==req.studioOrigin||!["1","remember"].includes(mode))return null;
  const id=randomBytes(16).toString("hex"),proof=randomBytes(32).toString("hex");
  return {id,proof,session:{key:browserKey(req.studioOrigin,id,proof),remember:mode==="remember"}};
 }
 function remaining(expires){
  return Math.max(0,expires-Math.floor(Date.now()/1000));
 }
 async function resume(req,data,reply){
  const id=data.tab;
  const rejected=()=>reply(401,{error:"unauthorized"});
  if(!validHandle(id)||!req.studioOrigin||req.headers.origin!==req.studioOrigin||
     req.headers["x-studio-tab"]!=="1")return rejected();
  const prefix=cookieName(id)+"=";
  const values=(req.headers.cookie||"").split(/; */).filter(v=>v.startsWith(prefix));
  if(values.length!==1)return rejected();
  const proof=values[0].slice(prefix.length);
  if(!/^[a-f0-9]{64}$/.test(proof))return rejected();
  const key=browserKey(req.studioOrigin,id,proof);
  const me=await invoke("account-me",envelope(key,Buffer.from("{}")));
  if(!me.ok)return me.error==="unauthorized"?rejected():reply(503,unavailable);
  const {user,expires}=me.data;
  if(!Number.isSafeInteger(expires)||!remaining(expires))return rejected();
  return reply(200,{token:key,user,expires,remaining:remaining(expires),tab:id});
 }
 // Only an explicit refusal before inference may be retried. Never repeat an
 // ambiguous timeout or cache a transient 429 as the job's final response.
 let runningBenchmarks=0;
 async function executeBenchmark(profile,finish){
  const workload=profile?.workload;
  const invokeModel=async data=>{
   for(let retry=0;;retry++){
    let result;
    await models(data,(status,body)=>{result={status,body};});
    if(result.status!==429||result.body?.error==="benchmark-uncertain"||retry===4)return result;
    await new Promise(resolve=>setTimeout(resolve,250*(2**retry)));
   }
  };
  const request={action:"benchmark",profile};
  const metrics={};
  if(workload==="rag"||workload==="mcp"){
   if(!(await runtime())[workload])return finish(400,{error:"benchmark-"+workload+"-off"});
   const query="Meridian Juniper relay handover signed identifier north";
   const start=performance.now();
   let source;
   const lookup=async q=>{
    source=await invokeModel({action:"benchmark-evidence",workload,query:q});
    if(source.status!==200)throw Error("Fixture search unavailable");
    return source.body.hits;
   };
   try{
    if(workload==="mcp"){
     const called=await chatSearch("fixture",Buffer.from(JSON.stringify({body:{query}})),lookup);
     if(!called.ok)throw Error("Tool call failed");
     request.evidence=called.data;
    }else request.evidence=await lookup(query);
   }catch{
    if(source?.status===429)return finish(429,{error:"benchmark-busy"});
    return finish(503,{error:"benchmark-evidence"});
   }
   metrics.retrievalMs=performance.now()-start;
   metrics.searchMs=source.body.searchMs;
   metrics.indexMs=source.body.indexMs;
   metrics.hits=request.evidence.length;
   if(workload==="mcp")metrics.tool="strato_search_knowledge";
  }
  const {status,body}=await invokeModel(request);
  if(status===429)return finish(status,{error:body?.error==="benchmark-uncertain"?"benchmark-uncertain":"benchmark-busy"});
  if(status!==200)return finish(status,body);
  return finish(200,{...body,...metrics});
 }
 // One execution per session/request ID, even when the initial response is lost.
 function benchmark(key,data,reply){
  prune(benchmarks);
  if(!/^[a-f0-9]{32}$/.test(data.id)||typeof data.id!=="string")return reply(400,invalid);
  const id=fingerprint(key)+":"+data.id;
  let job=benchmarks.get(id);
  if(data.action==="benchmark-start"){
   const spec=JSON.stringify(data.profile);
   if(!spec||spec.length>4096)return reply(400,invalid);
   if(job&&job.spec!==spec)return reply(409,{error:"Profile changed"});
   if(!job){
    if(runningBenchmarks>=2||benchmarks.size>=512)return reply(429,{error:"Benchmark capacity"});
    job={spec,until:Date.now()+900000};
    benchmarks.set(id,job);
    const finish=(status,body)=>{job.result={status,body};job.until=Date.now()+300000;};
    runningBenchmarks++;
    void executeBenchmark(data.profile,finish).catch(()=>finish(503,unavailable)).finally(()=>{runningBenchmarks--;});
   }
  }
  if(!job)return reply(404,{error:"Benchmark unavailable"});
  return job.result?reply(job.result.status,job.result.body):reply(202,{pending:true,id:data.id});
 }
 const expected=Buffer.from("Bearer "+token);
 // SQLite serializes changes. Allow independent clients to upload and read
 // concurrently without letting a slow request monopolize all accounts.
 let busy=0;
 const limit=accounts?4:1;
 function authorized(req){
  const values=req.headersDistinct.authorization||[];
  if(values.length!==1)return false;
  const got=Buffer.from(values[0]);return got.length===expected.length&&timingSafeEqual(got,expected);
 }
 async function collect(req){
  const headers=req.headersDistinct,len=headers["content-length"]||[],types=headers["content-type"]||[];
  if(headers["transfer-encoding"]||headers.expect||len.length!==1||!/^\d{1,7}$/.test(len[0])||+len[0]<2||+len[0]>MAX_BODY||types.length!==1||types[0]!=="application/json")throw Error("Invalid framing");
  let size=0;const chunks=[];
  const timer=setTimeout(()=>req.destroy(Error("Body deadline")),10000);
  try{
   for await(const part of req){size+=part.length;if(size>MAX_BODY)throw Error("Body limit");chunks.push(part);}
   if(size!==+len[0])throw Error("Truncated body");
   return Buffer.concat(chunks);
  }finally{clearTimeout(timer);}
 }
 // One local worker drains the persisted FIFO. Never pass model or session credentials.
 let worker=null,requested=false,stopped=false,failures=0;
 const training=fileURLToPath(new URL("../../tools/training_jobs.py",import.meta.url));
 function wake(){
  if(!accounts||stopped||!existsSync(training))return;
  if(worker){requested=true;return;}
  requested=false;
  worker=spawn(python,["-B",training,store],{shell:false,stdio:"ignore",
   env:{PATH:"/usr/bin:/bin",PYTHONUTF8:"1",STRATO_AUDIT_DAYS:String(auditDays)}});
  worker.on("error",()=>{});
  worker.on("close",code=>{
   worker=null;
   if(stopped)return;
   failures=code===0?0:failures+1;
   if(requested)wake();
   else if(failures===1)setTimeout(wake,500).unref();
   else if(failures>1)console.error("Training worker unavailable. Check the managed store.");
  });
 }
 function stop(){stopped=true;worker?.kill();}
 function invoke(action,body){
  return new Promise((resolve,reject)=>{
   const model=accounts&&action==="rag-search"?{STRATO_RAG_VECTORS:vectorFile,STRATO_RAG_SHA256:vectorSha}:{};
   const web=action==="studio-web";
   const program=web?fileURLToPath(new URL("../../tools/chat_web.py",import.meta.url)):adapter;
   const child=spawn(python,["-B",program,store,action],{env:web?{PATH:"/usr/bin:/bin",PYTHONUTF8:"1"}:{...model,STRATO_RAG:rag?"1":"0",STRATO_MCP_AVAILABLE:mcpInstalled()?"1":"0",STRATO_AUDIT_DAYS:String(auditDays),STRATO_ACCOUNTS:accounts?"1":"0",STRATO_AUTH_PLUGINS:JSON.stringify(plugins),PATH:"/usr/bin:/bin",LC_ALL:"C",PYTHONUTF8:"1",STRATO_KNOWLEDGE_WEB_HOSTS:webHosts,STRATO_KNOWLEDGE_SHEETS:sheets?"1":"0"},stdio:["pipe","pipe","ignore"],shell:false});
   let size=0,failed=false;const chunks=[];
   const timer=setTimeout(()=>{failed=true;child.kill("SIGKILL");},action==="sandbox-lib-finish"?300000:15000);
   child.stdout.on("data",chunk=>{size+=chunk.length;if(size>MAX_REPLY){failed=true;child.kill("SIGKILL");}else chunks.push(chunk);});
   child.stdout.on("error",()=>{failed=true;child.kill("SIGKILL");});
   child.stdin.on("error",()=>{failed=true;child.kill("SIGKILL");});
   child.on("error",()=>{failed=true;});
   child.on("close",code=>{
    clearTimeout(timer);
    if(failed||code!==0)return reject(Error("Index adapter failed"));
    try{resolve(JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks))));}catch(e){reject(e);}
   });
   child.stdin.end(body);
  });
 }
 async function handle(req,res,reply){
  let action=knowledgeRoutes.get(req.url)||(accounts&&managedRoutes.get(req.url));
  const key=session(req);
  if(accounts?(!key&&!["account-resume","login","account-sso-redeem","sandbox-redeem"].includes(action)):!authorized(req))return reply(401,{error:"Unauthorized"});
  if(req.method!=="POST")return reply(405,{error:"Method not allowed"});
  if(!action)return reply(404,{error:"Not found"});
  if((action==="ingest-url"||action==="refresh-url")&&!webHosts)return reply(403,{error:"Web knowledge import disabled"});
  if(sheetActions.includes(action)&&!sheets)return reply(403,{error:"Spreadsheet import disabled"});
  if(busy>=limit)return reply(429,{error:"Knowledge index busy"});
  busy++;let released=false;
  try{
   let body,browser;
   try{body=await collect(req);}catch{return reply(400,invalid);}
   if(res.destroyed)return;
   if(accounts){
    try{
     const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(body));
     if(!data||Array.isArray(data)||typeof data!=="object")return reply(400,invalid);
     if(action==="account-resume")return await resume(req,data,reply).catch(()=>reply(503,unavailable));
     if(action==="server-models"){
      if(!models)return reply(404,invalid);
      const identity=await invoke("account-me",envelope(key,Buffer.from("{}")));
      if(!identity.ok)return reply(401,{error:"Unauthorized"});
      if(["benchmark-start","benchmark-status"].includes(data.action))return benchmark(key,data,reply);
      if(data.action==="benchmark"&&("evidence" in data||["rag","mcp"].includes(data.profile?.workload)))
       return reply(400,{error:"benchmark-evidence"});
      if(["npu-inspect","npu-manage","npu-status"].includes(data.action)){
       if(identity.data?.user?.role!=="admin")return reply(403,{error:"Admin only"});
       if(body.length>1024)return reply(400,invalid);
       return await models(data,reply);
      }
      if(["web-auto","web-search","web-settings","web-save","web-list","web-internal-status","web-internal-probe"].includes(data.action)){
       if(["web-settings","web-save","web-internal-status","web-internal-probe"].includes(data.action)&&identity.data?.user?.role!=="admin")return reply(403,{error:"Admin only"});
       if(body.length>65536)return reply(400,invalid);
       const result=await invoke("studio-web",Buffer.from(JSON.stringify(data)));
       return result.ok?reply(200,result.data):reply(400,invalid);
      }
      if(!["list","benchmark","chat-options","download","import","remove","simultaneous","set-chat-options","set-gpu-limit"].includes(data.action))return reply(400,invalid);
      if(["download","import","remove","simultaneous","set-chat-options","set-gpu-limit"].includes(data.action)&&identity.data?.user?.role!=="admin")return reply(403,{error:"Admin only"});
      return await models(data,reply);
     }
     if(action==="server-network"){
      if(!network)return reply(404,invalid);
      const identity=await invoke("account-me",envelope(key,Buffer.from("{}")));
      if(!identity.ok)return reply(401,{error:"Unauthorized"});
      if(identity.data?.user?.role!=="admin")return reply(403,{error:"Admin only"});
      if(!Object.keys(data).length)return reply(200,network.settings());
      if(Object.keys(data).length!==1||typeof data.origin!=="string")return reply(400,invalid);
      if(network.settings().locked)return reply(403,{error:"Operator managed"});
      return reply(200,network.update(data.origin));
     }
     if(action==="account-sso-redeem"){
      if(typeof data.grant!=="string"||Object.keys(data).length!==1)return reply(400,invalid);
      body=Buffer.from(JSON.stringify(sso.redeem(data.grant)));action="federated";
     }
     if(["login","federated"].includes(action))browser=browserLogin(req);
     body=browser?Buffer.from(JSON.stringify({token:"",body:JSON.parse(body),browser:browser.session})):envelope(key,body);
    }catch{return reply(400,invalid);}
   }
   const result=action==="mcp-search"?await chatSearch(key,body):await invoke(action,body);
   if(result?.ok&&["training-submit","training-resume"].includes(action))wake();
   if(result?.ok&&action==="sandbox-plugin-set"&&JSON.parse(body).body.name==="mcp")mcpServer=null;
   if(accounts&&result?.ok===false){
    const status={"rag-limit":422,"rag-model":424,"parser-missing":424,"document-limit":422,capacity:507,quota:413,disabled:403,unauthorized:401,forbidden:403,limited:429,missing:404,"last-admin":409,"protected-admin":409,conflict:409,invalid:400}[result.error];
    if(status)return reply(status,{error:result.error});
   }
   if(result?.ok===true&&result.data&&typeof result.data==="object"){
    if(browser){
     const ttl=remaining(result.data.expires);
     cookie(res,req.studioOrigin,browser.id,browser.proof,browser.session.remember?ttl:undefined);
     Object.assign(result.data,{tab:browser.id,remaining:ttl});
    }
    const id=req.headers["x-studio-handle"];
    if(accounts&&action==="account-logout"&&validHandle(id)&&req.headers.origin===req.studioOrigin)
     cookie(res,req.studioOrigin,id,"",0);
    if(accounts&&action==="account-me")result.data.remaining=remaining(result.data.expires);
    if(accounts&&action==="account-me"&&req.headers["x-studio-avatar"]==="1"){
     busy--;released=true;
     result.data.avatar=await gravatar(result.data.user,avatars);
    }
    if(network&&["sandbox-share","sandbox-share-chat"].includes(action))result.data.externalOrigin=network.settings().origin;
    return reply(200,result.data);
   }
   if(result?.ok===false&&result.error==="conflict")return reply(409,{error:"Knowledge source changed."});
   if(result?.ok===false&&result.error==="invalid")return reply(400,invalid);
   return reply(503,unavailable);
  }catch{return reply(503,unavailable);}
  finally{if(!released)busy--;}
 }
 async function authenticate(req){
  const key=session(req);
  if(!key||!accounts)return "";
  if(busy>=limit)return null;
  busy++;
  const action=req.url.startsWith("/api/v1/inference/")?"inference-"+req.url.split("/").pop():"account-me";
  try{return (await invoke(action,envelope(key,Buffer.from("{}")))).ok===true?key:"";}
  catch{return "";}
  finally{busy--;}
 }
 async function runtime(){
  const off={knowledge:false,rag:false,mcp:false};
  if(!accounts){
   const active=rag&&["rag_plugin","rag_vectors"].every(mod=>existsSync(new URL("../../tools/"+mod+".py",import.meta.url)));
   return {...off,rag:active,knowledge:active};
  }
  try{
   pendingRuntime??=invoke("plugin-status",Buffer.from("{}")).finally(()=>{pendingRuntime=null;});
   return (await pendingRuntime).data||off;
  }catch{return off;}
 }
 async function internal(token,action,data){
  const r=await invoke(action,envelope(token,Buffer.from(JSON.stringify(data))));
  if(!r.ok)throw Error("Operation rejected");
  return r.data;
 }
 // Single-use, server-side MCP client. The browser cannot supply a tool,
 // endpoint or credential inside the tool arguments. Keep /mcp origin rules intact.
 async function chatSearch(key,body,fixture=null){
  if(!mcpInstalled())return {ok:false,error:"disabled"};
  const request=JSON.parse(body).body;
  if(Object.keys(request).some(k=>!["query","source_id"].includes(k)))return {ok:false,error:"invalid"};
  const {createSession}=await import("../mcp/protocol.mjs");
  let failure;
  const dispatch=createSession(async (token,query)=>{
   if(fixture)return fixture(query);
   const result=await invoke("mcp-search",envelope(token,Buffer.from(JSON.stringify({...request,query}))));
   if(!result.ok){failure=result;throw Error("Knowledge access unavailable");}
   return result.data;
  });
  const init=dispatch({jsonrpc:"2.0",id:1,method:"initialize",params:{protocolVersion:"2025-11-25",
   capabilities:{},clientInfo:{name:"stratotensor-chat",version:"0.1.0"}}},key);
  if(!init.result?.capabilities?.tools)throw Error("MCP initialization failed");
  dispatch({jsonrpc:"2.0",method:"notifications/initialized"},key);
  const response=await dispatch({jsonrpc:"2.0",id:2,method:"tools/call",
   params:{name:"strato_search_knowledge",arguments:{query:request.query}}},key);
  if(failure)return failure;
  if(response.error||response.result.isError)return {ok:false,error:"invalid"};
  return {ok:true,data:JSON.parse(response.result.content[0].text)};
 }
 let mcpServer=null,pendingRuntime=null;
 async function mcp(req,res,reply,port){
  if(!accounts||!(await runtime()).mcp)return reply(404,{error:"MCP disabled"});
  if(!mcpServer){
   const {createMcpHttp}=await import("../mcp/http.mjs");
   mcpServer??=createMcpHttp(null,port,{
    async authorize(request){
     const key=session(request);
     if(!key)return "";
     try{await internal(key,"mcp-auth",{});return key;}catch{return "";}
    },
    search:(key,query)=>internal(key,"mcp-search",{query}),
    quotes:(key,queries)=>internal(key,"mcp-quotes",{queries})
   });
  }
  mcpServer.emit("request",req,res);
 }
 function recall(key,mode,query){return internal(key,"memory-recall",{mode,query});}
 async function record(key,chat,name,content,question,excerpts,learn){
  const data=Buffer.from(content).toString("base64");
  return internal(key,"sandbox-record",{name,data,question,...(learn?{learn}:{}),...(excerpts?{excerpts}:{}),...(chat?{chat}:{})});
 }
 async function sweep(){
  const r=await invoke("sandbox-sweep",Buffer.from("{}"));
  if(!r.ok)throw Error("Sweep failed");
 }
 return {handle,authenticate,sso,runtime,mcp,wake,stop,recall,record,sweep,publicProviders,webEnabled:Boolean(webHosts),sheetsEnabled:sheets};
}
