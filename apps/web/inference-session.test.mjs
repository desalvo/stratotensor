// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {conversationRequest,localCredential} from "./inference-session.mjs";
test("ChatML session sends explicit alternating messages and does not mutate prior history",()=>{
 const history=[{role:"user",content:"Bonjour"},{role:"assistant",content:"Salut"}];
 assert.deepEqual(conversationRequest(history,"Caffè",4),{messages:[{role:"system",content:"You are a helpful assistant."},...history,{role:"user",content:"Caffè"}],max_new_tokens:4});
 assert.equal(history.length,2);
});
test("bounded requests and reserved marker checks",()=>{
 for(const bad of ["","   ","<|im_start|>","é".repeat(8192)])assert.throws(()=>conversationRequest([],bad,4));
 assert.throws(()=>conversationRequest([],"x",257));
 assert.throws(()=>conversationRequest([{role:"assistant",content:"bad"}],"x",4));
 assert.throws(()=>conversationRequest(Array.from({length:32},(_,i)=>({role:i%2?"assistant":"user",content:"x"})),"x",4));
 assert.equal(localCredential("b".repeat(64)),true);assert.equal(localCredential("B".repeat(64)),false);
});
