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

import {spawnSync} from "node:child_process";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";

async function installation(t){
  const root=await mkdtemp(join(tmpdir(),"strato-plugin-"));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const key=join(root,"key.pem"),record=join(root,"echo.stable.json");
  await writeFile(key,pem);
  async function save(name,value){
    const path=join(root,name);
    await writeFile(path,JSON.stringify(value));
    return path;
  }
  function call(sub,source,fail){
    const args=["plugin",sub,"echo","stable",...(source?[source]:[]),key];
    const cli=fileURLToPath(new URL("cli.mjs",import.meta.url));
    const r=spawnSync(process.execPath,[cli,...args],{env:{...process.env,STRATO_STATE_DIR:root},
      encoding:"utf8",timeout:10000});
    if(fail){
      assert.equal(r.status,1);
      assert.match(r.stderr,fail);
      return;
    }
    assert.equal(r.status,0,r.stderr);
    return JSON.parse(r.stdout);
  }
  return {record,call,save};
}

test("administrative disable, update, one-step rollback and removal retain replay protection",async t=>{
  const {record,call,save}=await installation(t);
  const a=await save("v1",fixture({sequence:1}));
  const b=await save("v2",fixture({sequence:2,version:"2.0.0"}));
  const c=await save("v3",fixture({sequence:3,version:"3.0.0"}));
  assert.equal(call("status").status,"absent");
  assert.equal(call("install",a).enabled,true);
  assert.deepEqual(call("run","echo"),{echo:null});
  assert.equal(call("disable").enabled,false);
  assert.equal(call("update",b).enabled,false);
  call("run","echo",/disabled/);
  assert.equal(call("rollback").manifest.sequence,1);
  call("rollback",null,/retained/);
  assert.equal(call("update","missing").status,"held");
  assert.equal(call("status").status,"disabled");
  assert.equal(call("enable").manifest.sequence,1);
  assert.equal(call("install",b).manifest.sequence,2);
  assert.equal(call("remove").status,"removed");
  assert.ok(!(await readFile(record,"utf8")).includes('"payload"'));
  call("run","echo",/absent/);
  assert.equal(call("update","missing").status,"removed");
  call("install",a,/Rollback/);
  call("install",await save("conflict",fixture({sequence:2,version:"2.0.1"})),/conflicting/);
  assert.equal(call("install",c).enabled,true);
  call("rollback",null,/retained/);
});

test("legacy migration, expired fallback and corrupted high-water mark",async t=>{
  const {record,call,save}=await installation(t);
  await save("echo.stable.json",fixture({sequence:1,expires:Date.now()-1000}));
  assert.equal(call("status").status,"expired");
  call("enable",null,/expired/);
  const b=await save("v2",fixture());
  call("update",b);
  call("rollback",null,/expired/);
  assert.equal(call("status").manifest.sequence,2);
  const stored=JSON.parse(await readFile(record,"utf8"));
  stored.highest.manifest+=" ";
  await save("echo.stable.json",stored);
  call("run","echo",/Signature rejected/);
});
