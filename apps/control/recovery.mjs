// SPDX-License-Identifier: EUPL-1.2
// Offline operator commands only. No HTTP handler or browser access to keys.
import {spawnSync} from "node:child_process";
import {createCipheriv,createDecipheriv,randomBytes,randomUUID,createHash} from "node:crypto";
import {constants as fs} from "node:fs";
import {tmpdir} from "node:os";
import {link,lstat,open,unlink,mkdtemp,rm} from "node:fs/promises";
import {dirname,isAbsolute,join} from "node:path";
import {fileURLToPath} from "node:url";

const MAGIC=Buffer.from("STRATODB\x01","ascii");
const HEADER=MAGIC.length+8+12, TAG=16, MAX=16*1024**4;
const helper=fileURLToPath(new URL("../../tools/knowledge_recovery.py",import.meta.url));
const usage="Usage: strato recovery keygen KEY | backup|verify|compare KEY ARCHIVE | restore KEY ARCHIVE NEW_DIRECTORY (absolute paths)";

async function parent(path){
  const dir=dirname(path), s=await lstat(dir);
  if(!s.isDirectory()||s.uid!==process.getuid()||(s.mode&0o077))throw Error("Private operator-owned directory required");
  return dir;
}

async function read(path,min,max){
  await parent(path);
  const handle=await open(path,fs.O_RDONLY|fs.O_NOFOLLOW|fs.O_NONBLOCK);
  try{
    const s=await handle.stat();
    if(!s.isFile()||s.uid!==process.getuid()||s.nlink!==1||(s.mode&0o077)||s.size<min||s.size>max)
      throw Error("Invalid file permissions, type or size");
    const bytes=Buffer.alloc(s.size);
    for(let i=0;i<bytes.length;){
      const {bytesRead}=await handle.read(bytes,i,bytes.length-i,null);
      if(!bytesRead)throw Error("Incomplete file");
      i+=bytesRead;
    }
    if((await handle.stat()).size!==s.size)throw Error("File changed during read");
    return bytes;
  }finally{await handle.close();}
}

async function publish(path,parts){
  const dir=await parent(path),tmp=join(dir,".strato-"+randomUUID());
  const handle=await open(tmp,"wx",0o600);
  try{
    try{
      for(const part of parts)await handle.writeFile(part);
      await handle.sync();
    }finally{await handle.close();}
    await link(tmp,path); // never replace an existing key or backup
  }finally{await unlink(tmp);}
  const directory=await open(dir,fs.O_DIRECTORY|fs.O_RDONLY|fs.O_NOFOLLOW);
  try{await directory.sync();}finally{await directory.close();}
}

import {hkdfSync} from "node:crypto";

const BLOCK=4*1024*1024,V2=Buffer.from("STRATODB\x02"),PREFIX=57;

function database(op,stage,path){
  const args=["-B",helper,op,stage];
  if(path)args.push(path);
  const r=spawnSync(process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",args,{
    timeout:24*3600000,maxBuffer:65536,
    env:{PATH:"/usr/bin:/bin",PYTHONUTF8:"1",SQLITE_TMPDIR:dirname(stage),STRATO_AUDIT_DAYS:process.env.STRATO_AUDIT_DAYS??"365"}
  });
  if(r.status!==0||r.error){
    const reason=r.stderr?.toString("utf8").trim();
    throw Error(reason&&/^[a-zA-Z0-9+ ,.]{1,120}$/.test(reason)?reason:"Recovery helper failed");
  }
  return JSON.parse(r.stdout.toString("utf8"));
}

async function exact(file,n){
  const buf=Buffer.alloc(n);
  for(let offset=0;offset<n;){
    const {bytesRead}=await file.read(buf,offset,n-offset,null);
    if(!bytesRead)throw Error("Truncated input");
    offset+=bytesRead;
  }
  return buf;
}

async function transform(input,output,key,encode){
  const info=await input.stat();
  if(!info.isFile()||info.uid!==process.getuid()||info.nlink!==1||(info.mode&0o077)||!info.size)
    throw Error("Invalid input permissions or type");
  const sum=createHash("sha256");
  async function send(buf){if(encode)sum.update(buf);await output.writeFile(buf);}
  async function get(n){const data=await exact(input,n);if(!encode)sum.update(data);return data;}
  let header;
  if(encode){
    header=Buffer.alloc(PREFIX);
    V2.copy(header);
    header.writeBigUInt64BE(BigInt(Date.now()),9);
    header.writeBigUInt64BE(BigInt(info.size),17);
    randomBytes(32).copy(header,25);
    await send(header);
  }else{
    const first=await get(9);
    if(!first.equals(V2)&&!first.equals(MAGIC))throw Error("Unknown archive");
    header=Buffer.concat([first,await get((first.equals(V2)?PREFIX:HEADER)-9)]);
  }
  const legacy=header[8]===1;
  const bytes=legacy?info.size-HEADER-TAG:Number(header.readBigUInt64BE(17));
  if(!Number.isSafeInteger(bytes)||bytes<=0||bytes>MAX||(legacy&&bytes>256*1024**2)||
     (!legacy&&!encode&&info.size!==PREFIX+bytes+Math.ceil(bytes/BLOCK)*TAG))throw Error("Invalid archive length");
  const created=new Date(Number(header.readBigUInt64BE(9))).toISOString();
  const subkey=legacy?key:Buffer.from(hkdfSync("sha256",key,header.subarray(25),"StratoTensor snapshot v2",32));
  try{
    for(let i=0,remaining=bytes;remaining>0;i++){
      const n=legacy?remaining:Math.min(BLOCK,remaining),nonce=legacy?header.subarray(-12):Buffer.alloc(12);
      if(!legacy)nonce.writeUInt32BE(i,8);
      const cipher=(encode?createCipheriv:createDecipheriv)("aes-256-gcm",subkey,nonce,{authTagLength:TAG});
      cipher.setAAD(header);
      const part=cipher.update(await get(n));
      if(!encode)cipher.setAuthTag(await get(TAG));
      try{cipher.final();}catch{throw Error("Backup authentication failed");}
      await send(part);
      if(encode)await send(cipher.getAuthTag());
      remaining-=n;
    }
  }finally{if(!legacy)subkey.fill(0);}
  if((await input.stat()).size!==info.size)throw Error("Input changed");
  await output.sync();
  return {created,sha256:sum.digest("hex"),version:header[8]};
}

async function copy(from,to,key,encode){
  const input=await open(from,fs.O_RDONLY|fs.O_NOFOLLOW|fs.O_NONBLOCK);
  try{
    const output=await open(to,"wx",0o600);
    try{return await transform(input,output,key,encode);}
    finally{await output.close();}
  }finally{await input.close();}
}

export async function recovery(args){
  const [op,keyPath,file,target]=args;
  if(process.platform!=="linux"||!["keygen","backup","verify","compare","restore"].includes(op)||
      args.length!==(op==="keygen"?2:op==="restore"?4:3)||!args.slice(1).every(isAbsolute))throw Error(usage);
  const store=process.env.STRATO_KNOWLEDGE_STORE;
  if(["backup","compare"].includes(op)&&(!store||!isAbsolute(store)))throw Error("Set absolute STRATO_KNOWLEDGE_STORE");
  if(op==="keygen"){
    const secret=randomBytes(32);
    try{await publish(keyPath,[secret]);return {created:true};}finally{secret.fill(0);}
  }
  const dir=await parent(file);
  const scratch=op==="restore"?await parent(target):(process.env.STRATO_RECOVERY_TMP||tmpdir());
  const key=await read(keyPath,32,32);
  const temp=await mkdtemp(join(scratch,".strato-recovery-"));
  const stage=join(temp,"image");
  try{
    if(op==="backup"){
      const report=database("capture",stage,store);
      const staging=await mkdtemp(join(dir,".strato-write-"));
      const path=join(staging,"sealed");
      try{
        const receipt=await copy(stage,path,key,true);
        await unlink(stage);
        const checked=await copy(path,stage,key,false);
        if(checked.sha256!==receipt.sha256)throw Error("Archive changed");
        database("verify",stage);
        await link(path,file);
        await unlink(path);
        const d=await open(dir,fs.O_DIRECTORY|fs.O_RDONLY|fs.O_NOFOLLOW);
        try{await d.sync();}finally{await d.close();}
        return {...report,operation:op,...receipt};
      }finally{await rm(staging,{recursive:true,force:true});}
    }
    const receipt=await copy(file,stage,key,false);
    return {...database(op,stage,op==="compare"?store:target),operation:op,...receipt};
  }finally{key.fill(0);await rm(temp,{recursive:true,force:true});}
}
