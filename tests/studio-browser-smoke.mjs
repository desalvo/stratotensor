// SPDX-License-Identifier: EUPL-1.2
// Synthetic upstream. Only the optional speech trial decodes audio with a real local model.
import {markPulse,verifyRecording} from "./webm-timing.mjs";
import {waveBytes} from "../apps/web/audio-clip.mjs";
import {randomBytes} from "node:crypto";
import {execFileSync} from "node:child_process";
import {createServer,request} from "node:http";
import {createServer as createTLS} from "node:https";
import {readFileSync} from "node:fs";
import {networkPolicy} from "../apps/control/network.mjs";
import assert from "node:assert/strict";
import {mkdtemp,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createControlServer} from "../apps/control/server.mjs";
const {chromium}=await import(process.env.STRATO_PLAYWRIGHT_MODULE||"playwright");
const upstreamToken=randomBytes(32).toString("hex"),clientToken=randomBytes(32).toString("hex"),knowledgeToken=randomBytes(32).toString("hex");
const speechPython=process.env.STRATO_TEST_SPEECH;
const speech=(mode,input)=>execFileSync(speechPython,["-IB","tests/media_speech.py",mode],{input,timeout:90000});
let speechTrial=false;
const turns=[];let benchmarkCalls=0,npuDeletes=0;
let active=null,stop,removed=false,outputTokens=512,limitMiB=0;
const upstream=createServer(async(req,res)=>{
 assert.ok(req.headers.authorization==="Bearer "+upstreamToken,"Unexpected upstream credential");
 if(req.url==="/health"){res.setHeader("Content-Type","application/json");return res.end(JSON.stringify({ready:true,mode:"resident-reference"}));}
 let body="";for await(const chunk of req)body+=chunk;
 const data=JSON.parse(body);
 if(req.url==="/v1/models"){
  res.setHeader("Content-Type","application/json");
  if(data.action==="benchmark")benchmarkCalls++;
  if(data.action==="benchmark"&&data.profile.device==="llama:hip:gfx1151:0"){
   res.statusCode=503;
   return res.end(JSON.stringify({error:"benchmark-hip-hipblas"}));
  }
  if(data.action==="npu-manage"){
   assert.deepEqual(data,{action:"npu-manage",operation:"delete",name:"fixture"});
   npuDeletes++;
   return res.end(JSON.stringify({status:"running"}));
  }
  if(data.action==="npu-status")return res.end(JSON.stringify(npuDeletes?{status:"deleted",model:"fixture"}:{status:"idle"}));
  if(data.action==="npu-inspect")return res.end(JSON.stringify({available:true,family:"XDNA2",
   recipes:{flm:{backend:"default",state:"installed"}},models:[{id:"fixture",recipe:"flm",downloaded:!npuDeletes},
    {id:"loaded",recipe:"flm",downloaded:true,placement:"lemonade:npu"}]}));
  if(data.action==="set-gpu-limit"){
   limitMiB=data.limitMiB;
   return res.end(JSON.stringify({capMiB:limitMiB}));
  }
  if(data.action==="set-chat-options")outputTokens=data.outputTokens;
  if(["set-chat-options","chat-options"].includes(data.action))return res.end(JSON.stringify({outputTokens}));
  if(data.action==="remove"){
   assert.equal(data.model,"local");
   removed=true;
  }
  return res.end(JSON.stringify(["list","remove"].includes(data.action)?{memory:{reserveMiB:256,moeExtraMiB:4096,requestedMiB:limitMiB,capMiB:limitMiB,pools:[{device:"hip:gfx1151:0",unified:true}],loads:[],cards:[]},outputTokens,default:"test",threads:2,maxThreads:16,gpuPlugins:["llamacpp-hip","ggml-hip"],pluginVendors:["hip"],pluginRPM:true,pairedChat:"warm",lemonadeConfigured:true,npuPlugins:["lemonade"],models:[{id:"test",devices:["cpu","hip:gfx1151:0"],ggmlDevices:["ggml:hip:gfx1151:0"],llamaDevices:["llama:hip:gfx1151:0"],installed:true,source:"test/model"},
    {id:"Qwen4-35B-A3B-Q4_K_M",draftDevice:"draft:hip:gfx1151:0",prefetchDevice:"prefetch:hip:gfx1151:0",cpuContextDevice:"cpucontext:hip:gfx1151:0",contextDevice:"context:hip:gfx1151:0",runtime:"llama.cpp-cpu",source:"ggml-org/test",downloadBytes:32900000000,parts:3,architecture:"MoE",ggmlDevices:["ggml:hip:gfx1151:0"],fitDevices:["llama:fit:hip:gfx1151:0"],devices:["cpu"],installed:true},
    ...removed?[]:[{id:"local",devices:["cpu","native:cpu"],installed:true,removable:true}],
    {id:"Qwen3-4B-Q4_K_M",devices:["cpu"],ggmlDevices:["ggml:hip:gfx1151:0"],installed:true,draftDevice:"draft:hip:gfx1151:0",prefetchDevice:"prefetch:hip:gfx1151:0",cpuContextDevice:"cpucontext:hip:gfx1151:0",contextDevice:"context:hip:gfx1151:0"},
    {id:"openai/audio-fixture",provider:"openai",inputs:["audio"],installed:true,devices:["openai:provider"]},
    {id:"ollama/test",provider:"ollama",inputs:["image"],installed:true,devices:["ollama:provider"]}]}:
    {...data.profile,...(data.profile.device.startsWith("ggml:")?{gpuModelMiB:98.9,ggmlSelection:data.profile.ggmlMode==="lookahead"?"graph":data.profile.ggmlMode,ggmlDecisions:32,gpuLayers:31,
     ...(data.profile.ggmlMode==="lookahead"?{ggmlPasses:15,ggmlProposed:20,ggmlAccepted:16}:{})}:{}),
     callSeconds:data.profile.ggmlMode==="graph"||data.profile.device.startsWith("hip:")?1:2,finishReason:"length",
     outputDigest:(data.profile.device.startsWith("ggml:")?"b":"a").repeat(64),sequence:"abc",gpuProjections:data.profile.device.startsWith("hip:")?10:0,timing:"provider round trip",tokens:32,seconds:8,promptTokens:6,rate:4}));
 }
 if(req.url==="/v1/cancel"){
  assert.equal(data.request_id,active);res.writeHead(202,{"Content-Type":"application/json"});res.end('{"accepted":true}');stop();return;
 }
 assert.equal(req.url,"/v1/stream");
 turns.push(data);active=data.request_id;
 res.writeHead(200,{"Content-Type":"application/x-ndjson"});
 const emit=x=>res.write(JSON.stringify(x)+"\n");
 emit({type:"start",request_id:active});
 if(speechTrial){
  const {text,seconds}=JSON.parse(speech("--recognize",body));
  // Map word counts to the synthetic upstream's required stream counters.
  const words=text.split(/\s+/).length;
  emit({type:"completion",text,generated_tokens:words});
  emit({type:"done",native_generated_tokens:words,generated_tokens:words,prompt_tokens:1,seconds,finish_reason:"eos"});
  active=null;res.end();return;
 }
 if(["context:hip:gfx1151:0","cpucontext:hip:gfx1151:0"].includes(data.profile?.device)){
  assert.equal(data.profile.threads,8);
  emit({type:"completion",text:"Target answer",generated_tokens:4});
  emit({type:"done",native_generated_tokens:4,generated_tokens:4,prompt_tokens:10,seconds:1,finish_reason:"eos",
        outline:{intent:"summary",sources:[1],text:"never display this"}});
  active=null;res.end();return;
 }
 if(["draft:hip:gfx1151:0","prefetch:hip:gfx1151:0"].includes(data.profile?.device)){
  assert.equal(data.profile.threads,8);
  emit({type:"completion",text:"Target answer",generated_tokens:4});
  emit({type:"done",native_generated_tokens:4,generated_tokens:4,prompt_tokens:10,seconds:1,finish_reason:"eos",
        draft:{accepted:2,proposed:3,gpuMs:420,draftMs:data.profile.device.startsWith("prefetch:")?0:580,...(data.profile.device.startsWith("prefetch:")?{incremental:true,bypassed:false}:{}),prefetch:data.profile.device.startsWith("prefetch:"),overlapped:data.profile.device.startsWith("prefetch:")}});
  active=null;res.end();return;
 }
 emit({type:"token",token_id:5,generated_tokens:1,text:"<strong>"});
 if(turns.length===3){
  await new Promise(r=>stop=r);active=null;
  res.end(JSON.stringify({type:"done",finish_reason:"cancelled",generated_tokens:1,native_generated_tokens:1,prompt_tokens:12,seconds:.25})+"\n");return;
 }
 const badCitation=data.messages?.at(-1)?.content?.includes("Sirius is bright. Station 11 has 28 sensors.");
 emit({type:"token",token_id:9,generated_tokens:2,text:"<strong>synthetic reply</strong>"+(badCitation?" [S2]":"")});
 active=null;res.end(JSON.stringify({type:"done",finish_reason:"eos",generated_tokens:2,native_generated_tokens:2,prompt_tokens:12,seconds:.25,prompt_tps:80,prompt_estimated:true,response_tps:10})+"\n");
});
const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});
const upstreamPort=await listen(upstream),probe=createServer(),port=await listen(probe);await close(probe);
const root=await mkdtemp(join(tmpdir(),"strato-browser-"));
// Only this temporary test process substitutes the HTTP connection. Keep
// URL policy, response parsing, SQLite, authenticated bridge and UI real.
let article="Original";
const fixture=createServer((req,res)=>{
 if(req.url.startsWith("/v1/search?")){
  res.writeHead(200,{"Content-Type":"application/json"});
  return res.end(JSON.stringify({results:[
   {name:"Borgoverde",admin3:"Rivabella",longitude:12,latitude:42},
   {name:"Borgoverde",admin3:"Altrove",longitude:11,latitude:45}]}));
 }
 if(req.url.startsWith("/v1/forecast?")){
  assert.equal(new URL(req.url,"http://fixture").searchParams.get("latitude"),"42");
  res.writeHead(200,{"Content-Type":"application/json"});
  return res.end(JSON.stringify({utc_offset_seconds:0,daily_units:{weather_code:"wmo code",
   temperature_2m_min:"°C",temperature_2m_max:"°C",precipitation_probability_max:"%"},
   daily:{time:[new Date().toISOString().slice(0,10)],weather_code:[2],
    temperature_2m_min:[6],temperature_2m_max:[13],precipitation_probability_max:[20]}}));
 }
 if(req.url.startsWith("/html/?q=")){
  assert.equal(new URL(req.url,"http://fixture").searchParams.get("q"),"notizie Galactica");
  res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});
  return res.end('<a class="result__a" href="http://example.org/article">Example</a>');
 }
 assert.equal(req.url,"/article");
 res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});
 res.end("<head><title>hidden</title><body><p>Galactica "+article+"</p><script>hidden</script></body>");
});
const fixturePort=await listen(fixture);
const testPython=join(root,"python-fixture");
await writeFile(testPython,`#!${process.env.STRATO_TEST_PYTHON||"/usr/bin/python3"}
import http.client, os, sys
sys.argv = sys.argv[2:]
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(sys.argv[0]))
import knowledge_web, knowledge_rpc
def fixture(url):
    if url != "http://example.org/article":
        raise ValueError("unexpected test URL")
    return http.client.HTTPConnection("127.0.0.1", ${fixturePort}, timeout=3)
knowledge_web.pinned_connection = fixture
sys.exit(knowledge_rpc.main())
`,{mode:0o700});
const control=createControlServer({port,studio:true,inference:{port:upstreamPort,token:upstreamToken,clientToken},knowledge:{rag:true,store:join(root,"store"),token:knowledgeToken,webHosts:"example.org",sheets:true,python:testPython}});
await new Promise(r=>control.listen(port,"127.0.0.1",r));
let browser;
try{
 browser=await chromium.launch({executablePath:process.env.STRATO_CHROME||"/usr/bin/chromium",headless:true,args:["--no-sandbox","--disable-dev-shm-usage"]});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 // Poll from Node without relaxing the Studio content security policy.
 async function waitUntil(check,description){
  const end=Date.now()+15000;
  while(Date.now()<end){if(await check())return;await new Promise(r=>setTimeout(r,100));}
  throw Error("Browser condition timed out: "+description+"; inference="+await page.locator("#native-status").textContent()+"; knowledge="+await page.locator("#index-status").textContent()+"; retrieval="+await page.locator("#native-rag-status").textContent());
 }
 const turnsReady=n=>waitUntil(async()=>await page.locator(".native-turn").count()===n&&await page.locator("#native-send").isEnabled(),"completed "+n+" turns");
 const errors=[];page.on("pageerror",error=>errors.push(error.message));
 page.on("console",message=>{if(message.type()==="error")console.error("Browser console:",message.text());});
 page.on("response",response=>{if(response.status()>=400)console.error("Browser HTTP:",response.status(),new URL(response.url()).pathname);});
 await page.goto("http://127.0.0.1:"+port+"/web/");
 await page.locator('#nav [data-page="chat"]').click();
 await page.locator("#resident-chat").waitFor({state:"visible"});
 assert.equal(await page.locator("#native-send").isDisabled(),true);
 await page.locator("#native-credential").fill(clientToken);
 await page.locator("#native-connect").click();
 await waitUntil(()=>page.locator("#native-send").isEnabled(),"connected");
 await page.locator("#native-prompt").fill("First question");
 await page.locator("#native-send").click();
 await turnsReady(2);
 assert.equal(await page.locator("#native-history strong").count(),2);
 assert.equal(await page.isChecked("#chat-speed"),false);
 await page.check("#chat-speed");
 assert.deepEqual(await page.locator(".turn-speed").allTextContents(),["Prompt · 12 new · ≈ 80.00 tok/s","Response · 2 tokens · 10.00 tok/s"]);
 await page.uncheck("#chat-speed");
 assert.equal(await page.locator("#native-history").textContent(),"YouFirst questionAssistant<strong>synthetic reply</strong>");
 await page.locator("#native-prompt").fill("Second question");
 await page.locator("#native-send").click();
 await turnsReady(4);
 assert.equal(turns.length,2);
 assert.deepEqual(turns[1].messages.map(m=>m.role),["system","user","assistant","user"]);
 assert.equal(turns[1].messages[2].content,"<strong>synthetic reply</strong>");
 await page.locator("#native-prompt").fill("Cancel this question");
 await page.locator("#native-send").click();
 await waitUntil(async()=>await page.locator("#native-stop").isEnabled()&&(await page.locator("#native-history").textContent()).endsWith("<strong>"),"stream awaiting stop");
 await page.locator("#native-stop").click();
 await waitUntil(async()=>(await page.locator("#native-status").textContent()).startsWith("Generation stopped"),"cancel confirmed");
 assert.equal(await page.locator(".native-turn").count(),4);
 assert.equal(await page.locator("#native-prompt").inputValue(),"Cancel this question");
 await page.locator("#native-prompt").fill("After stop");
 await page.locator("#native-send").click();
 await turnsReady(6);
 assert.ok(!JSON.stringify(turns[3]).includes("Cancel this question"));
 assert.ok((await page.locator("#native-credential").inputValue())==="","Credential field was not cleared");
 await page.locator('#nav [data-page="knowledge"]').click();
 await page.locator("#persistent-knowledge").waitFor({state:"visible"});
 await page.locator("#index-credential").fill(knowledgeToken);
 await page.locator("#index-connect").click();
 await page.locator("#index-ingest").waitFor({state:"visible"});
 await page.locator("#index-id").fill("doc-1");
 await page.locator("#index-label").fill("Local notes");
 await page.locator("#index-file").setInputFiles({name:"notes.txt",mimeType:"text/plain",buffer:Buffer.from("Galactica <script>literal excerpt</script> 🌌")});
 await waitUntil(async()=>(await page.locator("#index-text").inputValue()).includes("Galactica"),"local text file loaded");
 await page.locator("#index-save").click();
 await waitUntil(async()=>(await page.locator("#index-status").textContent())==="Source indexed.","source indexed");
 const workbook=execFileSync(process.env.STRATO_TEST_PYTHON||"/usr/bin/python3",["-B","tests/workbook_fixture.py","xlsx"]);
 await page.locator("#sheet-file").setInputFiles({name:"survey.xlsx",mimeType:"application/octet-stream",buffer:workbook});
 await page.locator("#sheet-preview").click();
 await page.locator("#sheet-review").waitFor({state:"visible"});
 assert.match(await page.locator("#sheet-text").inputValue(),/Restricted/);
 await page.locator("#sheet-name").fill("Survey");
 assert.ok(await page.locator("#sheet-review").isHidden());
 assert.equal(await page.locator("#sheet-text").inputValue(),"");
 await page.locator("#sheet-preview").click();
 await page.locator("#sheet-review").waitFor({state:"visible"});
 assert.doesNotMatch(await page.locator("#sheet-text").inputValue(),/Restricted/);
 assert.doesNotMatch(await page.locator("#index-sources").textContent(),/survey.xlsx/);
 await page.locator("#sheet-id").fill("survey");
 await page.locator("#sheet-save").click();
 await waitUntil(async()=>(await page.locator("#sheet-status").textContent())==="Spreadsheet indexed.","spreadsheet indexing");
 assert.equal(await page.locator("#sheet-text").inputValue(),"");
 assert.match(await page.locator("#index-sources").textContent(),/XLSX original SHA-256/);
 await page.locator("#index-web-ingest").waitFor({state:"visible"});
 await page.locator("#index-web-id").fill("blocked-url");
 await page.locator("#index-web-label").fill("Blocked");
 await page.locator("#index-web-url").fill("http://127.0.0.1/");
 await page.locator("#index-web-save").click();
 await waitUntil(async()=>(await page.locator("#index-status").textContent()).includes("Knowledge request rejected"),"forbidden web target rejected");

 await page.locator("#index-web-id").fill("web-1");
 await page.locator("#index-web-label").fill("Test page");
 await page.locator("#index-web-url").fill("http://example.org/article");
 await page.locator("#index-web-save").click();
 await waitUntil(async()=>(await page.locator("#index-status").textContent()).startsWith("Web page indexed."),"web import");
 article="Revised";
 page.once("dialog",dialog=>dialog.accept());
 await page.getByRole("button",{name:"Refresh page",exact:true}).click();
 await waitUntil(async()=>(await page.locator("#index-status").textContent()).startsWith("Page updated."),"web refresh");
 await page.locator("#index-source").selectOption("web-1");
 await page.locator("#index-query").fill("Galactica");
 await page.locator("#index-find").click();
 await page.locator("#index-results p").waitFor();
 assert.equal(await page.locator("#index-results p").textContent(),"Galactica Revised");
 await page.locator('#nav [data-page="chat-options"]').click();
 await page.locator("#native-rag-query").fill("Galactica");
 await page.locator("#native-rag-source").selectOption("web-1");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").check();
 assert.equal(await page.locator("#native-rag-results p").textContent(),"Galactica Revised");
 await page.locator("#native-rag-source").selectOption("doc-1");
 assert.equal(await page.locator("#native-rag-results input").count(),0);
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").waitFor({state:"visible"});
 await waitUntil(()=>page.locator("#native-rag-results input").isEnabled(),"excerpt selectable");
 await page.locator("#native-rag-results input").check();
 await page.click('#chat-options [data-go="chat"]');
 await page.locator("#native-prompt").fill("Use my notes");
 await page.locator("#native-send").click();
 await turnsReady(8);
 assert.match(turns[4].messages[0].content,/exact bracketed label/);
 assert.ok(!turns[4].messages[0].content.includes("Galactica"));
 assert.ok(turns[4].messages.at(-1).content.includes("[S1]"));
 assert.ok(turns[4].messages.at(-1).content.includes("Galactica"));
 assert.ok(!JSON.stringify(turns[4]).includes("Revised"));
 assert.ok(turns[4].messages.at(-1).content.includes("literal excerpt"));
 assert.equal(await page.locator("#native-history details").count(),1);
 assert.equal(await page.locator("#native-history script").count(),0);
  await page.click('#chat .chat-links [data-go="chat-options"]');
 await page.locator("#native-rag-source").selectOption("web-1");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").check();
 await page.click('#chat-options [data-go="chat"]');
 await page.locator("#native-prompt").fill("Use my page");
 await page.locator("#native-send").click();
 await turnsReady(10);
 assert.ok(turns[5].messages.at(-1).content.includes("Galactica Revised"));
 assert.ok(!JSON.stringify(turns[5]).includes("literal excerpt"));
 assert.match(await page.locator("#native-history details").last().textContent(),/example\.org\/article/);
  await page.click('#chat .chat-links [data-go="chat-options"]');
 await page.locator("#native-rag-query").fill("Torino");
 await page.locator("#native-rag-source").selectOption("survey");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").check();
 await page.click('#chat-options [data-go="chat"]');
 await page.locator("#native-prompt").fill("Use the selected row");
 await page.locator("#native-send").click();
 await turnsReady(12);
 const last=turns[6].messages.at(-1).content;
 assert.match(last,/Torino/);
 assert.match(last,/AA4 \[cached\]/);
 assert.doesNotMatch(last,/Restricted|Galactica/);
 assert.match(await page.locator("#native-history details").last().textContent(),/XLSX original SHA-256/);
 await page.locator("#native-prompt").fill("Next question");
 await page.locator("#native-send").click();
 await turnsReady(14);
 assert.doesNotMatch(JSON.stringify(turns[7]),/Galactica|Torino|Restricted/); // no implicit reuse
 assert.ok(JSON.stringify(turns[7]).includes("Use my notes"));
 await page.locator('#nav [data-page="knowledge"]').click();
 await page.locator("#index-disconnect").click();
 assert.equal(await page.locator("#native-rag-source option").count(),1);
 assert.equal(await page.locator("#index-source option").count(),1);
 assert.equal(await page.locator("#index-sources").textContent(),"");
 await page.locator('#nav [data-page="chat"]').click();
 const storage=JSON.stringify(await page.context().storageState());
 assert.ok(!storage.includes(clientToken)&&!storage.includes(knowledgeToken)&&!storage.includes("First question")&&!storage.includes("Galactica")&&!storage.includes("Torino")&&!storage.includes("survey.xlsx"));
 if(process.env.STRATO_SMOKE_SCREENSHOT)await page.screenshot({path:process.env.STRATO_SMOKE_SCREENSHOT});
 await page.locator("#native-reset").click();assert.equal(await page.locator(".native-turn").count(),0);
 await page.locator("#native-disconnect").click();assert.equal(await page.locator("#native-send").isDisabled(),true);
 const managedPython=join(root,"managed-python");
 await writeFile(managedPython,`#!${process.env.STRATO_TEST_PYTHON||"/usr/bin/python3"}
import os,sys
if not sys.argv[2].endswith("/chat_web.py"):
    os.execv(sys.executable,[sys.executable,*sys.argv[1:]])
import runpy,http.client
sys.dont_write_bytecode=True
sys.argv=sys.argv[2:]
sys.path.insert(0,os.path.dirname(sys.argv[0]))
import knowledge_web
def connection(url):
    if url!="http://example.org/article" and not url.startswith(("https://html.duckduckgo.com/html/?q=",
            "https://geocoding-api.open-meteo.com/v1/search?","https://api.open-meteo.com/v1/forecast?")):
        raise ValueError("unexpected test URL")
    return http.client.HTTPConnection("127.0.0.1",${fixturePort},timeout=3)
knowledge_web.pinned_connection=connection
runpy.run_path(sys.argv[0],run_name="__main__")
`,{mode:0o700});
 const accountStore=join(root,"accounts");
 const password=randomBytes(20).toString("hex");
 execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],{input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:accountStore}});
 const probe2=createServer(),accountPort=await listen(probe2);await close(probe2);
 const policy=networkPolicy(accountPort,accountStore,{STRATO_TRUSTED_PROXIES:"127.0.0.1"});
 const managed=createControlServer({network:policy,port:accountPort,studio:true,knowledge:{store:accountStore,accounts:true,python:managedPython},
   inference:{port:upstreamPort,token:upstreamToken}});
 await new Promise(r=>managed.listen(accountPort,"127.0.0.1",r));
 try{
  await page.goto("http://127.0.0.1:"+accountPort+"/");
  assert.equal(page.url(),"http://127.0.0.1:"+accountPort+"/web/");
  const login=async name=>{
   await page.locator("#account-login input[name=name]").fill(name);
   await page.locator("#account-login input[name=password]").fill(password);
   await page.locator("#submit-login").click();
   await waitUntil(async()=> (await page.locator("#account-status").textContent()).startsWith("Signed in"),"managed login");
  };
  const nav=id=>page.locator('#nav [data-page="'+id+'"]').click();
  await page.locator("#account-login[data-ready]").waitFor();
  await page.locator("#login-language").selectOption("it");
  assert.equal(await page.locator("#login-title").textContent(),"Accedi a StratoTensor Studio");
  assert.equal(await page.locator(".shell").isVisible(),false);
  assert.equal(await page.locator("#privacy-link").getAttribute("href"),"policies.html#privacy-it");
  await page.locator("#toggle-otp").click();
  assert.equal(await page.locator("#login-otp").isEnabled(),true);
  await page.locator("#toggle-otp").click();
  await page.setViewportSize({width:390,height:844});
  await page.locator("#login-language").selectOption("en");
  assert.equal(await page.locator("#login-title").textContent(),"Sign in to StratoTensor Studio");
  assert.ok(await page.locator("#submit-login").isVisible());
  await page.setViewportSize({width:1440,height:1000});
  assert.equal(await page.locator("#login-remember").isChecked(),false);
  await login("admin");
  assert.ok(await page.locator("#overview").isVisible());
  // Normal same-tab recovery, even when the first request meets a busy server.
  assert.equal(await page.evaluate(()=>localStorage.getItem("strato.remember")),null);
  await page.route("**/api/v1/account/resume",route=>route.fulfill({status:503,json:{error:"busy"}}),{times:1});
  await page.reload();
  await page.locator("#overview").waitFor({state:"visible"});
  await waitUntil(async()=> (await page.locator("#account-status").textContent()).startsWith("Signed in"),"session restored");
  assert.equal(await page.locator("#sign-in").isVisible(),false);
  const rechecked=page.waitForResponse(r=>r.url().endsWith("/account/me"));
  await page.evaluate(()=>window.dispatchEvent(new Event("focus")));
  assert.equal((await rechecked).status(),200);
  assert.equal(await page.locator("#sign-in").isVisible(),false);
  console.log("Normal tab restored after 503 and session rechecked on focus");
  await nav("models");
  await waitUntil(async()=>Boolean(await page.inputValue("#qwen-size")),"server catalog loaded");
  await nav("settings");
  await page.click("#web-shortcut");
  assert.equal(await page.locator("#web-enabled").isChecked(),true);
  assert.equal(await page.locator("#web-source,#web-target").count(),0);
  assert.equal(await page.locator("#web-weather").isChecked(),true);
  await page.locator("#web-weather").uncheck();
  const providers=()=>page.locator("#web-order li").evaluateAll(rows=>rows.map(r=>r.dataset.engine));
  const bing=page.locator('#web-order [data-engine="bing"]');
  await bing.locator(".grip").dragTo(page.locator('#web-order [data-engine="duckduckgo"]'));
  assert.equal((await providers())[1],"bing");
  await bing.locator("button").first().click();
  assert.equal((await providers())[0],"bing");
  await page.locator("#web-use-bing").check();
  assert.equal(await page.locator("#web-endpoint").isVisible(),true);
  await page.locator("#web-internal").check();
  assert.equal(await page.locator("#web-endpoint").isVisible(),false);
  assert.equal(await page.locator("#web-use-duckduckgo").isChecked(),false);
  assert.equal(await page.locator("#web-use-searxng").isDisabled(),true);
  assert.equal(await page.locator("#web-test-google").isVisible(),false);
  assert.equal(await page.locator("#web-test-bing").isVisible(),true);
  assert.match(await page.locator("#web-fallback-hint").textContent(),/Enable Google/);
  await page.click("#web-test-bing");
  await page.locator("#web-bing-result").filter({hasText:"save this engine"}).waitFor();
  await page.click("#web-internal-check");
  await page.locator("#web-internal-status").filter({hasText:"Install stratotensor-plugin-searxng"}).waitFor();
  await page.locator("#web-internal").uncheck();
  await page.locator("#web-use-duckduckgo").check();
  await page.locator("#web-use-bing").uncheck();
  await page.getByLabel("Dropbox",{exact:true}).uncheck();
  await page.click("#web-save");
  await page.locator("#web-status").filter({hasText:"Saved."}).waitFor();
  assert.equal(await page.getByLabel("Dropbox",{exact:true}).isChecked(),false);
  assert.equal(await page.locator("#web-weather").isChecked(),false);
  assert.equal((await providers())[0],"bing");
  assert.equal(await page.locator("#web-use-bing").isChecked(),false);
  await page.locator("#web-weather").check();
  await page.click("#web-save");
  await page.locator("#web-status").filter({hasText:"Saved."}).waitFor();
  await nav("settings");
  await page.locator("#gpu-pools").filter({hasText:"unified memory"}).waitFor();
  assert.match(await page.locator("#gpu-pools").textContent(),/MoE reserve 4352 MiB/);
  await page.fill("#gpu-limit","65536");
  await page.click("#gpu-limit-form button");
  await page.locator("#gpu-limit-status").filter({hasText:"65536 MiB"}).waitFor();
  await page.locator("#gpu-limit:enabled").waitFor({state:"attached"});
  await page.fill("#chat-default-tokens","640");
  await page.click("#chat-default-form button");
  await page.locator("#chat-default-status").filter({hasText:"640"}).waitFor();
  await nav("models");
  await page.locator("#engine-list").filter({hasText:"Parallel GPU + NPU chat"}).waitFor();
  await page.locator("#npu-admin summary").click();
  const pairedFile=page.locator("#pair-report");
  await pairedFile.setInputFiles({name:"pair.json",mimeType:"application/json",
   buffer:readFileSync(new URL("../benchmarks/field/strix-halo-xdna-20261223.json",import.meta.url))});
  const resultPanel=page.locator("#pair-result");
  await resultPanel.filter({hasText:"4.511 s serial → 2.854 s parallel (-36.7%)"}).waitFor();
  assert.match(await resultPanel.textContent(),/GPU 0\/8 · NPU 0\/8/);
  await pairedFile.setInputFiles({name:"sampled.json",mimeType:"application/json",
   buffer:readFileSync(new URL("../benchmarks/field/strix-halo-xdna-sampled-20261223.json",import.meta.url))});
  await resultPanel.filter({hasText:"4/4 parallel windows"}).waitFor();
  assert.match(await resultPanel.textContent(),/4\.509 s serial → 2\.849 s parallel/);
  await pairedFile.setInputFiles({name:"moe.json",mimeType:"application/json",
   buffer:readFileSync(new URL("../benchmarks/field/strix-halo-xdna-moe-20261223.json",import.meta.url))});
  await resultPanel.filter({hasText:"Qwen4 MoE · 41 GPU layers"}).waitFor();
  assert.match(await resultPanel.textContent(),/6\.570 s serial → 4\.789 s parallel/);
  assert.match(await resultPanel.textContent(),/40\.75 → 40\.10 decisions\/s · NPU 35\.73 → 28\.82 tokens\/s/);
  assert.doesNotMatch(await resultPanel.textContent(),/4\.509|Qwen3 dense/);
  await pairedFile.setInputFiles({name:"budget.json",mimeType:"application/json",
   buffer:Buffer.from(JSON.stringify({schema:"studio-xdna-pair-1",source:"a".repeat(40),stage:"gpu-ready",
    status:"incomplete",rows:[],gpu:{ready:false,model:"Qwen4-35B-A3B-Q4_K_M",reason:"budget",
     admission:{weightsMiB:31374,budgetMiB:26014,capMiB:40960,reserveMiB:4352,gpuFreeMiB:114679,hostAvailableMiB:30366}}}))});
  await resultPanel.filter({hasText:"shortfall 5360 MiB"}).waitFor();
  assert.doesNotMatch(await resultPanel.textContent(),/parallel windows|4\.509/);
  await pairedFile.setInputFiles({name:"unloaded.json",mimeType:"application/json",
   buffer:Buffer.from(JSON.stringify({schema:"studio-xdna-pair-1",source:"a".repeat(40),stage:"npu-ready",
    status:"incomplete",rows:[],npu:{ready:false,reason:"load-model",downloaded:["private"],loaded:[]}}))});
  await resultPanel.filter({hasText:"Load one downloaded chat model"}).waitFor();
  assert.doesNotMatch(await resultPanel.textContent(),/private|shortfall/);
  await pairedFile.setInputFiles({name:"bad.json",mimeType:"application/json",buffer:Buffer.from("<invalid>")});
  await resultPanel.filter({hasText:"Cannot compare"}).waitFor();
  assert.doesNotMatch(await resultPanel.textContent(),/4.511|<invalid>/);
  await page.locator("#npu-inspect").click();
  await page.locator("#npu-status").filter({hasText:"XDNA2"}).waitFor();
  await page.locator("#npu-choices button").filter({hasText:/^Load$/}).waitFor();
  const deleteNpu=page.locator("#npu-choices button").filter({hasText:"Delete from disk"});
  assert.equal(await deleteNpu.count(),1);
  page.once("dialog",dialog=>dialog.dismiss());
  await deleteNpu.click();
  assert.equal(npuDeletes,0);
  page.once("dialog",dialog=>dialog.accept());
  await deleteNpu.click();
  await page.locator("#npu-status").filter({hasText:"Deleted from disk"}).waitFor();
  await page.locator("#npu-choices button").filter({hasText:"Download and load"}).waitFor();
  assert.equal(npuDeletes,1);
  assert.equal(await deleteNpu.count(),0);
  await page.locator("#engine-list summary").filter({hasText:"Install AMD HIP plugins"}).click();
  assert.equal(await page.locator("#engine-list code").filter({hasText:"dnf install"}).textContent(),
               "dnf install --refresh stratotensor-plugin-native-hip");
  const remove=page.locator("#engine-list button").filter({hasText:"Delete from server"});
  assert.equal(await remove.count(),1);
  page.once("dialog", dialog=>dialog.dismiss());
  await remove.click();
  assert.equal(removed,false);
  page.once("dialog", dialog=>dialog.accept());
  await remove.click();
  await page.locator("#engine-message").filter({hasText:"Removed · local"}).waitFor();
  assert.equal(removed,true);
  assert.equal(await remove.count(),0);
  assert.equal(await page.inputValue("#qwen-size"),"Qwen4-35B-A3B");
  assert.equal(await page.inputValue("#qwen-quant"),"Qwen4-35B-A3B-Q4_K_M");
  await page.locator("#engine-list button").filter({hasText:"New chat"}).first().click();
  await page.click('#chat .chat-links [data-go="chat-options"]');
  assert.ok((await page.locator("#engine-list").textContent()).includes("NPU plugins · lemonade"));
  await page.selectOption("#chat-device","ggml:hip:gfx1151:0");
  assert.equal(await page.inputValue("#chat-device"),"ggml:hip:gfx1151:0");
  await page.selectOption("#chat-device","llama:hip:gfx1151:0");
  assert.equal(await page.inputValue("#chat-device"),"llama:hip:gfx1151:0");
  await page.selectOption("#chat-device","cpu");
  await page.selectOption("#chat-threads","12");
  await page.click("#chat-benchmark");
  assert.equal(await page.inputValue("#bench-threads"),"12");
  await page.selectOption("#bench-device","hip:gfx1151:0");
  assert.equal(await page.isVisible("#bench-threads"),false);
  // Drop the response after the server accepted this measurement.
  const priorCalls=benchmarkCalls;
  let lostStart=false;
  const dropStart=async route=>{
   if(!lostStart&&route.request().postDataJSON()?.action==="benchmark-start"){
    lostStart=true;
    const response=await route.fetch();
    assert.equal(response.status(),202);
    await route.abort("aborted");
   }else await route.continue();
  };
  await page.route("**/api/v1/server/models",dropStart);
  await page.click("#run-benchmark");
  await page.locator("#bench-result").filter({hasText:"4.00 tokens/s"}).waitFor();
  await page.unroute("**/api/v1/server/models",dropStart);
  assert.ok(lostStart);
  assert.equal(benchmarkCalls,priorCalls+1);
  await page.selectOption("#bench-device","llama:hip:gfx1151:0");
  await page.click("#run-benchmark");
  await page.locator("#bench-result").filter({hasText:"libhipblas.so.3"}).waitFor();
  await page.selectOption("#bench-device","hip:gfx1151:0");
  await page.click("#compare-panel summary");
  await page.selectOption("#compare-engine","ollama/test");
  page.once("dialog", dialog=>dialog.accept());
  await page.click("#compare-run");
  // An external provider cannot demonstrate local weight identity.
  const comparison=page.locator("#compare-result");
  await comparison.filter({hasText:"ratio omitted"}).waitFor();
  assert.match(await comparison.textContent(),/full call.*32.00 tokens\/s.*16.00 tokens\/s/);
  assert.doesNotMatch(await comparison.textContent(),/×/);
  page.once("dialog", dialog=>dialog.accept());
  await page.selectOption("#bench-device","ggml:hip:gfx1151:0");
  await page.click("#ggml-race");
  await page.locator("#race-result").filter({hasText:"GPU / host throughput 2.000×"}).waitFor();
  await page.selectOption("#bench-device","hip:gfx1151:0");
  page.once("dialog", dialog=>dialog.accept());
  await page.click("#local-race");
  await page.locator("#race-result").filter({hasText:"Matching text and counts"}).waitFor();
  assert.match(await page.locator("#race-result").textContent(),/ggml:hip:gfx1151:0 excluded/);
  page.once("dialog", dialog=>dialog.accept());
  await page.click("#native-race");
  await page.locator("#race-result").filter({hasText:"matching tokens"}).waitFor();
  await page.click("#use-winner");
  assert.equal(await page.inputValue("#chat-device"),"cpu");
  assert.equal(await page.inputValue("#chat-threads"),"12");
  await nav("accounts");
  assert.equal(await page.locator("#sign-in").isVisible(),false);
  assert.equal(await page.locator("#account-name").textContent(),"admin");
  await page.locator('[data-user="admin"] summary').click();
  await page.locator("#edit-admin input[name=first_name]").fill("Alex");
  await page.locator("#edit-admin input[name=last_name]").fill("Rossi");
  await page.locator("#edit-admin button").click();
  await waitUntil(async()=> (await page.locator("#account-name").textContent())==="Alex Rossi","profile saved");
  await page.locator("#account-panel summary").filter({hasText:"Server audit"}).click();
  await page.locator(".audit-list strong").filter({hasText:"account-edit"}).first().waitFor();
  await page.getByRole("button",{name:"Verify integrity"}).click();
  await waitUntil(async()=> (await page.locator("#account-status").textContent()).includes("verified"),"verify audit");
  await page.locator("#directory summary").first().click();
  await page.locator("#account-add input[name=name]").fill("reader");
  await page.locator("#account-add input[name=password]").fill(password);
  await page.locator("#account-add button").click();
  await page.locator('[data-user="reader"] summary').click();
  assert.equal(await page.locator("#quota-reader input").inputValue(),"5");
  await page.locator("#quota-reader input").fill("1");
  await page.locator("#quota-reader button").click();
  await page.locator("#account-status").filter({hasText:"Library quota saved"}).waitFor();
  await page.locator('[data-user="reader"] summary').click();
  await page.getByRole("button",{name:"Approve",exact:true}).click();
  await page.locator("#directory p").filter({hasText:"6.00 GB committed"}).waitFor();
  await page.locator('[data-user="reader"] summary').filter({hasText:"active"}).waitFor();
  await page.locator("#directory summary").filter({hasText:"Add group"}).click();
  await page.locator("#group-add input[name=name]").fill("team");
  await page.locator('#group-add input[value="reader"]').check();
  await page.locator("#group-add button").click();
  await page.locator('[data-group="team"]').waitFor();
  assert.equal(await page.locator('#nav [data-page="knowledge"]').isVisible(),false);
  // The initial network read fills the form just before the policy request.
  // Wait for that request to avoid overwriting the test's freshly typed origin.
  const settingsReady=page.waitForResponse(r=>r.url().endsWith("/sandbox/policy"));
  await nav("settings");
  assert.equal((await settingsReady).status(),200);
  const key=join(root,"proxy.key"),cert=join(root,"proxy.crt");
  execFileSync("openssl",["req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=127.0.0.1","-keyout",key,"-out",cert],{stdio:"ignore"});
  const edge=createTLS({key:readFileSync(key),cert:readFileSync(cert)},(req,res)=>{
   const hop=request({host:"127.0.0.1",port:accountPort,path:req.url,method:req.method,
    headers:{...req.headers,"x-forwarded-proto":"https"}},r=>{res.writeHead(r.statusCode,r.headers);r.pipe(res);});
   hop.on("error",()=>res.destroy());req.pipe(hop);
  });
  const external="https://127.0.0.1:"+await listen(edge);
  const remote=await browser.newPage({ignoreHTTPSErrors:true});
  async function saveOrigin(value){
   await page.locator("#external-origin").fill(value);
   page.once("dialog",d=>d.accept());
   const result=page.waitForResponse(r=>r.url().endsWith("/server/network")&&r.request().postDataJSON().origin===value);
   await page.locator("#network-save").click();
   assert.equal((await result).status(),200);
   assert.equal(policy.settings().origin,value);
  }
  try{
   await saveOrigin(external);
   await remote.goto(external+"/");
   assert.equal(remote.url(),external+"/web/");
   console.log("Local and HTTPS proxy root redirects passed");
   await remote.locator("#account-login[data-ready]").waitFor();
   await remote.locator("#account-login input[name=name]").fill("admin");
   await remote.locator("#account-login input[name=password]").fill(password);
   await remote.locator("#login-remember").check();
   await remote.locator("#submit-login").click();
   await remote.locator("#overview").waitFor({state:"visible"});
   assert.equal(await remote.evaluate(()=>localStorage.getItem("strato.remember")?.length),32);
   await remote.evaluate(()=>sessionStorage.removeItem("strato.tab"));
   await remote.reload();
   await remote.locator('#nav [data-page="settings"]').click();
   await waitUntil(async()=>await remote.locator("#external-origin").inputValue()===external,"HTTPS external name");
   await remote.locator('#nav [data-page="accounts"]').click();
   await remote.getByRole("button",{name:"Sign out"}).click();
   await remote.locator("#account-login[data-ready]").waitFor();
   assert.equal(await remote.evaluate(()=>localStorage.getItem("strato.remember")),null);
   console.log("Remembered HTTPS session restored without tab storage and removed on logout");
   await saveOrigin("");
   assert.equal((await remote.request.get(external+"/web/")).status(),403);
   console.log("Studio browser external origin, HTTPS proxy login and revocation passed");
  }finally{await remote.close();await close(edge);}
  await nav("plugins");
  await page.locator("#enable-training").click();
  await page.locator("#enable-training").filter({hasText:"Disable"}).waitFor();
  await page.locator("#enable-documents").click();
  await page.locator("#enable-documents").filter({hasText:"Disable"}).waitFor();
  assert.equal(await page.locator('#nav [data-page="knowledge"]').isVisible(),false);
  await page.locator("#enable-rag").click();
  await page.locator("#enable-rag").filter({hasText:"Disable"}).waitFor();
  await page.locator("#enable-mcp").click();
  await page.locator("#enable-mcp").filter({hasText:"Disable"}).waitFor();
  await page.locator('#nav [data-page="knowledge"]').waitFor({state:"visible"});
  await nav("knowledge");
  await page.locator("#index-id").fill("managed-doc");
  await page.locator("#index-label").fill("Shared article");
  await page.locator("#index-text").fill("Sirius is bright. Station 11 has 28 sensors.");
  await page.locator("#index-save").click();
  await page.getByRole("button",{name:"Share",exact:true}).click();
  await page.locator("#share-source select").selectOption("selected");
  await page.locator('#share-source input[value="team"]').check();
  await page.getByRole("button",{name:"Save visibility"}).click();
  await waitUntil(async()=> (await page.locator("#index-status").textContent())==="Visibility saved.","share");
  await nav("accounts");
  await page.getByRole("button",{name:"Sign out"}).click();
  await page.locator("#account-login[data-ready]").waitFor();
  assert.equal(await page.evaluate(()=>localStorage.getItem("strato.remember")),null);
  await login("reader");
  assert.ok(await page.locator("#overview").isVisible());
  assert.equal(await page.locator("#directory").count(),0);
  await nav("knowledge");
  assert.equal(await page.locator("#index-sources button").count(),0);
  await nav("chat");
  await nav("training");
  await page.locator("#cpu-example").click();
  assert.equal(await page.locator("#cpu-name").inputValue(),"Sequence experiment");
  await page.locator("#cpu-start").click();
  const trained=page.locator('.cpu-run[data-status="completed"]');
  await trained.waitFor();
  assert.match(await trained.textContent(),/120 \/ 120 steps/);
  assert.equal(await trained.locator("svg").count(),1);
  await page.setViewportSize({width:390,height:844});
  await trained.getByLabel("Sample prefix").fill("alpha ");
  await trained.getByText("Generate sample").click();
  await trained.locator("pre").filter({hasText:"beta gamma"}).waitFor();
  const downloading=page.waitForEvent("download");
  await trained.getByText("Download checkpoint").click();
  const checkpoint=await downloading;
  assert.match(checkpoint.suggestedFilename(),/^strato-[a-f0-9]{32}-120\.json$/);
  assert.equal(await checkpoint.failure(),null);
  assert.ok(!JSON.stringify(await page.context().storageState()).includes("alpha beta gamma"));
  await page.setViewportSize({width:1440,height:1000});
  await page.locator("#cpu-jobs").getByText("New training job").click();
  await page.locator("#cpu-method").selectOption("qlora");
  await page.locator("#cpu-base").selectOption({index:1});
  await page.locator("#cpu-example").click();
  await page.locator("#cpu-steps").fill("20");
  await page.locator("#cpu-start").click();
  await page.locator('.cpu-run[data-status="completed"]').filter({hasText:"qlora"}).waitFor();
  await page.locator("#cpu-jobs").getByText("New training job").click();
  await page.locator("#cpu-method").selectOption("scratch");
  await page.locator("#cpu-experts").selectOption("4");
  await page.locator("#cpu-example").click();
  await page.locator("#cpu-steps").fill("5");
  await page.locator("#cpu-start").click();
  await page.locator('.cpu-run[data-status="completed"]').filter({hasText:"MoE · top 2 of 4"}).waitFor();
  const probe=page.locator('.cpu-run[data-status="completed"]').filter({hasText:"MoE · top 2 of 4"}).locator(".training-eval");
  await probe.locator("summary").click();
  await probe.locator("textarea").fill("beta alpha beta");
  await probe.locator("button").click();
  await probe.locator("pre").filter({hasText:"Expert assignments"}).waitFor();
  console.log("CPU training passed with actual worker, mobile download, 4-bit adaptation, MoE and external scoring.");
  await nav("chat-options");
  const source=page.locator('#rag-documents input[value="managed-doc"]');
  assert.equal(await source.isChecked(),false);
  await page.locator("#native-rag-query").fill("Sirius");
  await page.locator("#native-rag-search").click();
  await waitUntil(async()=> (await page.locator("#native-rag-status").textContent())==="No matching excerpts.","default off");
  await source.check();await page.locator("#rag-apply").click();
  await waitUntil(async()=> (await page.locator("#rag-feedback").textContent())==="Personal RAG selection saved.","activation");
  await page.locator("#exact-lookup summary").click();
  await page.locator("#exact-template").fill("Station 11 has {value} sensors");
  await page.locator("#exact-form button").click();
  await page.locator("#exact-result").filter({hasText:"28 · Station 11 has 28 sensors · Shared article"}).waitFor();
  assert.match(await page.locator("#exact-result").textContent(),/0 generated tokens/);
  await page.locator("#exact-template").fill("Station 7 has {value} sensors\nStation 11 has {value} sensors");
  await page.locator("#exact-form button").click();
  await page.locator("#exact-result p").filter({hasText:"2. 28 · Station 11 has 28 sensors"}).waitFor();
  assert.match(await page.locator("#exact-result").textContent(),/1. No exact match/);
  await page.locator("#native-rag-search").click();
  await page.locator("#native-rag-results input").waitFor();
  assert.equal(await page.locator("#native-rag-results p").textContent(),"Sirius is bright. Station 11 has 28 sensors.");
  const method=page.locator("#native-rag-mode");
  assert.equal(await method.inputValue(),"keyword");
  await method.selectOption("mcp");
  await page.locator("#native-rag-search").click();
  await page.locator("#native-rag-results .rag-match").filter({hasText:"MCP · strato_search_knowledge"}).waitFor();
  assert.equal(await page.locator("#native-rag-results p").textContent(),"Sirius is bright. Station 11 has 28 sensors.");
  await method.selectOption("semantic");
  assert.equal(await page.locator("#native-rag-results input").count(),0);
  await page.locator("#native-rag-query").fill("luminosa");
  await page.locator("#native-rag-search").click();
  await page.locator("#native-rag-results .rag-match").filter({hasText:"Semantic · cosine"}).waitFor();
  await method.selectOption("hybrid");
  await page.locator("#native-rag-query").fill("Sirius luminosa");
  await page.locator("#native-rag-search").click();
  await page.locator("#native-rag-results .rag-match").filter({hasText:"Keyword + semantic"}).waitFor();
  assert.equal(await page.locator("#native-rag-results input").isChecked(),false);
  await page.locator("#native-rag-results input").check();
  await nav("settings");
  assert.equal(await page.locator("#server-settings").isVisible(),false);
  assert.equal(await page.locator("#network-settings").isVisible(),false);
  assert.equal(await page.isVisible("#chat-server-settings"),false);
  assert.equal(await page.isVisible("#gpu-server-settings"),false);
  await nav("library");
  await page.locator("#library-usage").filter({hasText:"1 GB"}).waitFor();
  await page.locator("#library-upload").setInputFiles({name:"notes.txt",mimeType:"text/plain",buffer:Buffer.from("Rigel is blue.")});
  await page.getByRole("button",{name:"Use in chat"}).click();
  await page.locator("#workspace-dialog button").filter({hasText:"Attach"}).click();
  await page.click('#chat .chat-links [data-go="chat-options"]');
  await page.locator("#memory-details summary").click();
  assert.equal(await page.locator("#memory-mode").inputValue(),"off");
  await page.locator("#memory-text").fill("Private Polaris preference");
  await page.locator("#memory-kind").selectOption("preference");
  await page.locator("#memory-save").click();
  await page.locator("#memory-list strong").filter({hasText:"Polaris"}).waitFor();
  await page.locator("#memory-mode").selectOption("adaptive");
  await page.locator("#memory-status").filter({hasText:"Adaptive"}).waitFor();
  await page.click('#chat-options [data-go="chat"]');
  await page.selectOption("#chat-engine","Qwen4-35B-A3B-Q4_K_M");
  await page.click('#chat .chat-links [data-go="chat-options"]');
  await page.selectOption("#chat-device","ggml:hip:gfx1151:0");
  assert.match(await page.locator("#chat-device option:checked").textContent(),/ggml MoE · HIP/);
  await page.selectOption("#chat-device","llama:fit:hip:gfx1151:0");
  assert.match(await page.locator("#chat-device option:checked").textContent(),/CPU \+ GPU auto-fit/);
  await page.click('#chat-options [data-go="chat"]');
  await page.locator("#native-prompt").fill("Managed test");
  await page.locator("#native-send").click();
  await page.locator("#native-history button").filter({hasText:"Save to Library"}).click();
  await page.locator("#native-history small").filter({hasText:"Saved"}).waitFor();
  assert.equal(turns.at(-1).profile.model,"Qwen4-35B-A3B-Q4_K_M");
  assert.equal(turns.at(-1).profile.device,"llama:fit:hip:gfx1151:0");
  assert.equal(turns.at(-1).max_new_tokens,640);
  assert.ok(turns.at(-1).messages.at(-1).content.includes("Rigel is blue."));
  assert.ok(turns.at(-1).messages.at(-1).content.includes("Private Polaris preference"));
  assert.ok(!turns.at(-1).messages[0].content.includes("Polaris"));
  assert.ok(turns.at(-1).messages.at(-1).content.includes("[S1] " + JSON.stringify("Sirius is bright. Station 11 has 28 sensors.")));
  await page.locator("#native-history .citation-review.unknown").filter({hasText:"Unknown reference [S2]"}).waitFor();
  assert.ok(!turns.at(-1).messages.at(-1).content.includes("[S2]"));
  console.log("Managed RAG smoke passed: semantic Italian query, hybrid match and explicit context with Library attachment.");
  await page.getByRole("button",{name:"Export reply",exact:true}).click();
  await page.locator("#export-title").fill("Test report");
  assert.equal(await page.locator("#export-format option").count(),12);
  await page.locator("#export-format").selectOption("docx");
  await page.getByRole("button",{name:"Create document",exact:true}).click();
  await page.locator("#workspace-body strong").filter({hasText:".docx"}).waitFor();
  const waiting=page.waitForEvent("download");
  await page.locator("#workspace-body").getByRole("button",{name:"Download",exact:true}).click();
  const document=await waiting;
  assert.match(document.suggestedFilename(),/^Test-report-[0-9a-f]{8}\.docx$/);
  assert.equal(await document.failure(),null);
  await page.locator("#workspace-body").getByRole("button",{name:"Save to Library"}).click();
  await page.locator("#workspace-body").getByText("Saved to your Library.").waitFor();
  await page.locator("#workspace-close").click();
  await nav("library");
  await page.locator("#library-files .workspace-row").filter({hasText:document.suggestedFilename()}).getByText("Use in chat").click();
  const extract=await page.locator("#workspace-body textarea").inputValue();
  assert.ok(extract.includes("synthetic reply")&&!extract.includes("Managed test")&&!extract.includes("Rigel"));
  await page.locator("#workspace-close").click();
  await nav("artifacts");
  await page.locator("#saved-chats").getByText("Export chat").click();
  await page.locator("#export-format").selectOption("pdf");
  await page.getByRole("button",{name:"Create document",exact:true}).click();
  await page.locator("#workspace-body strong").filter({hasText:".pdf"}).waitFor();
  await page.locator("#workspace-close").click();
  await page.locator("#saved-files strong").filter({hasText:".pdf"}).waitFor();
  await page.locator("#saved-chats").getByText("Export chat").click();
  await page.locator("#export-format").selectOption("json");
  await page.getByRole("button",{name:"Create document",exact:true}).click();
  await page.locator("#workspace-body strong").filter({hasText:".json"}).waitFor();
  await page.locator("#workspace-close").click();
  console.log("Document browser smoke passed: JSON conversation export, DOCX download and reuse, PDF conversation export, attachment exclusion.");
  await page.locator("#saved-chats button").filter({hasText:"Read"}).first().click();
  await page.locator("#workspace-body pre").filter({hasText:"synthetic reply"}).waitFor();
  assert.ok(!(await page.locator("#workspace-body").textContent()).includes("Rigel is blue."));
  await page.locator("#workspace-close").click();
  for(const mode of ["authenticated","public"]){
   const actions=page.locator("#saved-chats");
   await actions.getByRole("button",{name:"Share",exact:true}).click();
   await page.locator("#workspace-body select").selectOption(mode);
   if(mode==="public")page.once("dialog",dialog=>dialog.accept());
   await page.getByRole("button",{name:"Create link",exact:true}).click();
   const url=await page.locator("#workspace-body input[readonly]").inputValue();
   await page.locator("#workspace-close").click();
   const viewer=await browser.newPage({viewport:{width:390,height:844}});
   try{
    await viewer.goto(url);
    if(mode==="authenticated"){
     await viewer.locator("#login-message").filter({hasText:"Sign in to open this link"}).waitFor();
     assert.equal(await viewer.locator("#workspace-dialog").isVisible(),false);
     await viewer.locator("#login-name").fill("admin");
     await viewer.locator("#login-password").fill(password);
     await viewer.locator("#submit-login").click();
    }
    await viewer.locator("#workspace-body pre").filter({hasText:"synthetic reply"}).waitFor();
    assert.equal(new URL(viewer.url()).hash,"");
    assert.equal(await viewer.locator("#workspace-body .document-export").count(),0);
    assert.equal(await viewer.locator("#workspace-body button").filter({hasText:/docx|pdf/}).count(),0);
    await viewer.locator("#workspace-body .citation-review.unknown").filter({hasText:"Unknown reference [S2]"}).waitFor();
    const sharedText=await viewer.locator("#workspace-body").textContent();
    assert.ok(!sharedText.includes("Polaris"));
    assert.ok(sharedText.includes("Managed test")&&!sharedText.includes("Rigel is blue.")&&!sharedText.includes("Sirius is bright. Station 11 has 28 sensors."));
    await actions.getByRole("button",{name:"Revoke "+mode+" link"}).click();
    await actions.getByRole("button",{name:"Revoke "+mode+" link"}).waitFor({state:"detached"});
    await viewer.goto("about:blank");
    await viewer.goto(url);
    await viewer.locator("#workspace-body h2").filter({hasText:"Link unavailable"}).waitFor();
    assert.equal(await viewer.locator("#workspace-body pre").count(),0);
   }finally{await viewer.close();}
  }
  console.log("Mobile share smoke passed for authenticated and public chat links, citation warnings, revocation and attachment exclusion.");
  await nav("chat");
  await page.setViewportSize({width:390,height:844});
  const sendFresh=async prompt=>{
   if(await page.isVisible("#chat-options"))await page.click('#chat-options [data-go="chat"]');
   await page.locator("#native-reset").click();
   await page.locator("#native-prompt").fill(prompt);
   await page.locator("#native-send").click();
   await turnsReady(2);
   return turns.at(-1).messages.at(-1).content;
  };
  await page.click('#chat .chat-links [data-go="chat-options"]');
  await page.locator("#memory-pause").click();
  await page.click('#chat-options [data-go="chat"]');
  await page.locator("#native-prompt").fill("Mi chiamo Tito");
  await page.locator("#native-send").click();await turnsReady(4);
  assert.equal(turns.at(-1).messages.at(-1).content,"Mi chiamo Tito");
  outputTokens=768;
  await sendFresh("Preferisco risposte brevi.");
  assert.equal(turns.at(-1).max_new_tokens,768);
  await page.click('#chat .chat-links [data-go="chat-options"]');
  await page.locator("#memory-list strong").filter({hasText:"risposte brevi"}).waitFor();
  assert.equal(await page.locator("#memory-list strong").count(),2);
  assert.match(await sendFresh("What time is it?"),/risposte brevi/);
  await page.click('#chat .chat-links [data-go="chat-options"]');
  const learned=page.locator("#memory-list .workspace-row").filter({hasText:"risposte brevi"});
  await learned.getByText("Edit").click();
  await page.locator("#memory-text").fill("Concise responses");
  await page.locator("#memory-save").click();
  await page.locator("#memory-list strong").filter({hasText:"Concise"}).waitFor();
  assert.match(await sendFresh("Another question"),/Concise responses/);
  await page.click('#chat .chat-links [data-go="chat-options"]');
  page.once("dialog",dialog=>dialog.accept());
  await page.locator("#memory-clear").click();
  await page.locator("#memory-status").filter({hasText:"Off · 0"}).waitFor();
  assert.equal(await sendFresh("After deletion"),"After deletion");
  assert.doesNotMatch(JSON.stringify(await page.context().storageState()),/Polaris|risposte brevi|Concise responses/);
  assert.equal(await page.locator("#web-admin").getAttribute("hidden"),"");
  assert.match(await sendFresh("Cerca notizie Galactica"),/\[Web 1\].*Galactica/);
  await page.locator(".web-evidence summary").click();
  assert.equal(await page.locator(".web-evidence a").getAttribute("href"),"http://example.org/article");
  assert.doesNotMatch(await sendFresh("Senza web, cerca notizie Galactica"),/\[Web 1\]/);
  assert.equal(await page.locator(".web-evidence").count(),0);
  await page.locator("#native-reset").click();
  await page.locator("#native-prompt").fill("Meteo oggi a Borgoverde");
  await page.locator("#native-send").click();
  await page.locator(".web-options").getByRole("button",{name:/Rivabella/}).click();
  await turnsReady(2);
  assert.match(turns.at(-1).messages.at(-1).content,/Rivabella/);
  assert.doesNotMatch(turns.at(-1).messages.at(-1).content,/Altrove/);
  console.log("Ordered search, mobile location clarification, source controls and local opt-out passed.");
  console.log("Personal memory smoke passed across new chats, pause, edit, deletion, RAG and mobile sharing.");
  assert.ok(!JSON.stringify(await page.context().storageState()).includes(password));
  await page.click("#native-reset");
  for(const name of ["Qwen3-4B-Q4_K_M","Qwen4-35B-A3B-Q4_K_M"]){
    await page.selectOption("#chat-engine",name);
    await page.click('#chat .chat-links [data-go="chat-options"]');
    await page.selectOption("#chat-device","draft:hip:gfx1151:0");
    await page.click('#chat-options [data-go="chat"]');
    await page.fill("#native-prompt","Check the proposed tokens");
    const countBeforeDraft=turns.length;
    page.once("dialog", d=>d.dismiss());
    await page.click("#native-send");
    assert.equal(turns.length,countBeforeDraft);
    page.once("dialog", d=>{assert.ok(d.message().includes(name));return d.accept();});
    await page.click("#native-send");
    await page.locator("#native-history small").filter({hasText:"2 of 3 proposed tokens accepted"}).waitFor();
    await turnsReady(2);
    assert.equal(turns.length,countBeforeDraft+1);
    assert.equal(turns.at(-1).profile.model,name);
    await page.click("#native-reset");
  }
  for(const mode of ["cpucontext","context","prefetch"]){
    await page.selectOption("#chat-engine","Qwen3-4B-Q4_K_M");
    await page.click('#chat .chat-links [data-go="chat-options"]');
    await page.selectOption("#chat-device",mode+":hip:gfx1151:0");
    await page.click('#chat-options [data-go="chat"]');
    await page.fill("#native-prompt","Summarize constraints");
    if(mode!=="cpucontext")page.once("dialog", d=>d.accept());
    await page.click("#native-send");
    await turnsReady(2);
    if(mode==="cpucontext"){
      const card=page.locator("#native-history details").filter({hasText:"Local CPU context"});
      await card.locator("summary").click();
      assert.equal(await card.locator("p").innerText(),"Summarize constraints");
      assert.doesNotMatch(await card.innerText(),/never display this|NPU/);
    }else if(mode==="context"){
      const card=page.locator("#native-history details").filter({hasText:"Local NPU context"});
      await card.locator("summary").click();
      assert.equal(await card.locator("p").innerText(),"Summarize constraints");
      assert.doesNotMatch(await card.innerText(),/never display this/);
      await page.fill("#native-prompt","Summarize again");
      page.once("dialog", d=>d.accept());
      await page.click("#native-send");
      await turnsReady(4);
      const next=card.last();
      await next.locator("summary").click();
      const vote=next.getByRole("button",{name:"Relevant",exact:true});
      await vote.click();
      assert.equal(await vote.getAttribute("aria-pressed"),"true");
      assert.doesNotMatch(await next.innerText(),/never display this/);
    }else await page.locator("#native-history small").filter({hasText:"One GPU generation"}).waitFor();
    await page.click("#native-reset");
  }
  await page.selectOption("#chat-engine","ollama/test");
  await page.selectOption("#reply-length","128");
  const sample=Buffer.alloc(140000,1);
  await page.locator("#message-file").setInputFiles({name:"sample.png",mimeType:"image/png",buffer:sample});
  await page.locator("#media-chip").waitFor();
  page.once("dialog", dialog=>dialog.accept());
  await page.click("#native-send");
  await turnsReady(2);
  assert.ok(turns.at(-1).media?.data===sample.toString("base64"));
  assert.equal(turns.at(-1).max_new_tokens,128);
  assert.equal(await page.isVisible("#media-chip"),false);
  console.log("Mobile image transfer, live server budget refresh and local length override passed.");
  // Synthetic PCM and a mock audio-capable endpoint exercise transport only.
  const pcm=Buffer.alloc(32000);
  pcm.writeInt16LE(-32768,8000);pcm.writeInt16LE(32767,23998);
  markPulse(pcm);
  const wav=Buffer.from(waveBytes({rate:8000,channels:1,samples:new DataView(pcm.buffer,pcm.byteOffset,pcm.length)}));
  const wavInput={name:"field.wav",mimeType:"audio/wav",buffer:wav};
  const clip=page.locator(".audio-clip");
  const clipButton=name=>clip.getByRole("button",{name,exact:true});
  async function exportClip(label){
   const event=page.waitForEvent("download");
   await clipButton(label).click();
   const file=await event;
   assert.equal(await file.failure(),null);
   return readFileSync(await file.path());
  }
  await page.click("#native-reset");
  await page.setViewportSize({width:1440,height:1000});
  await nav("library");
  await page.locator("#clip-open").setInputFiles(wavInput);
  await clipButton("Attach WAV to chat").click();
  await page.locator("#clip-status").filter({hasText:"Select an available audio model"}).waitFor();
  await page.click("#workspace-close");
  await page.locator("#library-upload").setInputFiles(wavInput);
  await page.locator("#library-files .workspace-row").filter({hasText:"field.wav"}).getByText("Edit clip").click();
  await page.setViewportSize({width:390,height:844});
  await page.locator("#clip-start").fill("500");
  await page.locator("#clip-end").fill("1500");
  await page.locator("#clip-import").setInputFiles({name:"field.srt",mimeType:"application/x-subrip",
   buffer:Buffer.from("1\n00:00:00,000 --> 00:00:00,550\nIntro\n\n2\n00:00:00,550 --> 00:00:02,000\nEnd\n")});
  await waitUntil(async()=>await page.locator("#clip-cues").inputValue()==="0 550 Intro\n550 2000 End","subtitle import");
  assert.match(await page.locator("#clip-details").textContent(),/8000 frames.*2 captions.*2 full-scale samples/s);
  const clipped=await exportClip("Download WAV");
  assert.deepEqual(clipped.subarray(44),pcm.subarray(8000,24000));
  const png=await exportClip("Download PNG");
  assert.equal(png.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
  assert.equal(png.readUInt32BE(16),960);assert.equal(png.readUInt32BE(20),540);
  assert.match(String(await exportClip("Download VTT")),/^WEBVTT\n\n1\n00:00:00.000 --> 00:00:00.050/);
  assert.match(String(await exportClip("Download SRT")),/00:00:00,050 --> 00:00:01,000/);
  await clipButton("Play").click();
  await clipButton("Stop").click();
  await page.locator("#clip-status").filter({hasText:"Stopped."}).waitFor();
  const recording=await exportClip("Record WebM");
  assert.equal(recording.subarray(0,4).toString("hex"),"1a45dfa3");
  assert.ok(recording.includes("V_VP8")&&recording.includes("A_OPUS"));
  const player=clip.locator("video");
  await player.waitFor();
  await waitUntil(async()=>player.evaluate(el=>el.readyState>=1&&el.videoWidth===960&&el.videoHeight===540&&el.paused),"local WebM metadata");
  assert.match(await player.getAttribute("src"),/^blob:/);
  await player.scrollIntoViewIfNeeded();
  await verifyRecording(player,recording);
  await page.locator("#clip-end").fill("1450");
  assert.equal(await player.count(),0);
  await page.locator("#clip-end").fill("1500");
  // Distinct halves establish measured luma and independently decoded output colors.
  const sourcePNG=await page.evaluate(()=>{
   const image=document.createElement("canvas");image.width=32;image.height=16;
   const ctx=image.getContext("2d");
   ctx.fillStyle="black";ctx.fillRect(0,0,16,16);
   ctx.fillStyle="white";ctx.fillRect(16,0,16,16);
   return image.toDataURL("image/png").split(",")[1];
  });
  const imageInput=page.locator("#clip-cover"),coverInfo=page.locator("#clip-cover-info");
  await imageInput.setInputFiles({name:"cover.png",mimeType:"image/png",buffer:Buffer.from(sourcePNG,"base64")});
  await coverInfo.filter({hasText:"%"}).waitFor();
  const luma=Number(/([\d.]+)%/.exec(await coverInfo.textContent())[1]);
  assert.ok(Math.abs(luma-50)<1,"Unexpected luma after browser resampling");
  const coverPNG=await exportClip("Download PNG");
  await exportClip("Record WebM");
  await player.evaluate(async el=>{el.muted=true;await el.play();});
  await waitUntil(async()=>player.evaluate(el=>el.readyState>=2&&el.currentTime>.15),"cover video decoded");
  const samples=await player.evaluate(async(video,png)=>{
   const image=await createImageBitmap(new Blob([Uint8Array.from(atob(png),c=>c.charCodeAt(0))],{type:"image/png"}));
   video.pause();
   const ctx=document.createElement("canvas").getContext("2d",{willReadFrequently:true});
   const read=(media,x)=>{
    ctx.drawImage(media,x,200,1,1,0,0,1,1);
    return Array.from(ctx.getImageData(0,0,1,1).data.slice(0,3));
   };
   try{return [image,video].map(m=>[read(m,64),read(m,220)]);}
   finally{image.close();}
  },coverPNG.toString("base64"));
  console.log("Duotone crop · "+luma+"% luma · PNG and decoded VP8 RGB",JSON.stringify(samples));
  assert.deepEqual(samples[0],[[16,34,61],[108,231,209]]);
  // Allow the lossy VP8 YUV conversion to move a channel by under 10% of full scale.
  for(let i=0;i<2;i++)assert.ok(samples[1][i].every((v,c)=>Math.abs(v-samples[0][i][c])<=24));
  await clipButton("Remove cover").click();
  assert.equal(await player.count(),0);
  await imageInput.setInputFiles({name:"broken.png",mimeType:"image/png",buffer:Buffer.from("broken")});
  await coverInfo.filter({hasText:"Invalid or unsupported PNG"}).waitFor();
  await clipButton("Attach captions to chat").click();
  await page.locator("#attached-name").filter({hasText:"field-clip.vtt"}).waitFor();
  await page.click("#detach");
  await page.selectOption("#chat-engine","openai/audio-fixture");
  await page.setViewportSize({width:1440,height:1000});
  await nav("library");
  await page.locator("#library-files .workspace-row").filter({hasText:"field.wav"}).getByText("Edit clip").click();
  await page.locator("#clip-start").fill("500");
  await page.locator("#clip-end").fill("1500");
  const beforeAudio=turns.length;
  await clipButton("Attach WAV to chat").click();
  await page.locator("#media-chip").waitFor();
  page.once("dialog", dialog=>dialog.dismiss());
  await page.click("#native-send");
  assert.equal(turns.length,beforeAudio);
  page.once("dialog", dialog=>dialog.accept());
  await page.click("#native-send");await turnsReady(2);
  assert.equal(turns.at(-1).media.mime,"audio/wav");
  assert.equal(turns.at(-1).media.data,clipped.toString("base64"));
  assert.equal(await page.isVisible("#media-chip"),false);
  console.log("Local and Library PCM, WAV, PNG, SRT, WebVTT, VP8/Opus WebM, cancellation and scoped audio chat passed.");
  if(speechPython){
   const source=speech("--fixture");
   const samples=new DataView(source.buffer,source.byteOffset,source.length);
   const buffer=Buffer.from(waveBytes({rate:16000,channels:1,samples}));
   await page.click("#native-reset");
   await page.selectOption("#chat-engine","openai/audio-fixture");
   await nav("library");
   await page.locator("#library-upload").setInputFiles({name:"speech.wav",mimeType:"audio/wav",buffer});
   await page.locator("#library-files .workspace-row").filter({hasText:"speech.wav"}).getByText("Edit clip").click();
   await page.locator("#clip-start").fill("250");
   await page.locator("#clip-end").fill("2650");
   const before=turns.length;
   speechTrial=true;
   await clipButton("Attach WAV to chat").click();
   await page.locator("#media-chip").waitFor();
   await page.locator("#native-prompt").fill("Transcribe the audio.");
   page.once("dialog", dialog=>dialog.dismiss());
   await page.click("#native-send");
   assert.equal(turns.length,before);
   page.once("dialog", dialog=>dialog.accept());
   await page.click("#native-send");await turnsReady(2);
   speechTrial=false;
   assert.equal(turns.length,before+1);
   assert.equal(await page.locator(".native-turn").last().locator("p").first().textContent(),"go forward ten meters");
   console.log("PocketSphinx 5.1.1 CPU recognized all four words of the approved private 38,400-frame WAV. One send after consent.");
  }
  console.log("Account browser smoke passed: provision, approve, group grant, sign out, user-only controls, inactive and active retrieval.");
 }finally{await close(managed);}
 assert.deepEqual(errors,[]);
 console.log("Studio browser smoke passed: synthetic streamed turns, cancellation and reuse, persistent retrieval and explicit RAG source selection, escaped rendering, session reset and no persisted credential/history.");
}finally{if(browser)await browser.close();await close(control);await close(fixture);await close(upstream);await rm(root,{recursive:true,force:true});}
