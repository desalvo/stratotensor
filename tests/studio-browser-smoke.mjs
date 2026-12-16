// SPDX-License-Identifier: EUPL-1.2
// Optional interactive browser smoke: uses a synthetic upstream, never claimed as model output.
import {createServer} from "node:http";
import assert from "node:assert/strict";
import {createControlServer} from "../apps/control/server.mjs";
const {chromium}=await import(process.env.STRATO_PLAYWRIGHT_MODULE||"playwright");
const upstreamToken="a".repeat(64),clientToken="b".repeat(64);
const turns=[];
const upstream=createServer(async(req,res)=>{
 assert.equal(req.headers.authorization,"Bearer "+upstreamToken);
 res.setHeader("Content-Type","application/json");
 if(req.url==="/health")return res.end(JSON.stringify({ready:true,mode:"resident-reference"}));
 let body="";for await(const chunk of req)body+=chunk;
 turns.push(JSON.parse(body));
 res.end(JSON.stringify({resident:true,classification:"unqualified-resident-reference",text:"<strong>synthetic reply</strong>",finish_reason:"length",tokens:[5,9],prompt_tokens:12,prefill_and_generate_seconds:.25,prompt_format:"smollm-chatml"}));
});
const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});
const upstreamPort=await listen(upstream),probe=createServer(),port=await listen(probe);await close(probe);
const control=createControlServer({port,studio:true,inference:{port:upstreamPort,token:upstreamToken,clientToken}});
await new Promise(r=>control.listen(port,"127.0.0.1",r));
let browser;
try{
 browser=await chromium.launch({executablePath:process.env.STRATO_CHROME||"/usr/bin/chromium",headless:true,args:["--no-sandbox","--disable-dev-shm-usage"]});
 const page=await browser.newPage({viewport:{width:1440,height:1000}});
 const errors=[];page.on("pageerror",error=>errors.push(error.message));
 page.on("console",message=>{if(message.type()==="error")console.error("Browser console:",message.text());});
 page.on("response",response=>{if(response.status()>=400)console.error("Browser HTTP:",response.status(),new URL(response.url()).pathname);});
 await page.goto("http://127.0.0.1:"+port+"/web/");
 await page.locator('#nav [data-page="chat"]').click();
 await page.locator("#resident-chat").waitFor({state:"visible"});
 assert.equal(await page.locator("#native-send").isDisabled(),true);
 await page.locator("#native-credential").fill(clientToken);
 await page.locator("#native-connect").click();
 await page.waitForFunction(()=>!document.getElementById("native-send").disabled);
 await page.locator("#native-prompt").fill("First question");
 await page.locator("#native-send").click();
 await page.waitForFunction(()=>document.querySelectorAll(".native-turn").length===2);
 assert.equal(await page.locator("#native-history strong").count(),2);
 assert.equal(await page.locator("#native-history").textContent(),"YouFirst questionAssistant<strong>synthetic reply</strong>");
 await page.locator("#native-prompt").fill("Second question");
 await page.locator("#native-send").click();
 await page.waitForFunction(()=>document.querySelectorAll(".native-turn").length===4);
 assert.equal(turns.length,2);
 assert.deepEqual(turns[1].messages.map(m=>m.role),["system","user","assistant","user"]);
 assert.equal(turns[1].messages[2].content,"<strong>synthetic reply</strong>");
 assert.equal(await page.locator("#native-credential").inputValue(),"");
 const storage=await page.evaluate(()=>JSON.stringify(localStorage));
 assert.ok(!storage.includes(clientToken)&&!storage.includes("First question"));
 if(process.env.STRATO_SMOKE_SCREENSHOT)await page.screenshot({path:process.env.STRATO_SMOKE_SCREENSHOT});
 await page.locator("#native-reset").click();assert.equal(await page.locator(".native-turn").count(),0);
 await page.locator("#native-disconnect").click();assert.equal(await page.locator("#native-send").isDisabled(),true);
 assert.deepEqual(errors,[]);
 console.log("Studio browser smoke passed: 2 synthetic turns, escaped rendering, session reset and no persisted credential/history.");
}finally{if(browser)await browser.close();await close(control);await close(upstream);}
