// SPDX-License-Identifier: EUPL-1.2
import {readFile,stat,writeFile,rename,unlink} from "node:fs/promises";
import {randomUUID} from "node:crypto";
import {encryptSnapshot,inspectSnapshot} from "./snapshot.mjs";
async function read(path,max){const s=await stat(path);if(!s.isFile()||s.size>max)throw Error("Invalid input file");return readFile(path);}
async function main(){
 const [cmd,input,keyPath,output]=process.argv.slice(2);
 if(!["export","inspect"].includes(cmd)||!input||!keyPath||(cmd==="export"&&!output))throw Error("Usage: export-cli.mjs export STATE.json KEY.bin OUTPUT.json | inspect SNAPSHOT.json KEY.bin");
 const key=await read(keyPath,32),data=JSON.parse(await read(input,24*1024*1024));
 if(cmd==="inspect"){
  const s=inspectSnapshot(data,key);
  console.log(JSON.stringify({scopeId:s.scopeId,revision:s.revision,mode:s.mode,kind:s.kind,coherence:s.coherence,sections:Object.keys(s.metadata),restoreApplied:false}));return;
 }
 const result=encryptSnapshot(data,key),tmp=output+"."+randomUUID()+".tmp";
 try{await writeFile(tmp,JSON.stringify(result)+"\n",{flag:"wx",mode:0o600});await rename(tmp,output);}finally{await unlink(tmp).catch(()=>{});}
 console.log(JSON.stringify({output,kind:"metadata-only",coherence:"caller-supplied-unverified"}));
}
main().catch(e=>{console.error(e.message);process.exitCode=1;});
