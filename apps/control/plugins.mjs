// SPDX-License-Identifier: EUPL-1.2
import {createHash,createPublicKey,verify} from "node:crypto";
import {spawnSync} from "node:child_process";
export const channels=Object.freeze(["stable","early-release"]);
export const ABI=1;
const idOk=s=>typeof s==="string"&&/^[a-z][a-z0-9-]{0,62}$/.test(s);
const semver=s=>typeof s==="string"&&/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(s);
export function verifyManifest(bundle,pem,{id,channel,previous=0,now=Date.now()}){
  if(!idOk(id)||!channels.includes(channel)||!Number.isSafeInteger(previous)||previous<0)throw Error("Invalid component policy");
  if(!bundle||typeof bundle.manifest!=="string"||bundle.manifest.length>16384||
     typeof bundle.signature!=="string"||!/^[A-Za-z0-9+/]{86}==$/.test(bundle.signature))throw Error("Invalid bundle envelope");
  const key=createPublicKey(pem);
  if(key.asymmetricKeyType!=="ed25519"||!verify(null,Buffer.from(bundle.manifest),key,Buffer.from(bundle.signature,"base64")))throw Error("Signature rejected");
  const m=JSON.parse(bundle.manifest);
  if(m.schema!==1||m.id!==id||m.channel!==channel||m.abi!==ABI||!semver(m.version)||
     (channel==="stable"&&m.version.includes("-"))||!Number.isSafeInteger(m.sequence)||m.sequence<=previous||
     !Number.isSafeInteger(m.expires)||m.expires<=now||m.expires>now+90*86400000||
     m.license!=="EUPL-1.2"||m.kind!=="node-worker"||
     !Array.isArray(m.capabilities)||m.capabilities.length>32||
     !m.capabilities.every(idOk)||new Set(m.capabilities).size!==m.capabilities.length||
     !/^[a-f0-9]{64}$/.test(m.sha256)||!Number.isSafeInteger(m.size)||m.size<1)throw Error("Incompatible, expired or replayed manifest");
  return m;
}
export function verifyBundle(bundle,pem,policy){
  const m=verifyManifest(bundle,pem,policy);
  if(typeof bundle.payload!=="string"||bundle.payload.length>90000)throw Error("Invalid bundle payload");
  const payload=Buffer.from(bundle.payload,"base64");
  if(payload.length!==m.size||payload.toString("base64")!==bundle.payload||createHash("sha256").update(payload).digest("hex")!==m.sha256)throw Error("Payload digest mismatch");
  return {manifest:m,payload};
}
// Only administrator-approved, trusted code. Process separation is NOT an OS sandbox.
export function invokePlugin(bundle,pem,policy,capability,input){
  const {manifest,payload}=verifyBundle(bundle,pem,{...policy,previous:0});
  if(!manifest.capabilities.includes(capability))throw Error("Capability not declared");
  const request=JSON.stringify({capability,input});
  if(Buffer.byteLength(request)>1024*1024)throw Error("Request too large");
  const child=spawnSync(process.execPath,["--input-type=module","--eval",new TextDecoder("utf-8",{fatal:true}).decode(payload)],{
    input:request,encoding:"utf8",timeout:10000,maxBuffer:1024*1024,env:{},windowsHide:true
  });
  if(child.error||child.status!==0)throw Error("Plugin execution failed");
  return JSON.parse(child.stdout);
}
export function githubAsset(url){
  const u=new URL(url);
  if(u.origin!=="https://github.com"||u.username||u.password||u.search||u.hash||
     !/^\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/releases\/(?:download\/[A-Za-z0-9_.-]+|latest\/download)\/[A-Za-z0-9_.-]+\.json$/.test(u.pathname)||
     u.pathname.split("/").some(s=>s==="."||s===".."))throw Error("Expected GitHub release JSON asset URL");
  return u;
}
export async function fetchBundle(url){
  let target=githubAsset(url);
  const signal=AbortSignal.timeout(30000);
  for(let redirects=0;redirects<5;redirects++){
    const r=await fetch(target,{redirect:"manual",signal,credentials:"omit"});
    if([301,302,303,307,308].includes(r.status)){
      await r.body?.cancel();
      target=new URL(r.headers.get("location")||"",target);
      if(!["https://github.com","https://release-assets.githubusercontent.com","https://objects.githubusercontent.com"].includes(target.origin)||target.username||target.password)throw Error("Unexpected release redirect");
      continue;
    }
    if(!r.ok||!r.body)throw Error("Release download failed");
    const parts=[];let total=0;
    for await(const part of r.body){total+=part.length;if(total>3*1024*1024)throw Error("Bundle too large");parts.push(part);}
    return JSON.parse(Buffer.concat(parts).toString("utf8"));
  }
  throw Error("Too many redirects");
}
