// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {generateKeyPairSync,sign,createHash} from "node:crypto";
import {verifyBundle,invokePlugin,githubAsset} from "./plugins.mjs";
const {privateKey,publicKey}=generateKeyPairSync("ed25519");
const pem=publicKey.export({type:"spki",format:"pem"});
function fixture(overrides={}){
  const payload=Buffer.from('let s="";for await(const c of process.stdin)s+=c;const x=JSON.parse(s);console.log(JSON.stringify({echo:x.input}));');
  const manifest=JSON.stringify({schema:1,id:"echo",channel:"stable",abi:1,version:"1.0.0",sequence:2,expires:Date.now()+86400000,license:"EUPL-1.2",kind:"node-worker",capabilities:["echo"],sha256:createHash("sha256").update(payload).digest("hex"),size:payload.length,...overrides});
  return {manifest,signature:sign(null,Buffer.from(manifest),privateKey).toString("base64"),payload:payload.toString("base64")};
}
const policy={id:"echo",channel:"stable"};
test("signed isolated component contract",()=>{
  const b=fixture();assert.equal(verifyBundle(b,pem,policy).manifest.sequence,2);
  assert.deepEqual(invokePlugin(b,pem,policy,"echo",{x:1}),{echo:{x:1}});
  assert.throws(()=>invokePlugin(b,pem,policy,"other",null));
  assert.throws(()=>verifyBundle(b,pem,{...policy,previous:2}));
  assert.throws(()=>verifyBundle(b,pem,{...policy,channel:"early-release"}));
  assert.throws(()=>verifyBundle({...b,payload:"YQ=="},pem,policy));
  assert.throws(()=>verifyBundle(fixture({expires:0}),pem,policy));
  assert.throws(()=>verifyBundle(fixture({version:"1.0.0-rc.1"}),pem,policy));
});
test("release origin allowlist",()=>{
  assert.equal(githubAsset("https://github.com/desalvo/stratotensor/releases/download/v1/plugin.json").hostname,"github.com");
  assert.throws(()=>githubAsset("https://example.org/plugin.json"));
});
