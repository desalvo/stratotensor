// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {place,transferMs,assessSynchronousStep} from "./planner.mjs";
const task={id:"job",capability:"inference",origin:"edge",allowedNodes:["edge","fast"],memoryBytes:4096,inputBytes:1024,outputBytes:1024,modelBytes:4*1024**3,model:"sha256-model"};
const n={id:"edge",ready:true,capabilities:["inference"],freeBytes:8192,cachedModels:["sha256-model"],queueMs:0,computeMs:10000};
test("locality wins over large transfer",()=>{
 const remote={...n,id:"fast",cachedModels:[],computeMs:1,mbps:10,rttMs:50};
 assert.equal(place(task,[n,remote]).node,"edge");
 assert.equal(place(task,[n,{...remote,cachedModels:["sha256-model"]}]).node,"fast");
});
test("reject unauthorized and insufficient nodes",()=>{
 assert.equal(place(task,[{...n,id:"unauthorized"},{...n,freeBytes:1}]),null);
 assert.throws(()=>place(task,[n,n]));
});
test("slow link collective admission",()=>{
 assert.equal(transferMs(1000000,8,50),1050);
 const r=assessSynchronousStep({computeMs:1000,exchangeBytes:128*1024**2,rounds:2,mbps:10,rttMs:100});
 assert.equal(r.eligible,false);
 assert.equal(r.preferred,"coarse-grained-or-local");
});
