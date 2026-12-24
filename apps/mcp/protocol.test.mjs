// SPDX-License-Identifier: EUPL-1.2
import {randomBytes} from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {createSession} from "./protocol.mjs";
const req=(method,params={},id=1)=>({jsonrpc:"2.0",id,method,params});
const init=req("initialize",{protocolVersion:"2025-11-25",capabilities:{},clientInfo:{name:"test",version:"1"}});
const notification={jsonrpc:"2.0",method:"notifications/initialized"};
test("handshake and read-only tool discovery",()=>{
  const d=createSession();
  assert.equal(d(req("tools/list")).error.code,-32000);
  assert.equal(d(init).result.protocolVersion,"2025-11-25");
  assert.equal(d(notification),null);
  const ts=d(req("tools/list")).result.tools;
  assert.equal(ts.length,3);assert.ok(ts.every(t=>t.annotations.readOnlyHint));
  assert.equal(d(req("tools/call",{name:"shell",arguments:{}})).error.code,-32602);
});
test("bounded search and export",()=>{
  const d=createSession();d(init);d(notification);
  const call=(name,args)=>d(req("tools/call",{name,arguments:args})).result;
  const r=call("strato_search_text",{query:"retrieval",sources:[{name:"notes",text:"retrieval and inference"}]});
  assert.equal(JSON.parse(r.content[0].text)[0].source,"notes");
  assert.equal(call("strato_export_text",{title:"Test",text:"Hello",format:"txt"}).isError,undefined);
  assert.equal(call("strato_export_text",{title:"Test",text:"Hello",format:"exe"}).isError,true);
  assert.equal(call("strato_search_text",{query:"q",sources:[{name:"bad",text:"a".repeat(262145)}]}).isError,true);
});
test("actual stdio JSON-RPC framing",()=>{
  const p=spawnSync(process.execPath,[new URL("./server.mjs",import.meta.url).pathname],{env:{...process.env,STRATO_MCP:"1"},input:[init,notification,req("tools/list",{},2)].map(x=>JSON.stringify(x)).join("\n")+"\n",encoding:"utf8",timeout:5000});
  assert.equal(p.status,0,p.stderr);
  const messages=p.stdout.trim().split("\n").map(JSON.parse);
  assert.equal(messages.length,2);assert.equal(messages[1].id,2);assert.equal(messages[1].result.tools.length,3);
});
test("managed counts bind exact integer spans to unique approved lines",async()=>{
  const reader=randomBytes(32).toString("hex");
  const digest="e".repeat(64),pattern={prefix:"🔭 Aster keeps",suffix:"snapshots."};
  let calls=0;
  let records=[];
  const d=createSession(async()=>{},async(credential,queries)=>{
    assert.ok(credential===reader,"Unexpected reader credential");calls++;
    assert.deepEqual(queries,records.map(()=>"🔭 Aster keeps snapshots."));
    return {mode:"literal-lines-v1",generated_tokens:0,results:records};
  });
  d(init);d(notification);
  const tool="strato_read_counts";
  const call=async patterns=>(await d(req("tools/call",{name:tool,arguments:{patterns}}),reader)).result;
  const hit=raw=>{
    const text=pattern.prefix+" "+raw+" "+pattern.suffix;
    return {status:"unique",text,source_id:"B",sha256:digest,original_sha256:digest,
            start:6,end:6+Array.from(text).length,offset_unit:"unicode-code-points"};
  };
  records=[hit("43"),hit("0"),hit("9007199254740991")];
  const r=await call(records.map(()=>({...pattern,sha256:digest})));
  assert.equal(calls,1);
  assert.deepEqual(r.structuredContent,JSON.parse(r.content[0].text));
  assert.equal(r.structuredContent.generated_tokens,0);
  assert.deepEqual(r.structuredContent.results.map(h=>h.value.count),[43,0,Number.MAX_SAFE_INTEGER]);
  const h=r.structuredContent.results[0];
  assert.equal(h.value.source,"B");
  assert.equal(h.evidence.start,20);assert.equal(h.evidence.end,22);
  assert.equal(r.content[0].text.includes("Aster"),false);
  records=["-43","+43"," 43","43 ","4.3","43e2","43\n","9007199254740992","043","4 3","４３","43 or 8"].map(hit);
  assert.ok((await call(records.map(()=>pattern))).structuredContent.results.every(
      v=>v.status==="mismatch"&&!Object.hasOwn(v,"value")));
  records=[hit("43"),{status:"missing"},{status:"ambiguous"},{status:"too_long"}];
  assert.deepEqual((await call(records.map(()=>({...pattern,sha256:"a".repeat(64)})))).structuredContent.results,
      ["stale","missing","ambiguous","too_long"].map(status=>({status})));
  records=[{...hit("42"),end:200}];
  assert.equal((await call([pattern])).isError,true);
  const before=calls;
  for(const p of [[],Array(17).fill(pattern),[{...pattern,prefix:"x\ny"}],[{...pattern,suffix:".*"}],
                   [{...pattern,sha256:"bad"}],[{...pattern,id:42}],[null]]){
    assert.equal((await call(p)).isError,true);
  }
  assert.equal(calls,before);
  const local=createSession();local(init);local(notification);
  assert.equal(local(req("tools/call",{name:tool,arguments:{patterns:[pattern]}})).error.code,-32602);
});
