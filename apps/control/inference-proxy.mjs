// SPDX-License-Identifier: EUPL-1.2
// Fixed, opt-in loopback bridge; never exposes the upstream credential or URL.
import {request} from "node:http";
import {timingSafeEqual} from "node:crypto";
const secretPattern=/^[0-9a-f]{64}$/;
export const MAX_BODY=131072, MAX_RESPONSE=262144;
export function createInferenceProxy({port,token,clientToken,timeout=240000}){
 if(!Number.isInteger(port)||port<1024||port>65535||!secretPattern.test(token)||!secretPattern.test(clientToken)||token===clientToken||!Number.isInteger(timeout)||timeout<100||timeout>660000)throw Error("Invalid inference bridge configuration");
 const expected=Buffer.from("Bearer "+clientToken);
 let busy=false,uncertain=false;
 function authorized(req){
  const values=req.headersDistinct.authorization||[];
  if(values.length!==1)return false;
  const got=Buffer.from(values[0]);
  return got.length===expected.length&&timingSafeEqual(got,expected);
 }
 function upstream(method,path,body){
  return new Promise((resolve,reject)=>{
   let timer;
   const call=request({hostname:"127.0.0.1",port,path,method,agent:false,headers:{
    Authorization:"Bearer "+token,Connection:"close",...(body?{"Content-Type":"application/json","Content-Length":body.length}:{})
   }},res=>{
    let size=0;const chunks=[];
    res.on("data",chunk=>{size+=chunk.length;if(size>MAX_RESPONSE)call.destroy(Error("Oversize upstream response"));else chunks.push(chunk);});
    res.on("error",reject);
    res.on("end",()=>{
     if(size>MAX_RESPONSE)return reject(Error("Oversize upstream response"));
     try{
      if(!/^application\/json(?:;|$)/i.test(res.headers["content-type"]||""))throw Error("Invalid upstream content type");
      const data=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(chunks)));
      resolve({status:res.statusCode,data});
     }catch(e){reject(e);}
    });
   });
   call.on("error",reject);call.on("close",()=>clearTimeout(timer));
   timer=setTimeout(()=>call.destroy(Error("Upstream deadline")),timeout);
   call.end(body);
  });
 }
 async function collect(req){
  const headers=req.headersDistinct;
  const len=headers["content-length"]||[],types=headers["content-type"]||[];
  if(headers["transfer-encoding"]||headers.expect||len.length!==1||!/^\d{1,6}$/.test(len[0])||+len[0]<1||+len[0]>MAX_BODY||types.length!==1||types[0]!=="application/json")throw Error("Invalid framing");
  let size=0;const chunks=[];
  const timer=setTimeout(()=>req.destroy(Error("Body deadline")),10000);
  try{
   for await(const part of req){size+=part.length;if(size>MAX_BODY)throw Error("Body limit");chunks.push(part);}
   if(size!==+len[0])throw Error("Truncated body");
   return Buffer.concat(chunks);
  }finally{clearTimeout(timer);}
 }
 const unavailable={error:"Inference unavailable; check the local reference service."};
 async function handle(req,reply){
  if(!authorized(req))return reply(401,{error:"Unauthorized"});
  const health=req.url==="/api/v1/inference/health",generate=req.url==="/api/v1/inference/generate";
  if(!(health&&req.method==="GET"||generate&&req.method==="POST"))return reply(405,{error:"Method not allowed"});
  if(uncertain)return reply(503,{error:"Previous upstream state uncertain; restart both local services before retrying."});
  if(busy)return reply(429,{error:"Inference busy; retry after the current request."});
  busy=true;
  try{
   let body;
   if(generate){try{body=await collect(req);}catch{return reply(400,{error:"Invalid request framing"});}}
   const result=await upstream(req.method,health?"/health":"/v1/generate",body);
   if(health){
    return result.status===200&&result.data?.ready===true&&result.data?.mode==="resident-reference"
     ?reply(200,{ready:true,mode:"resident-reference"}):reply(503,unavailable);
   }
   if(result.status===400)return reply(400,{error:"Unsupported request, reserved markers or context exceeded."});
   if(result.status!==200)return reply(503,unavailable);
   const d=result.data;
   if(!d||d.resident!==true||d.classification!=="unqualified-resident-reference"||!["smollm-chatml","raw-text"].includes(d.prompt_format)||typeof d.text!=="string"||!["eos","length"].includes(d.finish_reason)||!Array.isArray(d.tokens)||d.tokens.length<1||d.tokens.length>256||!d.tokens.every(n=>Number.isSafeInteger(n)&&n>=0)||!Number.isSafeInteger(d.prompt_tokens)||d.prompt_tokens<1||d.prompt_tokens>4096||!Number.isFinite(d.prefill_and_generate_seconds)||d.prefill_and_generate_seconds<0)throw Error("Invalid inference response");
   return reply(200,{text:d.text,finish_reason:d.finish_reason,generated_tokens:d.tokens.length,prompt_tokens:d.prompt_tokens,seconds:d.prefill_and_generate_seconds,prompt_format:d.prompt_format});
  }catch{
   // A transport failure may leave the serial native worker running. Do not retry
   // or queue another generation until the operator restarts both services.
   if(generate)uncertain=true;
   return reply(503,unavailable);
  }finally{busy=false;}
 }
 return {handle};
}
