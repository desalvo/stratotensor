// SPDX-License-Identifier: EUPL-1.2
// Optional interactive browser smoke: uses a synthetic upstream, never claimed as model output.
import {execFileSync} from "node:child_process";
import {createServer} from "node:http";
import assert from "node:assert/strict";
import {mkdtemp,rm,writeFile} from "node:fs/promises";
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
 const badCitation=data.messages?.at(-1)?.content?.includes("Sirius is bright");
 emit({type:"token",token_id:9,generated_tokens:2,text:"<strong>synthetic reply</strong>"+(badCitation?" [S2]":"")});
 active=null;res.end(JSON.stringify({type:"done",finish_reason:"eos",generated_tokens:2,native_generated_tokens:2,prompt_tokens:12,seconds:.25})+"\n");
});
const listen=server=>new Promise(r=>server.listen(0,"127.0.0.1",()=>r(server.address().port)));
const close=server=>new Promise(r=>{server.closeAllConnections();server.close(r);});
const upstreamPort=await listen(upstream),probe=createServer(),port=await listen(probe);await close(probe);
const root=await mkdtemp(join(tmpdir(),"strato-browser-"));
// Only this temporary test process substitutes the HTTP connection. Keep
// URL policy, response parsing, SQLite, authenticated bridge and UI real.
let article="Original";
const fixture=createServer((req,res)=>{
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
 await page.locator('#nav [data-page="chat"]').click();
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
 await page.locator("#native-prompt").fill("Use my notes");
 await page.locator("#native-send").click();
 await turnsReady(8);
 assert.ok(turns[4].messages.at(-1).content.includes("[S1]"));
 assert.ok(turns[4].messages.at(-1).content.includes("Galactica"));
 assert.ok(!JSON.stringify(turns[4]).includes("Revised"));
 assert.ok(turns[4].messages.at(-1).content.includes("literal excerpt"));
 assert.equal(await page.locator("#native-history details").count(),1);
 assert.equal(await page.locator("#native-history script").count(),0);
 await page.locator("#native-rag-source").selectOption("web-1");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").check();
 await page.locator("#native-prompt").fill("Use my page");
 await page.locator("#native-send").click();
 await turnsReady(10);
 assert.ok(turns[5].messages.at(-1).content.includes("Galactica Revised"));
 assert.ok(!JSON.stringify(turns[5]).includes("literal excerpt"));
 assert.match(await page.locator("#native-history details").last().textContent(),/example\.org\/article/);
 await page.locator("#native-rag-query").fill("Torino");
 await page.locator("#native-rag-source").selectOption("survey");
 await page.locator("#native-rag-search").click();
 await page.locator("#native-rag-results input").check();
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
 const accountStore=join(root,"accounts");
 const password="studio-fixture-access";
 execFileSync(process.execPath,["apps/control/cli.mjs","account","bootstrap","admin"],{input:password+"\n",env:{STRATO_KNOWLEDGE_STORE:accountStore}});
 const probe2=createServer(),accountPort=await listen(probe2);await close(probe2);
 const managed=createControlServer({port:accountPort,studio:true,knowledge:{store:accountStore,accounts:true},
   inference:{port:upstreamPort,token:upstreamToken}});
 await new Promise(r=>managed.listen(accountPort,"127.0.0.1",r));
 try{
  await page.goto("http://127.0.0.1:"+accountPort+"/web/");
  const login=async name=>{
   await page.locator("#account-login input[name=name]").fill(name);
   await page.locator("#account-login input[name=password]").fill(password);
   await page.locator("#submit-login").click();
   await waitUntil(async()=> (await page.locator("#account-status").textContent()).startsWith("Signed in"),"managed login");
  };
  const nav=id=>page.locator('#nav [data-page="'+id+'"]').click();
  await page.locator("#account-login[data-ready]").waitFor();
  await page.locator("#login-language").selectOption("it");
  assert.equal(await page.locator("#login-title").textContent(),"Accedi a Studio");
  assert.equal(await page.locator(".shell").isVisible(),false);
  assert.equal(await page.locator("#privacy-link").getAttribute("href"),"policies.html#privacy-it");
  await page.locator("#toggle-otp").click();
  assert.equal(await page.locator("#login-otp").isEnabled(),true);
  await page.locator("#toggle-otp").click();
  await page.setViewportSize({width:390,height:844});
  await page.locator("#login-language").selectOption("en");
  assert.equal(await page.locator("#login-title").textContent(),"Sign in to Studio");
  assert.ok(await page.locator("#submit-login").isVisible());
  await page.setViewportSize({width:1440,height:1000});
  await login("admin");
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
  await nav("plugins");
  await page.locator("#enable-documents").click();
  await page.locator("#enable-documents").filter({hasText:"Disable"}).waitFor();
  assert.equal(await page.locator('#nav [data-page="knowledge"]').isVisible(),false);
  await page.locator("#enable-rag").click();
  await page.locator("#enable-rag").filter({hasText:"Disable"}).waitFor();
  await page.locator('#nav [data-page="knowledge"]').waitFor({state:"visible"});
  await nav("knowledge");
  await page.locator("#index-id").fill("managed-doc");
  await page.locator("#index-label").fill("Shared article");
  await page.locator("#index-text").fill("Sirius is bright");
  await page.locator("#index-save").click();
  await page.getByRole("button",{name:"Share",exact:true}).click();
  await page.locator("#share-source select").selectOption("selected");
  await page.locator('#share-source input[value="team"]').check();
  await page.getByRole("button",{name:"Save visibility"}).click();
  await waitUntil(async()=> (await page.locator("#index-status").textContent())==="Visibility saved.","share");
  await nav("accounts");
  await page.getByRole("button",{name:"Sign out"}).click();
  await page.locator("#account-login[data-ready]").waitFor();
  await login("reader");
  assert.equal(await page.locator("#directory").count(),0);
  await nav("knowledge");
  assert.equal(await page.locator("#index-sources button").count(),0);
  await nav("chat");
  const source=page.locator('#rag-documents input[value="managed-doc"]');
  assert.equal(await source.isChecked(),false);
  await page.locator("#native-rag-query").fill("Sirius");
  await page.locator("#native-rag-search").click();
  await waitUntil(async()=> (await page.locator("#native-rag-status").textContent())==="No matching excerpts.","default off");
  await source.check();await page.locator("#rag-apply").click();
  await waitUntil(async()=> (await page.locator("#rag-feedback").textContent())==="Personal RAG selection saved.","activation");
  await page.locator("#native-rag-search").click();
  await page.locator("#native-rag-results input").waitFor();
  assert.equal(await page.locator("#native-rag-results p").textContent(),"Sirius is bright");
  const method=page.locator("#native-rag-mode");
  assert.equal(await method.inputValue(),"keyword");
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
  await nav("library");
  await page.locator("#library-usage").filter({hasText:"1 GB"}).waitFor();
  await page.locator("#library-upload").setInputFiles({name:"notes.txt",mimeType:"text/plain",buffer:Buffer.from("Rigel is blue.")});
  await page.getByRole("button",{name:"Use in chat"}).click();
  await page.locator("#workspace-dialog button").filter({hasText:"Attach"}).click();
  await page.locator("#native-prompt").fill("Managed test");
  await page.locator("#native-send").click();
  await page.locator("#native-history button").filter({hasText:"Save to Library"}).click();
  await page.locator("#native-history small").filter({hasText:"Saved"}).waitFor();
  assert.ok(turns.at(-1).messages.at(-1).content.includes("Rigel is blue."));
  assert.ok(turns.at(-1).messages.at(-1).content.includes("[S1] " + JSON.stringify("Sirius is bright")));
  await page.locator("#native-history .citation-review.unknown").filter({hasText:"Unknown reference [S2]"}).waitFor();
  assert.ok(!turns.at(-1).messages.at(-1).content.includes("[S2]"));
  console.log("Managed RAG smoke passed: semantic Italian query, hybrid match and explicit context with Library attachment.");
  await page.getByRole("button",{name:"Export reply",exact:true}).click();
  await page.locator("#export-title").fill("Test report");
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
  console.log("Document browser smoke passed: DOCX download and reuse, PDF conversation export, attachment exclusion.");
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
    assert.ok(sharedText.includes("Managed test")&&!sharedText.includes("Rigel is blue.")&&!sharedText.includes("Sirius is bright"));
    await actions.getByRole("button",{name:"Revoke "+mode+" link"}).click();
    await actions.getByRole("button",{name:"Revoke "+mode+" link"}).waitFor({state:"detached"});
    await viewer.goto("about:blank");
    await viewer.goto(url);
    await viewer.locator("#workspace-body h2").filter({hasText:"Link unavailable"}).waitFor();
    assert.equal(await viewer.locator("#workspace-body pre").count(),0);
   }finally{await viewer.close();}
  }
  console.log("Mobile share smoke passed for authenticated and public chat links, citation warnings, revocation and attachment exclusion.");
  assert.ok(!JSON.stringify(await page.context().storageState()).includes(password));
  console.log("Account browser smoke passed: provision, approve, group grant, sign out, user-only controls, inactive and active retrieval.");
 }finally{await close(managed);}
 assert.deepEqual(errors,[]);
 console.log("Studio browser smoke passed: synthetic streamed turns, cancellation and reuse, persistent retrieval and explicit RAG source selection, escaped rendering, session reset and no persisted credential/history.");
}finally{if(browser)await browser.close();await close(control);await close(fixture);await close(upstream);await rm(root,{recursive:true,force:true});}
