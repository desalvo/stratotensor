// SPDX-License-Identifier: EUPL-1.2
// Offline operator commands only. No HTTP handler or browser access to keys.
import {spawnSync} from "node:child_process";
import {createCipheriv,createDecipheriv,randomBytes,randomUUID,createHash} from "node:crypto";
import {constants as fs} from "node:fs";
import {link,lstat,open,unlink} from "node:fs/promises";
import {dirname,isAbsolute,join} from "node:path";
import {fileURLToPath} from "node:url";

const MAGIC=Buffer.from("STRATODB\x01","ascii");
const HEADER=MAGIC.length+8+12, TAG=16, MAX=256*1024**2;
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

function database(op,path,input){
  const args=["-B",helper,op];
  if(path)args.push(path);
  const result=spawnSync(process.env.STRATO_KNOWLEDGE_PYTHON||"/usr/bin/python3",args,{
    input,timeout:180000,maxBuffer:op==="capture"?MAX:65536,
    env:{PATH:"/usr/bin:/bin",PYTHONUTF8:"1",STRATO_AUDIT_DAYS:process.env.STRATO_AUDIT_DAYS??"365"}
  });
  if(result.status!==0||result.error){
    const reason=result.stderr?.toString("utf8").trim();
    throw Error(reason&&/^[a-zA-Z0-9+ ,.]{1,120}$/.test(reason)?reason:"Recovery helper failed");
  }
  return op==="capture"?result.stdout:JSON.parse(result.stdout.toString("utf8"));
}

function seal(key,plain){
  const header=Buffer.alloc(HEADER);
  MAGIC.copy(header);
  header.writeBigUInt64BE(BigInt(Date.now()),MAGIC.length);
  randomBytes(12).copy(header,HEADER-12);
  const cipher=createCipheriv("aes-256-gcm",key,header.subarray(-12),{authTagLength:TAG});
  cipher.setAAD(header);
  return Buffer.concat([header,cipher.update(plain),cipher.final(),cipher.getAuthTag()]);
}

function unseal(key,archive){
  const header=archive.subarray(0,HEADER);
  if(!header.subarray(0,MAGIC.length).equals(MAGIC))throw Error("Unsupported archive");
  const cipher=createDecipheriv("aes-256-gcm",key,header.subarray(-12),{authTagLength:TAG});
  cipher.setAAD(header);
  cipher.setAuthTag(archive.subarray(-TAG));
  const data=cipher.update(archive.subarray(HEADER,-TAG));
  try{
    cipher.final(); // GCM produces no final plaintext. Never open SQLite before authentication.
    return data;
  }catch{
    data.fill(0);
    throw Error("Backup authentication failed");
  }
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
  const key=await read(keyPath,32,32);
  let plain;
  try{
    let archive;
    if(op==="backup"){
      await parent(file);
      const data=database("capture",store);
      try{archive=seal(key,data);}finally{data.fill(0);}
    }else archive=await read(file,HEADER+TAG+1,MAX+HEADER+TAG);
    plain=unseal(key,archive);
    const report=database(op==="backup"?"verify":op,op==="compare"?store:target,plain);
    if(op==="backup")await publish(file,[archive]);
    return {...report,operation:op,created:new Date(Number(archive.readBigUInt64BE(MAGIC.length))).toISOString(),
      sha256:createHash("sha256").update(archive).digest("hex")};
  }finally{key.fill(0);plain?.fill(0);}
}
