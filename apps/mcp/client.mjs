// SPDX-License-Identifier: EUPL-1.2
// One operator-approved request. No model loop, subprocess selection or redirect.
import {spawn} from "node:child_process";
import {fileURLToPath} from "node:url";
import {VERSION,guide} from "./protocol.mjs";

const limit=2*1024*1024;
const parse=bytes=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
const allowed=new Set(["strato_capabilities","strato_search_text","strato_export_text",
  "strato_search_knowledge","strato_quote_knowledge","strato_read_counts"]);
const check=value=>{if(!value)throw Error("MCP request rejected");};
async function bounded(stream,max){
  const chunks=[];
  let size=0;
  for await(const part of stream){
    size+=part.length;
    check(size<=max);
    chunks.push(part);
  }
  return Buffer.concat(chunks);
}

function local(signal){
  const child=spawn(process.execPath,[fileURLToPath(new URL("./server.mjs",import.meta.url))],{
    stdio:["pipe","pipe","ignore"],env:{STRATO_MCP:"1"},shell:false,signal
  });
  child.on("error",()=>child.stdout.destroy());
  child.stdin.on("error",()=>child.stdout.destroy());
  const output=child.stdout[Symbol.asyncIterator]();
  return {
    async send(message){
      child.stdin.write(JSON.stringify(message)+"\n");
      if(message.id===undefined)return;
      const parts=[];
      let size=0;
      for(;;){
        const {value,done}=await output.next();
        check(!done);
        size+=value.length;
        check(size<=limit);
        parts.push(value);
        const end=value.indexOf(10);
        if(end!==-1){
          check(end===value.length-1);
          return parse(Buffer.concat(parts));
        }
      }
    },
    async close(){child.stdin.end();child.kill();}
  };
}

// One POST response, bounded across all SSE events. Never reconnect, dispatch
// a remote action or let a notification stand in for the correlated result.
async function eventReply(body,expected){
  const decoder=new TextDecoder("utf-8",{fatal:true});
  let bytes=0,events=0,lines=0,line="",data=[],skipLF=false;
  function consume(){
    if(++lines>16384)throw Error("MCP event line budget exceeded");
    const current=line;
    line="";
    if(current===""){
      if(!data.length)return;
      check(++events<=128);
      const raw=data.join("\n");
      data=[];
      if(!raw)return; // empty priming event
      const msg=JSON.parse(raw);
      check(msg?.jsonrpc==="2.0"&&!Array.isArray(msg));
      if(Object.hasOwn(msg,"method")){
        check(!Object.hasOwn(msg,"id")&&!Object.hasOwn(msg,"result")&&!Object.hasOwn(msg,"error")
          &&typeof msg.method==="string"&&msg.method.startsWith("notifications/"));
        return;
      }
      check(msg.id===expected);
      return msg;
    }
    if(current.startsWith(":"))return;
    const colon=current.indexOf(":");
    const field=colon<0?current:current.slice(0,colon);
    let value=colon<0?"":current.slice(colon+1);
    if(value.startsWith(" "))value=value.slice(1);
    if(field==="data")data.push(value);
    if(field==="event")check(!value||value==="message");
  }
  for await(const part of body){
    bytes+=part.byteLength;
    check(bytes<=limit);
    const chunk=decoder.decode(part,{stream:true});
    let start=0;
    for(let i=0;i<chunk.length;i++){
      const c=chunk[i];
      if(skipLF){
        skipLF=false;
        if(c==="\n"){start=i+1;continue;}
      }
      if(c!=="\r"&&c!=="\n")continue;
      line+=chunk.slice(start,i);
      start=i+1;
      skipLF=c==="\r";
      const result=consume();
      if(result)return result;
    }
    line+=chunk.slice(start);
  }
  decoder.decode();
  throw Error("Incomplete MCP event stream");
}

function remote(endpoint,bearer,signal,preferSse){
  const url=new URL(endpoint);
  check(url.href===url.origin+"/mcp"&&(url.protocol==="https:"||
    (url.protocol==="http:"&&url.hostname==="127.0.0.1")));
  check(typeof bearer==="string"&&/^[-_A-Za-z0-9.]{32,512}$/.test(bearer));
  const headers={authorization:"Bearer "+bearer,accept:preferSse?"text/event-stream, application/json":"application/json, text/event-stream",
    "content-type":"application/json"};
  let session;
  const request=(method,body)=>fetch(url,{method,headers,body,redirect:"error",signal,cache:"no-store"});
  return {
    async send(message){
      const response=await request("POST",JSON.stringify(message));
      try{
        const sid=response.headers.get("mcp-session-id");
        if(message.method==="initialize"){
          check(response.status===200&&sid&&/^[A-Za-z0-9_-]{1,128}$/.test(sid));
          session=sid;
          headers["mcp-session-id"]=sid;
          headers["mcp-protocol-version"]=VERSION;
        }else check(sid===null||sid===session);
        if(message.id===undefined){check(response.status===202);return;}
        check(response.status===200&&response.body);
        const type=response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
        if(type==="text/event-stream")return await eventReply(response.body,message.id);
        check(type==="application/json");
        return parse(await bounded(response.body,limit));
      }finally{await response.body?.cancel().catch(()=>{});}
    },
    async close(){
      if(session){
        const r=await request("DELETE");
        await r.body?.cancel();
        check(r.status===204);
      }
    }
  };
}

export async function exchange({endpoint,bearer,action,args={},timeout=15000,preferSse=false}){
  check(Number.isInteger(timeout)&&timeout>0&&timeout<=30000);
  const call=allowed.has(action);
  check(args&&typeof args==="object"&&!Array.isArray(args)&&
    (call||(["list","guide","prompt"].includes(action)&&!Object.keys(args).length)));
  check(Buffer.byteLength(JSON.stringify(args))<=limit-1024);
  const signal=AbortSignal.timeout(timeout);
  const transport=endpoint===undefined?local(signal):remote(endpoint,bearer,signal,preferSse);
  let id=0;
  async function rpc(method,params={}){
    const reply=await transport.send({jsonrpc:"2.0",method,id:++id,params});
    check(reply?.jsonrpc==="2.0"&&reply.id===id&&!Object.hasOwn(reply,"method")&&!Object.hasOwn(reply,"error")&&
      reply.result&&typeof reply.result==="object"&&!Array.isArray(reply.result));
    return reply.result;
  }
  try{
    const init=await rpc("initialize",{protocolVersion:VERSION,capabilities:{},
      clientInfo:{name:"stratotensor",version:"0.1.0"}});
    check(init.protocolVersion===VERSION&&init.capabilities);
    await transport.send({jsonrpc:"2.0",method:"notifications/initialized"});
    if(action==="guide"){
      check(init.capabilities.resources);
      const {contents}=await rpc("resources/read",{uri:guide});
      check(contents?.length===1&&contents[0].uri===guide&&typeof contents[0].text==="string");
      return {text:contents[0].text};
    }
    if(action==="prompt"){
      check(init.capabilities.prompts);
      const {messages}=await rpc("prompts/get",{name:"cite_evidence"});
      check(messages?.length===1&&messages[0].role==="user"&&messages[0].content?.type==="text"&&
        typeof messages[0].content.text==="string");
      return {text:messages[0].content.text};
    }
    check(init.capabilities.tools);
    const catalog=await rpc("tools/list");
    check(Array.isArray(catalog.tools)&&catalog.tools.length<=64&&!catalog.nextCursor);
    const tools=catalog.tools.filter(t=>allowed.has(t.name)&&t.annotations?.readOnlyHint===true&&
      t.annotations.openWorldHint===false).map(t=>t.name);
    check(new Set(catalog.tools.map(t=>t.name)).size===catalog.tools.length);
    if(!call)return {tools};
    check(tools.includes(action));
    const reply=await rpc("tools/call",{name:action,arguments:args});
    check(!reply.isError&&reply.content?.length===1&&reply.content[0].type==="text"&&
      typeof reply.content[0].text==="string");
    return JSON.parse(reply.content[0].text);
  }finally{await transport.close();}
}

export async function clientCommand([mode,action,endpoint,...extra]){
  check(process.env.STRATO_MCP==="1"&&!extra.length&&
    ((mode==="stdio"&&endpoint===undefined)||(["http","http-sse"].includes(mode)&&Boolean(endpoint))));
  const tool=allowed.has(action);
  check(tool||["list","guide","prompt"].includes(action));
  let ok=false;
  try{
    const args=tool&&action!=="strato_capabilities"?parse(await bounded(process.stdin,limit-1024)):{};
    const value=await exchange({endpoint,bearer:mode==="stdio"?undefined:process.env.STRATO_MCP_TOKEN,preferSse:mode==="http-sse",action,args});
    console.log(JSON.stringify(value));
    ok=true;
  }catch{throw Error("MCP operation failed");}
  finally{console.error(JSON.stringify({event:"mcp-client",mode,action,ok}));}
}
