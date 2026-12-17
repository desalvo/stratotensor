// SPDX-License-Identifier: EUPL-1.2
import {createHash} from "node:crypto";
import {constants} from "node:fs";
import {open,unlink} from "node:fs/promises";
import {basename} from "node:path";

export async function transfer(area,method,id,destination){
 const port=Number(process.env.STRATO_PORT||8765),token=process.env.STRATO_SESSION;
 if(!Number.isInteger(port)||port<1024||port>65535||!/^[a-f0-9]{64}$/.test(token))throw Error("Set STRATO_SESSION and check STRATO_PORT");
 async function call(op,body){
  const res=await fetch("http://127.0.0.1:"+port+"/api/v1/"+area+"/"+op,{
   method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},
   body:JSON.stringify(body),redirect:"error",signal:AbortSignal.timeout(310000)});
  const data=await res.json();
  if(!res.ok)throw Error("Transfer failed: "+res.status+" "+data.error);
  return data;
 }
 const hash=createHash("sha256");
 if(method==="upload"){
  const file=await open(id,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  let receipt;
  try{
   const stat=await file.stat();
   if(!stat.isFile()||stat.size<1)throw Error("Choose a non-empty local file");
   receipt=await call("begin",{name:basename(id),size:stat.size});
   for(let offset=0;offset<stat.size;){
    const part=Buffer.alloc(Math.min(stat.size-offset,receipt.block));
    if((await file.read(part,0,part.length,offset)).bytesRead!==part.length)throw Error("Input changed");
    hash.update(part);
    await call("append",{id:receipt.id,offset,data:part.toString("base64")});
    offset+=part.length;
   }
   const result=await call("finish",{id:receipt.id});
   if(result.sha!==hash.digest("hex"))throw Error("Checksum mismatch");
   return result;
  }catch(e){if(receipt)await call("delete",{id:receipt.id}).catch(()=>{});throw e;}
  finally{await file.close();}
 }
 const file=await open(destination,"wx",0o600);
 try{
  let offset=0,sha;
  for(;;){
   const block=await call(area==="library"?"read":method,area==="sandbox"?{id}:{id,offset});
   const data=Buffer.from(block.data,"base64");
   if(!data.length||sha&&block.sha!==sha)throw Error("Invalid transfer");
   sha=block.sha;hash.update(data);await file.writeFile(data);offset+=data.length;
   if(area==="sandbox"||offset===block.size)break;
  }
  if(sha!==hash.digest("hex"))throw Error("Checksum mismatch");
  await file.sync();return {size:offset,sha};
 }catch(e){await unlink(destination);throw e;}
 finally{await file.close();}
}
