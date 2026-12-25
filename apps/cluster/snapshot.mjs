// SPDX-License-Identifier: EUPL-1.2
// Encrypted metadata envelope. Caller must supply a coherent, explicitly selected state.
import {createCipheriv,createDecipheriv,randomBytes} from "node:crypto";
const MAX=16*1024*1024;
const DOMAIN=Buffer.from("stratotensor:metadata-snapshot:v1");
const id=s=>typeof s==="string"&&/^[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}$/.test(s);
const allowed=["configuration","nodes","plugins","models","datasets","knowledgeBases","jobs","checkpoints","roles","auditPolicy","updatePolicy"];
const sensitive=/password|secret|token|credential|private.?key|authorization|cookie|api.?key/i;
function clean(x,depth=0){
  if(depth>32)throw Error("State nesting limit");
  if(x===null||typeof x==="boolean"||typeof x==="string")return x;
  if(typeof x==="number"&&Number.isFinite(x))return x;
  if(Array.isArray(x))return x.map(v=>clean(v,depth+1));
  if(!x||typeof x!=="object"||Object.getPrototypeOf(x)!==Object.prototype)throw Error("Invalid state value");
  return Object.fromEntries(Object.entries(x).filter(([k])=>!sensitive.test(k)).map(([k,v])=>[k,clean(v,depth+1)]));
}
export function snapshotState(state){
  if(!state||!id(state.scopeId)||!["standalone","cluster"].includes(state.mode)||
     !Number.isSafeInteger(state.revision)||state.revision<0)throw Error("Invalid snapshot identity");
  const metadata={};
  for(const key of allowed)if(Object.hasOwn(state,key))metadata[key]=clean(state[key]);
  return {schema:1,scopeId:state.scopeId,mode:state.mode,revision:state.revision,
    created:new Date().toISOString(),kind:metadata.configuration?.format==="strato-job-ledger-v2"?"jobs-with-checkpoints":"metadata-only",coherence:"caller-supplied-unverified",metadata};
}
function keyCheck(key){if(!Buffer.isBuffer(key)||key.length!==32)throw Error("Require a 32-byte random encryption key");}
function decode(s,limit){if(typeof s!=="string"||s.length>Math.ceil(limit/3)*4)throw Error("Invalid envelope");const b=Buffer.from(s,"base64");if(b.length>limit||b.toString("base64")!==s)throw Error("Invalid encoding");return b;}
export function encryptSnapshot(state,key){
  keyCheck(key);
  const bytes=Buffer.from(JSON.stringify(snapshotState(state)));
  if(bytes.length>MAX)throw Error("Snapshot exceeds size limit");
  const nonce=randomBytes(12),cipher=createCipheriv("aes-256-gcm",key,nonce);
  cipher.setAAD(DOMAIN);
  const ciphertext=Buffer.concat([cipher.update(bytes),cipher.final()]);
  return {schema:1,algorithm:"AES-256-GCM",nonce:nonce.toString("base64"),tag:cipher.getAuthTag().toString("base64"),ciphertext:ciphertext.toString("base64")};
}
export function inspectSnapshot(envelope,key){
  keyCheck(key);
  if(!envelope||envelope.schema!==1||envelope.algorithm!=="AES-256-GCM")throw Error("Unsupported envelope");
  const nonce=decode(envelope.nonce,12),tag=decode(envelope.tag,16);
  if(nonce.length!==12||tag.length!==16)throw Error("Invalid nonce or tag");
  const decipher=createDecipheriv("aes-256-gcm",key,nonce);
  decipher.setAAD(DOMAIN);decipher.setAuthTag(tag);
  const plain=Buffer.concat([decipher.update(decode(envelope.ciphertext,MAX)),decipher.final()]);
  const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(plain));
  if(data.schema!==1||!["metadata-only","jobs-with-checkpoints"].includes(data.kind)||data.coherence!=="caller-supplied-unverified"||
     !id(data.scopeId)||!["standalone","cluster"].includes(data.mode)||!Number.isSafeInteger(data.revision)||data.revision<0)throw Error("Invalid snapshot");
  return data;
}
