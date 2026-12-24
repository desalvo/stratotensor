// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {randomBytes} from "node:crypto";
import {encryptSnapshot,inspectSnapshot} from "./snapshot.mjs";
const state={scopeId:"lab",mode:"cluster",revision:4,configuration:{threads:8,apiKey:randomBytes(32).toString("hex")},nodes:[{id:"node1",token:randomBytes(32).toString("hex")}],ignored:"no"};
test("authenticated metadata and explicit limitations",()=>{
 const key=randomBytes(32),env=encryptSnapshot(state,key),data=inspectSnapshot(env,key);
 assert.equal(data.revision,4);assert.equal(data.kind,"metadata-only");
 assert.equal(data.coherence,"caller-supplied-unverified");
 assert.deepEqual(data.metadata.configuration,{threads:8});
 assert.deepEqual(data.metadata.nodes,[{id:"node1"}]);
 assert.throws(()=>inspectSnapshot(env,randomBytes(32)));
 assert.throws(()=>inspectSnapshot({...env,tag:Buffer.alloc(16).toString("base64")},key));
 assert.notEqual(encryptSnapshot(state,key).nonce,env.nonce);
});
test("reject invalid identity and key",()=>{
 assert.throws(()=>encryptSnapshot({...state,revision:-1},randomBytes(32)));
 assert.throws(()=>encryptSnapshot(state,randomBytes(16)));
});
