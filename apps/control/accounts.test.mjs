// SPDX-License-Identifier: EUPL-1.2
import {test} from "node:test";
import assert from "node:assert/strict";
import {gravatar} from "./avatar.mjs";
import {randomBytes,generateKeyPairSync,sign,createHash} from "node:crypto";
import {createServer} from "node:http";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {execFileSync,execFile} from "node:child_process";
import {existsSync} from "node:fs";
import {mkdtemp,rm} from "node:fs/promises";
import {createControlServer} from "./server.mjs";
import {subjectOf,validateProviders} from "./identity-providers.mjs";

test("account migration, authorization and MFA invariants",()=>{
 execFileSync("/usr/bin/python3",["-B","tests/test_accounts.py"]);
});
test("scoped ranking, bilingual retrieval and local vector models",()=>{
 execFileSync("/usr/bin/python3",["-B","tests/test_rag.py"]);
});
test("avatar lookup is fixed-host, normalized, bounded and optional",async()=>{
 const user={email:"  EXample@Example.org  ",gravatar:true};
 const bytes=Buffer.from("89504e470d0a1a0a","hex");
 const hash=createHash("sha256").update("example@example.org").digest("hex");
 let calls=0;
 const request=async(url,options)=>{
  calls++;
  assert.equal(url,"https://gravatar.com/avatar/"+hash+"?s=96&r=g&d=404");
  assert.equal(options.redirect,"error");
  assert.equal(options.credentials,"omit");
  return new Response(bytes,{headers:{"content-type":"image/png"}});
 };
 assert.equal(await gravatar(user,true,request),"data:image/png;base64,"+bytes.toString("base64"));
 assert.equal(await gravatar(user,false,request),null);
 assert.equal(await gravatar({...user,gravatar:false},true,request),null);
 assert.equal(calls,1);
 for(const response of [new Response("",{status:404}),new Response("<svg/>",{headers:{"content-type":"image/svg+xml"}}),
   new Response(Buffer.alloc(140000),{headers:{"content-type":"image/png"}})])
  assert.equal(await gravatar(user,true,async()=>response),null);
});
const config={type:"oidc",issuer:"https://login.example.org",authorization:"https://login.example.org/start",
 token:"https://login.example.org/token",jwks:"https://login.example.org/keys",clientId:"studio",clientSecret:randomBytes(32).toString("hex")};
test("SSO rejects blank values and the old documentation placeholder before use",()=>{
 for(const type of ["oidc","github","facebook"]){
  const valid={...config,type};
  assert.deepEqual(validateProviders({campus:valid}).campus,{type});
  for(const field of ["clientId","clientSecret"])for(const value of [undefined,null,"","  ","REPLACE"," replace "]){
   assert.throws(()=>validateProviders({campus:{...valid,[field]:value}}),/Invalid identity/);
  }
 }
});
const {privateKey,publicKey}=generateKeyPairSync("rsa",{modulusLength:2048});
const keys=[{kid:"one",...publicKey.export({format:"jwk"})}];
function jwt(nonce,extra={}){
 const now=Math.floor(Date.now()/1000);
 const text=[{alg:"RS256",kid:"one"},{nonce,iss:config.issuer,aud:config.clientId,sub:"1234",exp:now+30,iat:now,...extra}]
  .map(x=>Buffer.from(JSON.stringify(x)).toString("base64url")).join(".");
 return text+"."+sign("sha256",Buffer.from(text),privateKey).toString("base64url");
}
test("OIDC requires signature, issuer, audience, nonce and lifetime",()=>{
 assert.equal(subjectOf(jwt("n"),keys,config,"n"),"1234");
 for(const claims of [{nonce:"x"},{aud:"other"},{iss:"other"},{exp:1},{azp:"bad"},{aud:["a","studio"]}])
  assert.throws(()=>subjectOf(jwt("n",claims),keys,config,"n"));
 assert.throws(()=>subjectOf(jwt("n").slice(0,-5)+"00000",keys,config,"n"));
 assert.throws(()=>validateProviders({x:{...config,jwks:"http://a.example"}}));
 assert.throws(()=>validateProviders({l:{type:"ldap",url:"ldap://test",dn:"uid={uid}"}}));
});
const listen=s=>new Promise(r=>s.listen(0,"127.0.0.1",()=>r(s.address().port)));
const close=s=>new Promise(r=>{s.closeAllConnections();s.close(r);});
test("browser sessions survive a control restart and require both proofs, origin and active login",async t=>{
 const store=await mkdtemp(join(tmpdir(),"studio-resume-"));
 const password=randomBytes(20).toString("hex");
 const probe=createServer(),port=await listen(probe);await close(probe);
 const origin="http://127.0.0.1:"+port;
 const launch=async()=>{
  const server=createControlServer({port,knowledge:{store,accounts:true},studio:true});
  await new Promise(resolve=>server.listen(port,"127.0.0.1",resolve));
  return server;
 };
 let server;
 t.after(async()=>{if(server?.listening)await close(server);await rm(store,{recursive:true,force:true});});
 execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],
  {input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:store}});
 server=await launch();
 const request=async(op,body,headers={},status=200)=>{
  const response=await fetch(origin+"/api/v1/account/"+op,{method:"POST",
   headers:{"Content-Type":"application/json",Connection:"close",Origin:origin,"X-Studio-Tab":"1",...headers},
   body:JSON.stringify(body)});
  assert.equal(response.status,status);
  return [await response.json(),response.headers.get("set-cookie")];
 };
 const [standard,temporary]=await request("login",{name:"admin",password});
 assert.ok(standard.remaining<=86400&&standard.remaining>86000);
 assert.doesNotMatch(temporary,/Max-Age/);
 const [first,cookie]=await request("login",{name:"admin",password},{"X-Studio-Tab":"remember"});
 assert.ok(first.remaining>604000&&first.remaining<=604800);
 assert.match(cookie,/Path=\/api\/v1\/account\/resume; HttpOnly; SameSite=Strict; Max-Age=604\d{3}/);
 assert.ok(!cookie.includes(first.token)&&!cookie.includes(first.tab));
 const proof=cookie.split(";")[0],body={tab:first.tab};
 await close(server);server=await launch();
 await request("resume",body,{},401);
 await request("resume",{tab:standard.tab},{cookie:proof},401);
 await request("resume",body,{cookie:proof+"; "+proof},401);
 await request("resume",body,{cookie:proof,Origin:"https://other.example.org"},403);
 await request("resume",body,{cookie:proof,"X-Studio-Tab":"0"},401);
 const [again]=await request("resume",body,{cookie:proof});
 assert.ok(again.token===first.token,"Unexpected session after reload");
 assert.equal(again.expires,first.expires);
 assert.ok(again.remaining<=first.remaining);
 const [,expired]=await request("logout",{},{"X-Studio-Handle":first.tab,Authorization:"Bearer "+first.token});
 assert.match(expired,/Max-Age=0/);
 await request("resume",body,{cookie:proof},401);
 const [restored]=await request("resume",{tab:standard.tab},{cookie:temporary.split(";")[0]});
 assert.ok(restored.token===standard.token,"Unexpected session after restart");
});

test("account CLI, session gates and browser SSO with simulated provider",async t=>{
 const store=await mkdtemp(join(tmpdir(),"strato-test-"));
 t.after(()=>rm(store,{recursive:true,force:true}));
 const cli="apps/control/cli.mjs",password=randomBytes(20).toString("hex");
 execFileSync(process.execPath,[cli,"account","bootstrap","admin"],{input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:store}});
 const probe=createServer(),port=await listen(probe);await close(probe);
 const base="http://127.0.0.1:"+port+"/api/v1/";
 const admission={pool:"shared",weightsMiB:31387,budgetMiB:31642,reserveMiB:4352,capMiB:0,cacheMinMiB:256};
 const upstreamToken=randomBytes(32).toString("hex"),otherToken=randomBytes(32).toString("hex");
 let fixtureCalls=0,generated=0;
 const model=createServer(async(req,res)=>{
  assert.ok(req.headers.authorization==="Bearer "+upstreamToken,"Unexpected upstream credential");
  res.setHeader("Content-Type","application/json");
  if(req.url==="/v1/models"){
   let raw="";for await(const chunk of req)raw+=chunk;
   const data=JSON.parse(raw);
   if(data.action==="benchmark-evidence"){
    if(!fixtureCalls++){res.statusCode=429;return res.end('{"error":"inference busy"}');}
    assert.equal(data.workload,"mcp");
    assert.equal(data.query,"Meridian Juniper relay handover signed identifier north");
    return res.end(JSON.stringify({indexMs:1,searchMs:.2,hits:[{id:"north",text:"Fixture"}]}));
   }
   if(data.action==="benchmark"){
    if(data.profile?.workload==="moe"){
     res.statusCode=503;
     return res.end(JSON.stringify({error:"benchmark-hip-cache",admission:{...admission,log:"private"},stderr:"private"}));
    }
    generated++;
    assert.deepEqual(data.evidence,[{id:"north",text:"Fixture"}]);
    return res.end(JSON.stringify({tokens:80}));
   }
  }
  if(req.url==="/v1/generate")return res.end(JSON.stringify({resident:true,classification:"unqualified-resident-reference",
   prompt_format:"raw-text",text:"A new reply",finish_reason:"eos",tokens:[5],prompt_tokens:2,prefill_and_generate_seconds:.45}));
  res.end(JSON.stringify({ready:true,mode:"resident-reference"}));
 });
 const upstream=await listen(model);t.after(()=>close(model));
 const knowledge={store,accounts:true,providers:{uni:config,lab:{...config,clientId:"other"}}};
 const inference={port:upstream,token:upstreamToken};
 assert.throws(()=>createControlServer({knowledge:{...knowledge,token:otherToken}}));
 assert.throws(()=>createControlServer({knowledge,inference:{...inference,clientToken:otherToken}}));
 const control=createControlServer({port,knowledge,inference,studio:true,operator:"Test <Org>"});
 await new Promise(r=>control.listen(port,"127.0.0.1",r));t.after(()=>close(control));
 const http=globalThis.fetch;
 const request=async(op,body={},token="",status=200)=>{
  const r=await http(base+op,{method:"POST",headers:{"Content-Type":"application/json",...token&&{Authorization:"Bearer "+token}},body:JSON.stringify(body)});
  const data=await r.json();assert.equal(r.status,status,op+" "+data.error);return data;
 };
 const info=await (await http(base+"status")).json();
 assert.equal(info.accountsConfigured,true);
 const web="http://127.0.0.1:"+port+"/web/";
 assert.match(await (await http(web)).text(),/<html data-login/);
 for(const path of ["assets/cover-lab.jpg","login.css","login.mjs","assets/mark.svg"])
  assert.equal((await http(web+path)).status,200);
 const policy=await (await http(web+"policies.html")).text();
 assert.match(policy,/Test &lt;Org&gt;/);
 assert.doesNotMatch(policy,/\{\{/);
 assert.equal((await http(base+"devices")).status,401);
 assert.deepEqual(info.providers,[{id:"uni",type:"oidc"},{id:"lab",type:"oidc"}]);
 await request("account/federated",{provider:"uni",subject:"1234"},"",405);
 await request("knowledge/list",{},upstreamToken,401);
 const {token}=await request("account/login",{name:"admin",password});
 const health=async key=>(await http(base+"inference/health",{headers:{Authorization:"Bearer "+key}})).status;
 assert.equal(await health(upstreamToken),401);
 assert.equal(await health(token),200);
 const directory=await new Promise((resolve,reject)=>{
  const child=execFile(process.execPath,[cli,"account","directory"],{env:{STRATO_SESSION:token,STRATO_PORT:String(port)}},
    (err,out)=>err?reject(err):resolve(JSON.parse(out)));child.stdin.end();
 });
 assert.equal(directory.users[0].name,"admin");
 await request("account/add",{name:"faculty",role:"user",provider:"uni",subject:"1234"},token);
 assert.equal(directory.capacity.committed,5_000_000_000);
 for(const name of ["admin","faculty"])await request("library/quota",{name,gb:1},token);
 await request("account/approve",{name:"faculty"},token);
 const [afterApproval,owned]=await Promise.all([request("account/directory",{},token),request("library/list",{},token)]);
 assert.equal(afterApproval.capacity.committed,2_000_000_000);
 assert.equal(owned.gb,1);
 await request("knowledge/list",{},token,403);
 await request("sandbox/plugin-set",{name:"rag",enabled:true},token);
 await request("knowledge/ingest",{id:"info",label:"Info",text:"turquoise"},token);
 await request("knowledge/share",{id:"info",audience:"all",users:[],groups:[]},token);
 const start=await http(base+"account/start/uni",{redirect:"manual"});
 const target=new URL(start.headers.get("location")),cookie=start.headers.get("set-cookie").split(";")[0];
 assert.equal(target.searchParams.get("code_challenge_method"),"S256");
 const authorizationCode=randomBytes(32).toString("hex");
 const callback=target.searchParams.get("redirect_uri")+"?code="+authorizationCode+"&state="+target.searchParams.get("state");
 t.mock.method(globalThis,"fetch",async(url,options)=>{
  assert.equal(options.redirect,"error");
  if(url===config.jwks)return Response.json({keys});
  assert.equal(url,config.token);assert.ok(options.body.get("code")===authorizationCode,"Unexpected authorization code");
  return Response.json({id_token:jwt(target.searchParams.get("nonce"))});
 });
 const page=await http(callback,{headers:{cookie}});
 assert.equal(page.status,200);
 const grant=(await page.text()).match(/<code>([a-f0-9]{64})<\/code>/)[1];
 assert.equal((await http(callback,{headers:{cookie}})).status,401);
 const {token:guest}=await request("account/sso-redeem",{grant});
 await request("account/sso-redeem",{grant},"",400);
 await request("account/directory",{},guest,403);
 await request("server/models",{action:"set-gpu-limit",limitMiB:32768},guest,403);
 for(const action of ["web-settings","web-save","web-internal-status","web-internal-probe","npu-inspect","npu-status","npu-manage"])
  await request("server/models",{action},guest,403);
 const webCall=(action,data={},who=guest)=>request("server/models",{action,...data},who);
 const engineHealth=await webCall("web-internal-status",{},token);
 assert.equal(typeof engineHealth.ready,"boolean");
 assert.deepEqual(await webCall("web-internal-probe",{engine:"google"},token),{status:"disabled"});
 const settings=await webCall("web-settings",{},token);
 assert.equal(settings.search.internal,false);
 assert.equal(settings.search.engine,"duckduckgo");
 assert.equal((await webCall("web-auto",{query:"Translate this text"})).status,"local");
 settings.enabled=false;
 await webCall("web-save",{config:settings},token);
 assert.deepEqual(await webCall("web-auto",{query:"Meteo a Roma"}),{status:"disabled",hits:[]});
 assert.equal((await webCall("web-list")).seeds,undefined);
 await request("account/audit",{},guest,403);
 const log=await request("account/audit",{action:"inference-health",outcome:"authorized"},token);
 assert.equal(log.events[0].actor,"admin");
 assert.equal((await request("account/audit-verify",{},token)).valid,true);
 assert.equal(JSON.stringify(log).includes(token),false);
 await request("knowledge/delete",{id:"info"},guest,404);
 const rag=()=>request("knowledge/rag-search",{query:"turquoise"},guest);
 assert.equal((await rag()).hits.length,0);
 await request("knowledge/activate",{ids:["info"]},guest);
 assert.equal((await rag()).hits.length,1);
 const local=await request("knowledge/rag-search",{query:"turquoise",mode:"hybrid"},guest);
 const quote=()=>request("knowledge/rag-quotes",{queries:["turquoise","purple"]},guest);
 const cited=await quote();
 assert.equal(cited.generated_tokens,0);
 assert.equal(cited.results[0].text,"turquoise");
 assert.deepEqual(cited.results[1],{status:"missing"});
 assert.equal(local.covered,false);
 assert.equal(local.hits.length,1);
 await request("knowledge/rag-search",{query:"turquoise",mode:"cloud"},guest,400);
 await request("knowledge/rag-search",{query:"turquoise",mode:"semantic",path:"other"},guest,400);
 await request("knowledge/search",{query:"turquoise",mode:"hybrid"},guest,400);
 await request("knowledge/share",{id:"info",audience:"private",users:[],groups:[]},token);
 assert.equal((await rag()).hits.length,0);
 assert.deepEqual((await quote()).results[0],{status:"missing"});
 const generation=await request("inference/generate",{prompt:"A private question",max_new_tokens:2},guest);
 const file=generation.file;
 assert.equal((await request("sandbox/history",{id:file.chat},guest)).turns[0].question,"A private question");
 await request("sandbox/download",{id:file.id},token,404);
 await request("sandbox/configure",{days:2,gb:2},guest,403);
 await request("sandbox/plugin-set",{name:"rag",enabled:false},guest,403);
 const {secret}=await request("sandbox/share",{id:file.id,access:"public",hours:1},guest);
 assert.equal(Buffer.from((await request("sandbox/redeem",{secret})).data,"base64").toString(),"A new reply");
 await request("sandbox/revoke",{id:file.id},guest);
 await request("sandbox/redeem",{secret},"",404);
 const saved=await request("library/save",{id:file.id},guest);
 assert.equal((await request("library/context",{id:saved.id},guest)).text,"A new reply");
 await request("library/read",{id:saved.id,offset:0},token,404);
 await request("sandbox/plugin-set",{name:"rag",enabled:false},token);
 await request("knowledge/list",{},token,403);
 const selected={id:file.chat,turn:file.turn,title:"Résumé",format:"pdf"};
 await request("sandbox/export",selected,guest,403);
 await request("sandbox/plugin-set",{name:"documents",enabled:true},token);
 await request("knowledge/list",{},guest,403);
 await request("sandbox/export",selected,token,404);
 await request("sandbox/export",{...selected,format:"exe"},guest,400);
 const doc=await request("sandbox/export",selected,guest);
 assert.equal(doc.scope,"reply");
 const raw=Buffer.from((await request("sandbox/download",{id:doc.id},guest)).data,"base64");
 assert.equal(raw.subarray(0,5).toString(),"%PDF-");
 assert.equal(createHash("sha256").update(raw).digest("hex"),doc.sha);
 const pdf=await request("library/save",{id:doc.id},guest);
 if(existsSync("/usr/bin/pdftotext")){
  const result=await request("library/context",{id:pdf.id},guest);
  assert.match(result.text,/A new reply/);
  assert.ok(!result.text.includes("private question"));
 }else await request("library/context",{id:pdf.id},guest,424);
 const broken=await request("library/begin",{name:"broken.docx",size:3},guest);
 await request("library/append",{id:broken.id,offset:0,data:"QUJD"},guest);
 await request("library/finish",{id:broken.id},guest);
 await request("library/context",{id:broken.id},guest,400);
 await request("sandbox/export",{...selected,title:""},guest,422);
 const mcp=(msg,sid,key=token)=>http(new URL("/mcp",base),{method:"POST",headers:{
  Authorization:"Bearer "+key,"Content-Type":"application/json",Accept:"application/json, text/event-stream",
  ...(sid?{"Mcp-Session-Id":sid,"Mcp-Protocol-Version":"2025-11-25"}:{})},body:JSON.stringify({jsonrpc:"2.0",...msg})});
 const init={method:"initialize",id:1,params:{protocolVersion:"2025-11-25",capabilities:{},clientInfo:{}}};
 assert.equal((await mcp(init)).status,404);
 const chatMcp=(data={},status=200)=>request("knowledge/mcp-search",{query:"turquoise",...data},token,status);
 await chatMcp({},403);
 const bench=(id,workload)=>({id:id.repeat(32),action:"benchmark-start",profile:{model:"example",threads:2,device:"cpu",workload}});
 const status=async(id,expected)=>{
  for(let i=0;i<20;i++){
   await new Promise(resolve=>setTimeout(resolve,80));
   const response=await http(base+"server/models",{method:"POST",headers:{Authorization:"Bearer "+token,
    "Content-Type":"application/json"},body:JSON.stringify({action:"benchmark-status",id:id.repeat(32)})});
   if(response.status===202)continue;
   assert.equal(response.status,expected);return response.json();
  }
  throw Error("No benchmark completion");
 };
 await request("server/models",bench("c","moe"),token,202);
 assert.deepEqual(await status("c",503),{error:"benchmark-hip-cache",admission});
 await request("server/models",bench("a","mcp"),token,202);
 assert.equal((await status("a",400)).error,"benchmark-mcp-off");
 assert.equal(fixtureCalls,0);
 await request("sandbox/plugin-set",{name:"mcp",enabled:true},token);
 await request("server/models",bench("b","mcp"),token,202);
 const evidence=await status("b",200);
 assert.equal(evidence.tool,"strato_search_knowledge");
 assert.equal(evidence.searchMs,.2);
 assert.equal(evidence.hits,1);
 assert.deepEqual(await request("server/models",bench("b","mcp"),token),evidence);
 assert.equal(fixtureCalls,2);
 assert.equal(generated,1);
 await request("server/models",bench("b","rag"),token,409);
 await request("server/models",{action:"benchmark-status",id:"b".repeat(32)},guest,404);
 await request("knowledge/activate",{ids:["info"]},token);
 const viaTool=await chatMcp({source_id:"info"});
 assert.equal(viaTool.hits[0].source_id,"info");
 await chatMcp({tool:"other"},400);
 await chatMcp({query:""},400);
 const session=(await mcp(init)).headers.get("mcp-session-id");assert.ok(session);
 const ready={method:"notifications/initialized"};
 assert.equal((await mcp(ready,session,guest)).status,404);
 assert.equal((await mcp(ready,session)).status,202);
 const q=await (await mcp({method:"tools/call",id:2,params:{name:"strato_search_knowledge",arguments:{query:"turquoise"}}},session)).json();
 assert.match(q.result.content[0].text,/turquoise/);
 const batch=async()=> (await (await mcp({method:"tools/call",id:3,params:{
  name:"strato_quote_knowledge",arguments:{queries:["turquoise","missing"]}}},session)).json()).result;
 const count=async()=> (await (await mcp({method:"tools/call",id:4,params:{
  name:"strato_read_counts",arguments:{patterns:[{prefix:"Aster keeps",suffix:"snapshots."}]}}},session)).json()).result;
 assert.equal((await count()).isError,true);
 assert.equal((await batch()).isError,true);
 await request("sandbox/plugin-set",{name:"rag",enabled:true},token);
 assert.equal(JSON.parse((await batch()).content[0].text).results[0].text,"turquoise");
 await request("knowledge/ingest",{id:"B",label:"Counts",text:"Aster keeps 43 snapshots."},token);
 await request("knowledge/activate",{ids:["info","B"]},token);
 const record=(await count()).structuredContent.results[0];
 assert.deepEqual(record.value,{count:43,source:"B"});
 assert.equal(record.evidence.start,12);
 assert.equal(record.evidence.end,14);
 await request("knowledge/ingest",{id:"copy",label:"Other",text:"Aster keeps 44 snapshots."},token);
 await request("knowledge/activate",{ids:["info","B","copy"]},token);
 assert.deepEqual((await count()).structuredContent.results,[{status:"ambiguous"}]);
 await request("knowledge/activate",{ids:[]},token);
 assert.deepEqual((await chatMcp()).hits,[]);
 assert.equal(JSON.parse((await batch()).content[0].text).results[0].status,"missing");
 assert.deepEqual((await count()).structuredContent.results,[{status:"missing"}]);
 await request("sandbox/plugin-set",{name:"mcp",enabled:false},token);
 assert.equal((await mcp(ready,session)).status,404);
 await request("account/disable",{name:"faculty"},token);
 assert.equal(await health(guest),401);
 await request("knowledge/list",{},guest,401);
});
