// SPDX-License-Identifier: EUPL-1.2
import {randomBytes} from "node:crypto";
import test from "node:test";
import assert from "node:assert/strict";
import {attachmentInfo,planRequest,sourceUrl,mcpDraft,chunkText,searchText} from "./workflows.mjs";
test("capability routing and required reference",()=>{
  const image=attachmentInfo({name:"photo.png",size:500});
  assert.equal(planRequest("animate","mp4","Animate this",[image]).requiredCapability,"image-to-video");
  assert.throws(()=>planRequest("animate","mp4","Animate this"));
  assert.throws(()=>planRequest("image","docx","Generate"));
  assert.throws(()=>planRequest("constructor","txt","Generate"));
  assert.throws(()=>attachmentInfo({name:"../x.png",size:1}));
  assert.throws(()=>attachmentInfo({name:"payload.exe",size:1}));
});
test("URL and MCP drafts do not enable execution",()=>{
  assert.equal(sourceUrl("https://example.org/a#section"),"https://example.org/a");
  assert.throws(()=>sourceUrl("file:///etc/passwd"));
  assert.throws(()=>sourceUrl("https://fixture:"+randomBytes(16).toString("hex")+"@example.org/"));
  assert.equal(mcpDraft("Research","https://example.org/mcp").enabled,false);
  assert.throws(()=>mcpDraft("x","http://example.org/mcp"));
  assert.throws(()=>mcpDraft("x","https://example.org/mcp?token="+randomBytes(32).toString("hex")));
});
test("local lexical source citations",()=>{
  const results=searchText([{kind:"text",name:"notes",text:"RAG uses retrieval and citations."},{kind:"url",name:"example",text:"RAG"}],"retrieval citations");
  assert.equal(results.length,1);assert.equal(results[0].source,"notes");assert.equal(results[0].score,2);
  assert.equal(chunkText("a".repeat(1801)).length,3);
  assert.throws(()=>chunkText("a".repeat(262145)));
});
