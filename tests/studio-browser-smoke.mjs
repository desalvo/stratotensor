// SPDX-License-Identifier: EUPL-1.2
// Optional interactive browser smoke: uses a synthetic upstream, never claimed as model output.
import {createServer} from "node:http";
import assert from "node:assert/strict";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createControlServer} from "../apps/control/server.mjs";
const {chromium}=await import(process.env.STRATO_PLAYWRIGHT_MODULE||"playwright");
const upstreamToken="a".repeat(64),clientToken="b".repeat(64),knowledgeToken="c".repeat(64);
const turns=[];
let active=null,stop;
const upstream=createServer(async(req,res)=>{
 assert.equal(req.headers.authorization,"Bearer "+upstreamToken);
 if(req.url==="/health"){res.setHeader("Content-Type","application/json");return res.end(JSON.stringify({ready:true,mode:"resident-reference"}));}
 let body="";for await(const chunk of req)body+=chunk;
 const data=JSON.parse(body);
 if(req.url==="/v1/cancel"){
  assert.equal(data.request_id,active);res.writeHead(202,{"Content-Type":"application/json"});res.end('{"accepted":true}');stop();return;
 }
 assert.equal(req.url,"/v1/stream");
 turns.push(data);active=data.request_id;
 res.writeHead(200,{"Content-Type":"application/x-ndjson"});
 const emit=x=>res.write(JSON.stringify(x)+"\n");
 emit({type:"start",request_id:active});
 emit({type:"token",token_id:5,generated_tokens:1,text:"<strong>"});
 if(turns.length===3){
  await new Promise(r=>stop=r);active=null;
  res.end(JSON.stringify({type:"done",finish_reason:"cancelled",generated_tokens:1,native_generated_tokens:1,prompt_tokens:12,seconds:.25})+"\n");return;
 }
 emit({type:"token",token_id:9,generated_tokens:2,text:"<strong>synthetic reply</strong>"});
 active=null;res.end(JSON.stringify({type:"done",finish_reason:"eos",generated_tokens:2,native_generated_tokens:2,prompt_tokens:12,seconds:.25})+"\n");
});
const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});
const upstreamPort=await listen(upstream),probe=createServer(),port=await listen(probe);await close(probe);
const root=await mkdtemp(join(tmpdir(),"strato-browser-"));
const control=createControlServer({port,studio:true,inference:{port:upstreamPort,token:upstreamToken,clientToken},knowledge:{store:join(root,"store"),token:knowledgeToken,webHosts:"example.org",python:process.env.STRATO_TEST_PYTHON||"/usr/bin/python3"}});
await new Promise(r=>control.listen(port,"127.0.0.1",r));
let browser;
try{
 browser=await chromium.launch({executablePath:process.env.STRATO_CHROME||"/usr/bin/chromium",headless:true,args:["--no-sandbox","--disable-dev-shm-usage"]});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 // Poll from Node using locator APIs; no page-world eval or CSP relaxation.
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
 assert.equal(await page.locator("#native-credential").inputValue(),"");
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
 await page.locator("#index-web-ingest").waitFor({state:"visible"});
 await page.locator("#index-web-id").fill("blocked-url");
 await page.locator("#index-web-label").fill("Blocked");
 await page.locator("#index-web-url").fill("http://127.0.0.1/");
 await page.locator("#index-web-save").click();
 await waitUntil(async()=>(await page.locator("#index-status").textContent()).includes("Knowledge request rejected"),"forbidden web target rejected");
 await page.locator('#nav [data-page="chat"]').click();
 await page.locator("#native-rag-query").fill("Galactica");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").waitFor({state:"visible"});
 await waitUntil(()=>page.locator("#native-rag-results input").isEnabled(),"excerpt selectable");
 await page.locator("#native-rag-results input").check();
 await page.locator("#native-prompt").fill("Use my notes");
 await page.locator("#native-send").click();
 await turnsReady(8);
 assert.ok(turns[4].messages.at(-1).content.includes("[S1]"));
 assert.ok(turns[4].messages.at(-1).content.includes("Galactica"));
 assert.equal(await page.locator("#native-history details").count(),1);
 assert.equal(await page.locator("#native-history script").count(),0);
 await page.locator("#native-prompt").fill("Next question");
 await page.locator("#native-send").click();
 await turnsReady(10);
 assert.ok(!JSON.stringify(turns[5]).includes("Galactica")); // no implicit reuse
 assert.ok(JSON.stringify(turns[5]).includes("Use my notes"));
 await page.locator('#nav [data-page="knowledge"]').click();
 await page.locator("#index-disconnect").click();
 assert.equal(await page.locator("#index-sources").textContent(),"");
 await page.locator('#nav [data-page="chat"]').click();
 const storage=JSON.stringify(await page.context().storageState());
 assert.ok(!storage.includes(clientToken)&&!storage.includes(knowledgeToken)&&!storage.includes("First question")&&!storage.includes("Galactica"));
 if(process.env.STRATO_SMOKE_SCREENSHOT)await page.screenshot({path:process.env.STRATO_SMOKE_SCREENSHOT});
 await page.locator("#native-reset").click();assert.equal(await page.locator(".native-turn").count(),0);
 await page.locator("#native-disconnect").click();assert.equal(await page.locator("#native-send").isDisabled(),true);
 assert.deepEqual(errors,[]);
 console.log("Studio browser smoke passed: synthetic streamed turns, cancellation and reuse, persistent retrieval and explicit RAG source selection, escaped rendering, session reset and no persisted credential/history.");
}finally{if(browser)await browser.close();await close(control);await close(upstream);await rm(root,{recursive:true,force:true});}
