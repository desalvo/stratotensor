// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {exportText} from "./artifact-export.mjs";
test("export plain document formats",()=>{
  assert.equal(exportText("Report","Hello","txt").content,"Report\n\nHello\n");
  assert.equal(exportText("Report","Hello","md").content,"# Report\n\nHello\n");
  assert.deepEqual(JSON.parse(exportText("Report","Hello","json").content),{title:"Report",text:"Hello"});
});
test("HTML escapes active content and filenames are safe",()=>{
  const artifact=exportText("../Report","<script>alert(1)</script>","html");
  assert.equal(artifact.filename,"Report.html");
  assert.ok(artifact.content.includes("&lt;script&gt;"));
  assert.ok(!artifact.content.includes("<script>"));
  assert.throws(()=>exportText("Report","Hello","docx"));
  assert.throws(()=>exportText("Report","a".repeat(262145),"txt"));
});
