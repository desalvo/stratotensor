// SPDX-License-Identifier: EUPL-1.2
// Experimental local stdio transport, classic 2025-11-25 lifecycle only.
if(process.env.STRATO_MCP!=="1")throw Error("MCP disabled. Set STRATO_MCP=1 to opt in.");
import {createSession} from "./protocol.mjs";
const dispatch=createSession();
const MAX=4*1024*1024;
let pending=Buffer.alloc(0);
function processLine(line){
  if(!line.length)return;
  let request;
  try{request=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(line));}
  catch{process.stdout.write(JSON.stringify({jsonrpc:"2.0",id:null,error:{code:-32700,message:"Parse error"}})+"\n");return;}
  const response=dispatch(request);
  if(response!==null)process.stdout.write(JSON.stringify(response)+"\n");
}
for await(const chunk of process.stdin){
  let start=0;
  while(start<chunk.length){
    const newline=chunk.indexOf(10,start);
    const end=newline===-1?chunk.length:newline;
    const part=chunk.subarray(start,end);
    if(pending.length+part.length>MAX){process.stderr.write("MCP request exceeds limit\n");process.exit(1);}
    pending=Buffer.concat([pending,part]);
    if(newline===-1)break;
    processLine(pending);pending=Buffer.alloc(0);start=end+1;
  }
}
if(pending.length)process.stderr.write("Incomplete MCP request discarded\n");
