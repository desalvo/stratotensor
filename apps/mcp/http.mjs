// SPDX-License-Identifier: EUPL-1.2
// Read-only legacy MCP HTTP preview. TLS must terminate at an authenticated reverse proxy.
import {createServer} from "node:http";
import {randomUUID,timingSafeEqual,createHash} from "node:crypto";
import {createSession,VERSION} from "./protocol.mjs";
export function createMcpHttp(token,port=8766,managed=null,{sse=false}={}){
  if(!managed&&(typeof token!=="string"||!/^[-_A-Za-z0-9]{43,128}$/.test(token)))throw Error("Require a high-entropy base64url bearer token");
  const expected=Buffer.from("Bearer "+token),sessions=new Map();
  const server=createServer({requestTimeout:15000,headersTimeout:10000,maxHeaderSize:8192},async(req,res)=>{
    const types=(req.headers.accept||"").toLowerCase().split(",").map(value=>value.trim());
    const stream=sse===true||types[0]==="text/event-stream";
    const send=(status,body)=>{
      res.statusCode=status;
      res.setHeader("Cache-Control","no-store");
      if(body===undefined)return res.end();
      const payload=JSON.stringify(body);
      if(Buffer.byteLength(payload)>2*1024*1024-64){
        res.statusCode=500;
        return res.end();
      }
      if(stream&&status===200){
        res.setHeader("Content-Type","text/event-stream; charset=utf-8");
        res.setHeader("X-Accel-Buffering","no");
        return res.end("event: message\ndata: "+payload+"\n\n");
      }
      res.setHeader("Content-Type","application/json");
      res.end(payload);
    };
    try{
      if(req.url!=="/mcp")return send(404);
      if(req.headers.host!=="127.0.0.1:"+port&&req.headers.host!=="localhost:"+port)return send(403);
      if(req.headers.origin!==undefined)return send(403);
      const credential=managed?await managed.authorize(req):null;
      if(managed&&!credential)return send(401);
      const owner=credential?createHash("sha256").update(credential).digest("hex"):"";
      const auth=Buffer.from(req.headers.authorization||"");
      if(!managed&&(auth.length!==expected.length||!timingSafeEqual(auth,expected))){res.setHeader("WWW-Authenticate","Bearer");return send(401);}
      const now=Date.now();for(const [id,s] of sessions)if(s.last+900000<now)sessions.delete(id);
      const sid=req.headers["mcp-session-id"];
      if(req.method==="GET"){res.setHeader("Allow","POST, DELETE");return send(405);}
      if(req.method==="DELETE"){if(sessions.get(sid)?.owner!==owner)return send(404);if(req.headers["mcp-protocol-version"]!==VERSION)return send(400);sessions.delete(sid);return send(204);}
      if(req.method!=="POST"){res.setHeader("Allow","POST, DELETE");return send(405);}
      if((req.headers["content-type"]||"").split(";")[0].trim()!=="application/json")return send(415);
      const accepts=type=>types.some(t=>{
        const [name,...params]=t.split(";").map(v=>v.trim());
        return name===type&&!params.some(v=>/^q\s*=/.test(v)&&!(Number(v.split("=")[1])>0));
      });
      if(!accepts("application/json")||!accepts("text/event-stream"))return send(406);
      const parts=[];let size=0;
      for await(const part of req){size+=part.length;if(size>2*1024*1024){send(413);return;}parts.push(part);}
      let message;try{message=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(parts)));}catch{return send(400,{jsonrpc:"2.0",id:null,error:{code:-32700,message:"Parse error"}});}
      if(!message||typeof message!=="object"||Array.isArray(message))return send(400);
      if(message.method==="initialize"){
        if(sid!==undefined||sessions.size>=64)return send(409);
        if(managed&&[...sessions.values()].filter(s=>s.owner===owner).length>=8)return send(429);
        const dispatch=createSession(managed?.search,managed?.quotes),response=dispatch(message);
        if(!response?.result)return send(400,response);
        const id=randomUUID();sessions.set(id,{dispatch,last:now,owner});res.setHeader("Mcp-Session-Id",id);
        return send(200,response);
      }
      if(req.headers["mcp-protocol-version"]!==VERSION)return send(400);
      const s=sessions.get(sid);if(!s||s.owner!==owner)return send(404);
      s.last=now;const response=await s.dispatch(message,credential);
      return response===null?send(202):send(200,response);
    }catch{if(!res.headersSent)send(500);else res.end();}
  });
  server.maxConnections=64;
  server.on("close",()=>sessions.clear());
  return server;
}
