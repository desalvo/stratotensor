// SPDX-License-Identifier: EUPL-1.2
// Deterministic reference placement for independently executable tasks.
// No network operations, consensus, leases or distributed execution.
const validId=s=>typeof s==="string"&&/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}$/.test(s);
const nonnegative=x=>Number.isFinite(x)&&x>=0;
const bytes=x=>Number.isSafeInteger(x)&&x>=0;
export function transferMs(size,mbps,rttMs){
  if(!bytes(size)||!Number.isFinite(mbps)||mbps<=0||!nonnegative(rttMs))throw Error("Invalid link profile");
  return rttMs+size*8/mbps/1000;
}
export function place(task,nodes){
  if(!task||!validId(task.id)||!validId(task.capability)||!validId(task.origin)||
     !bytes(task.memoryBytes)||!bytes(task.inputBytes)||!bytes(task.outputBytes)||
     !bytes(task.modelBytes)||typeof task.model!=="string"||task.model.length>200||
     !Array.isArray(task.allowedNodes)||!task.allowedNodes.every(validId)||
     !Array.isArray(nodes)||nodes.length>1024)throw Error("Invalid placement request");
  const candidates=[],seen=new Set();
  for(const n of nodes){
    if(!n||!validId(n.id)||seen.has(n.id))throw Error("Invalid or duplicate node");
    seen.add(n.id);
    if(n.ready!==true||!task.allowedNodes.includes(n.id)||!Array.isArray(n.capabilities)||
       !n.capabilities.includes(task.capability)||!bytes(n.freeBytes)||n.freeBytes<task.memoryBytes||
       !Array.isArray(n.cachedModels)||!nonnegative(n.queueMs)||!nonnegative(n.computeMs))continue;
    const cached=n.cachedModels.includes(task.model);
    let transfer=0;
    if(n.id!==task.origin){
      if(!Number.isFinite(n.mbps)||n.mbps<=0||!nonnegative(n.rttMs))continue;
      const inbound=task.inputBytes+(cached?0:task.modelBytes);
      if(!bytes(inbound))continue;
      transfer=transferMs(inbound,n.mbps,n.rttMs)+transferMs(task.outputBytes,n.mbps,n.rttMs);
    }
    const predictedMs=n.queueMs+n.computeMs+transfer;
    if(Number.isFinite(predictedMs))candidates.push({node:n.id,predictedMs,transferMs:transfer,cachedModel:cached});
  }
  candidates.sort((a,b)=>a.predictedMs-b.predictedMs||(a.node<b.node?-1:a.node>b.node?1:0));
  return candidates[0]??null;
}
// Estimate a communication lower bound; no claim that a topology supports collectives.
export function assessSynchronousStep({computeMs,exchangeBytes,rounds,mbps,rttMs,maxCommunicationFraction=0.25}){
  if(!Number.isFinite(computeMs)||computeMs<=0||!bytes(exchangeBytes)||!Number.isSafeInteger(rounds)||rounds<1||
     !Number.isFinite(maxCommunicationFraction)||maxCommunicationFraction<=0||maxCommunicationFraction>=1)throw Error("Invalid collective profile");
  const communicationMs=transferMs(exchangeBytes,mbps,rttMs)*rounds;
  if(!Number.isFinite(communicationMs))throw Error("Invalid communication estimate");
  const fraction=communicationMs/(computeMs+communicationMs);
  return {communicationMs,communicationFraction:fraction,eligible:fraction<=maxCommunicationFraction,
    preferred:fraction<=maxCommunicationFraction?"evaluate-synchronous":"coarse-grained-or-local"};
}
