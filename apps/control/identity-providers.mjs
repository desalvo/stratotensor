// SPDX-License-Identifier: EUPL-1.2
import {createPublicKey,createHash,randomBytes,verify} from "node:crypto";
import {open} from "node:fs/promises";
import {constants} from "node:fs";
import {isAbsolute} from "node:path";

const random=()=>randomBytes(32).toString("hex");
function check(ok){if(!ok)throw Error("Invalid identity configuration or response");}
function endpoint(value){
 const url=new URL(value);
 check(url.protocol==="https:"&&!url.username&&!url.password&&!url.hash&&!url.search);
 return value;
}
export async function loadProviders(path){
 if(!path)return {};
 check(isAbsolute(path));
 const fd=await open(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const s=await fd.stat();
  check(s.isFile()&&s.uid===process.getuid()&&!(s.mode&0o077)&&s.size<=65536);
  return JSON.parse(await fd.readFile("utf8"));
 }finally{await fd.close();}
}
const oauth={
 github:{authorization:"https://github.com/login/oauth/authorize",token:"https://github.com/login/oauth/access_token",profile:"https://api.github.com/user"},
 facebook:{authorization:"https://www.facebook.com/dialog/oauth",token:"https://graph.facebook.com/oauth/access_token",profile:"https://graph.facebook.com/me"}
};
export function validateProviders(config){
 check(config&&typeof config==="object"&&!Array.isArray(config)&&Object.keys(config).length<=16);
 const plugins=Object.create(null);
 for(const [id,p] of Object.entries(config)){
  check(/^[a-z0-9][a-z0-9_.-]{0,63}$/.test(id)&&id!=="local"&&p);
  if(p.type==="ldap"){
   check(/^ldaps:\/\/[a-z0-9.-]+(:\d{1,5})?$/i.test(p.url)&&typeof p.dn==="string"&&p.dn.split("{uid}").length===2&&!/[\r\n\0]/.test(p.dn)&&(!p.ca||isAbsolute(p.ca)));
   plugins[id]={type:p.type,url:p.url,dn:p.dn,ca:p.ca};
   continue;
  }
  check(["oidc","github","facebook"].includes(p.type)&&
        [p.clientId,p.clientSecret].every(x=>typeof x==="string"&&x.trim()&&!/^replace$/i.test(x.trim())));
  if(p.type==="oidc")for(const key of ["authorization","issuer","token","jwks"])endpoint(p[key]);
  plugins[id]={type:p.type};
 }
 return plugins;
}
async function json(url,options={}){
 const r=await fetch(url,{...options,redirect:"error",signal:AbortSignal.timeout(7000),
  headers:{Accept:"application/json",...options.headers}});
 check(r.ok);
 const chunks=[];let size=0;
 for await(const chunk of r.body){size+=chunk.length;check(size<=262144);chunks.push(chunk);}
 return JSON.parse(Buffer.concat(chunks).toString());
}
export function subjectOf(jwt,keys,p,nonce,now=Math.floor(Date.now()/1000)){
 const parts=jwt.split(".");
 check(parts.length===3&&parts.every(x=>/^[\w-]+$/.test(x)));
 const [h,b,s]=parts,decode=x=>JSON.parse(Buffer.from(x,"base64url").toString());
 const head=decode(h);
 check(head.alg==="RS256"&&!head.crit&&typeof head.kid==="string");
 const matching=keys.filter(k=>k.kty==="RSA"&&k.kid===head.kid&&(!k.use||k.use==="sig")&&(!k.alg||k.alg==="RS256"));
 check(matching.length===1);
 const key=createPublicKey({key:matching[0],format:"jwk"});
 check(key.asymmetricKeyDetails.modulusLength>=2048&&verify("sha256",Buffer.from(h+"."+b),key,Buffer.from(s,"base64url")));
 const c=decode(b),aud=[c.aud].flat();
 check(c.iss===p.issuer&&aud.includes(p.clientId)&&((aud.length===1&&c.azp===undefined)||c.azp===p.clientId)&&
       c.nonce===nonce&&Number.isFinite(c.exp)&&c.exp>now&&Number.isFinite(c.iat)&&c.iat<=now+60&&c.iat>=now-360&&
       (c.nbf===undefined||c.nbf<=now)&&typeof c.sub==="string"&&c.sub.length>0);
 return c.sub;
}
async function exchange(p,transaction,code){
 const oidc=p.type==="oidc",urls=oidc?p:oauth[p.type];
 const body=new URLSearchParams({client_id:p.clientId,client_secret:p.clientSecret,code,
  grant_type:"authorization_code",redirect_uri:transaction.redirect});
 if(p.type!=="facebook")body.set("code_verifier",transaction.verifier);
 const tokens=await json(urls.token,{method:"POST",body});
 if(oidc)return subjectOf(tokens.id_token,(await json(p.jwks)).keys,p,transaction.nonce);
 check(typeof tokens.access_token==="string"&&tokens.access_token);
 const user=await json(urls.profile,{headers:{Authorization:"Bearer "+tokens.access_token}});
 check((typeof user.id==="string"||Number.isSafeInteger(user.id))&&/^[1-9][0-9]*$/.test(user.id));
 return String(user.id);
}

export function federation(config){
 const transactions=new Map(),grants=new Map();
 function put(map,item,ttl){
  for(const [k,v] of map)if(v.until<=Date.now())map.delete(k);
  check(map.size<128);
  const key=random();map.set(key,{...item,until:Date.now()+ttl});return key;
 }
 function take(map,key){
  const item=map.get(key);map.delete(key);
  check(item&&item.until>Date.now());return item;
 }
 async function handle(req,res,reply){
  try{
   const origin=req.studioOrigin||"http://"+req.headers.host,url=new URL(req.url,origin);
   const [,op,id]=url.pathname.match(/^\/api\/v1\/account\/(start|callback)\/([a-z0-9_.-]+)$/)||[];
   check(req.method==="GET"&&url.origin===origin&&Object.hasOwn(config,id)&&config[id].type!=="ldap");
   const p=config[id],path="/api/v1/account/callback/"+id,redirect=origin+path;
   const cookie="strato_"+id,attributes="; Path="+path+"; HttpOnly; SameSite=Lax"+(origin.startsWith("https:")?"; Secure":"");
   if(op==="start"){
    const nonce=random(),verifier=random(),browser=random();
    const state=put(transactions,{id,nonce,verifier,browser,redirect},300000);
    const target=new URL((p.type==="oidc"?p:oauth[p.type]).authorization);
    const q=target.searchParams;
    q.set("response_type","code");q.set("client_id",p.clientId);q.set("redirect_uri",redirect);q.set("state",state);
    if(p.type!=="facebook"){
     q.set("code_challenge_method","S256");q.set("code_challenge",createHash("sha256").update(verifier).digest("base64url"));
    }
    if(p.type==="oidc"){q.set("nonce",nonce);q.set("scope","openid");}
    res.setHeader("Set-Cookie",cookie+"="+browser+attributes+"; Max-Age=300");
    res.writeHead(302,{Location:target.href});return res.end();
   }
   const t=take(transactions,url.searchParams.get("state")),code=url.searchParams.get("code");
   check(t.id===id&&t.redirect===redirect&&code&&req.headers.cookie?.split(/;\s*/).includes(cookie+"="+t.browser));
   res.setHeader("Set-Cookie",cookie+"="+attributes+"; Max-Age=0");
   const subject=await exchange(p,t,code);
   const grant=put(grants,{provider:id,subject},60000),nonce=random();
   res.setHeader("Content-Type","text/html; charset=utf-8");
   res.setHeader("Content-Security-Policy","default-src 'none'; script-src 'nonce-"+nonce+"'; frame-ancestors 'none'; base-uri 'none'");
   res.end('<p>One-time CLI grant (60 seconds)</p><code>'+grant+'</code><script nonce="'+nonce+'">if(opener){opener.postMessage({grant:"'+grant+'"},location.origin);window.close()}</script>');
  }catch{return reply(401,{error:"External sign-in failed"});}
 }
 return {handle,redeem(key){const {provider,subject}=take(grants,key);return {provider,subject};}};
}
