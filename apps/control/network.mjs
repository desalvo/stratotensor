// SPDX-License-Identifier: EUPL-1.2
import {BlockList,isIPv4} from "node:net";
import {readFileSync,writeFileSync,renameSync,unlinkSync} from "node:fs";
import {join} from "node:path";
import {randomUUID} from "node:crypto";

export function externalName(input){
 if(input==="")return "";
 if(typeof input!=="string"||input.length>270||!/^https:\/\/[a-z0-9.-]+(?::[0-9]{1,5})?\/?$/i.test(input))
  throw Error("Expected an HTTPS origin");
 const url=new URL(input);
 if(url.port==="0"||url.hostname.length>253||url.hostname==="0.0.0.0"||
    !url.hostname.split(".").every(x=>/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(x))||
    url.hostname!==input.slice(8).split(/[/:]/)[0].toLowerCase())throw Error("Invalid external name");
 return url.origin;
}
function peers(value){
 const list=new BlockList();
 if(value)for(const item of value.split(",")){
  const [ip,bits,...extra]=item.trim().split("/");
  if(!isIPv4(ip)||extra.length||bits!==undefined&&!/^(?:[1-9]|[12]\d|3[0-2])$/.test(bits))throw Error("Invalid IPv4 peer or prefix");
  list.addSubnet(ip,Number(bits??32));
 }
 return ip=>isIPv4(ip)&&list.check(ip);
}
export function networkPolicy(port,store,env={}){
 const bind=env.STRATO_BIND||"127.0.0.1";
 if(!isIPv4(bind))throw Error("STRATO_BIND requires an IPv4 address");
 const trusted=peers(env.STRATO_TRUSTED_PROXIES),direct=peers(env.STRATO_ALLOWED_CLIENTS);
 const cert=env.STRATO_TLS_CERT,key=env.STRATO_TLS_KEY;
 if(Boolean(cert)!==Boolean(key))throw Error("Set both TLS certificate and key");
 const tls=cert?{cert:readFileSync(cert),key:readFileSync(key),minVersion:"TLSv1.2"}:null;
 if(bind!=="127.0.0.1"&&!(tls?env.STRATO_ALLOWED_CLIENTS:env.STRATO_TRUSTED_PROXIES))
  throw Error("Set allowed clients for TLS or trusted proxies for HTTP");
 const file=store&&join(store,"studio-origin.json");
 let saved="";
 if(file)try{saved=externalName(JSON.parse(readFileSync(file,"utf8")).origin);}catch(err){if(err.code!=="ENOENT")throw err;}
 const override=env.STRATO_EXTERNAL_URL!==undefined;
 let origin=override?externalName(env.STRATO_EXTERNAL_URL):saved;
 function settings(){return {origin,locked:override,bind,port,tls:!!tls,proxies:env.STRATO_TRUSTED_PROXIES||"",clients:env.STRATO_ALLOWED_CLIENTS||""};}
 function update(input){
  if(override||!file)throw Error("Managed by operator");
  const next=externalName(input),tmp=file+"."+randomUUID();
  try{
   writeFileSync(tmp,JSON.stringify({origin:next})+"\n",{mode:0o600,flag:"wx"});
   renameSync(tmp,file);
  }finally{try{unlinkSync(tmp);}catch{}}
  origin=next;
  return settings();
 }
 function accept(req){
  const ip=req.socket.remoteAddress,h=req.headersDistinct,hosts=h.host||[],proto=h["x-forwarded-proto"];
  if(hosts.length!==1||h.forwarded||h["x-forwarded-host"]||h["x-forwarded-port"])return "";
  const host=hosts[0].toLowerCase();
  if(!proto&&ip==="127.0.0.1"&&["localhost:"+port,"127.0.0.1:"+port].includes(host))
   return (tls?"https":"http")+"://"+host;
  if(!origin||"https://"+host!==origin)return "";
  if(tls)return !proto&&direct(ip)?origin:"";
  return trusted(ip)&&proto?.length===1&&proto[0]==="https"?origin:"";
 }
 return {bind,tls,settings,update,accept};
}
