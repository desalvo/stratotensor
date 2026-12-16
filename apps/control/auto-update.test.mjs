// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {validatePolicy} from "./auto-update.mjs";
const p={id:"rag",channel:"stable",url:"https://github.com/desalvo/stratotensor/releases/latest/download/rag.json",publicKey:resolve("trusted.pem"),autoApply:false};
test("explicit independent update policies",()=>{
  assert.equal(validatePolicy({schema:1,plugins:[p]})[0].autoApply,false);
  assert.throws(()=>validatePolicy({schema:1,plugins:[p,p]}));
  assert.throws(()=>validatePolicy({schema:1,plugins:[{...p,autoApply:undefined}]}));
  assert.throws(()=>validatePolicy({schema:1,plugins:[{...p,url:"https://example.org/rag.json"}]}));
});
