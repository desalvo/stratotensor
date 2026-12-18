// SPDX-License-Identifier: EUPL-1.2
import test from "node:test";
import assert from "node:assert/strict";
import {mkdtempSync,rmSync,statSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {networkPolicy,externalName} from "./network.mjs";
const origin="https://studio.example.org:9443";
const env={STRATO_BIND:"0.0.0.0",STRATO_TRUSTED_PROXIES:"10.5.0.0/24"};
function request(ip,host="studio.example.org:9443",extra={"x-forwarded-proto":["https"]}){
 return {socket:{remoteAddress:ip},headersDistinct:{host:[host],...extra}};
}
test("Only explicit HTTPS origins and bounded peer ranges",()=>{
 assert.equal(externalName("https://AI.example.org:443/"),"https://ai.example.org");
 for(const bad of ["http://studio.example.org","https://bad@ai","https://ai/path","https://ai?","https://ai#","https://ai:0","https://*.test","https://127.1","https://0.0.0.0"])assert.throws(()=>externalName(bad));
 for(const bad of ["","0.0.0.0/0","10.0.0.0/33","*"])assert.throws(()=>networkPolicy(8765,null,{...env,STRATO_TRUSTED_PROXIES:bad}));
 assert.throws(()=>networkPolicy(8765,null,{STRATO_TLS_KEY:"key"}));
});
test("Persist, reload, pin and revoke the public name",t=>{
 const dir=mkdtempSync(join(tmpdir(),"studio-policy-"));
 t.after(()=>rmSync(dir,{recursive:true,force:true}));
 const p=networkPolicy(8765,dir,env),peer="10.5.0.99";
 assert.equal(p.accept(request(peer)),"");
 assert.equal(p.accept(request("127.0.0.1","localhost:8765",{})),"http://localhost:8765");
 p.update(origin);
 assert.equal(statSync(join(dir,"studio-origin.json")).mode&0o777,0o600);
 const active=networkPolicy(8765,dir,env);
 assert.equal(active.accept(request(peer)),origin);
 assert.equal(active.accept(request("10.5.1.1")),"");
 assert.equal(active.accept(request(peer,"localhost:8765",{})),"");
 assert.equal(active.accept(request(peer,"wrong.example.org")),"");
 for(const headers of [{},{"x-forwarded-proto":["http"]},{"x-forwarded-proto":["https","http"]},{"x-forwarded-proto":["https"],"x-forwarded-host":["evil"]}])
  assert.equal(active.accept(request(peer,undefined,headers)),"");
 const locked=networkPolicy(8765,dir,{...env,STRATO_EXTERNAL_URL:""});
 assert.throws(()=>locked.update(origin));
 assert.equal(locked.accept(request(peer)),"");
 active.update("");
 assert.equal(networkPolicy(8765,dir,env).accept(request(peer)),"");
});

import {execFileSync} from "node:child_process";
import https from "node:https";
test("Direct TLS verifies the server certificate and the socket peer",async t=>{
 const dir=mkdtempSync(join(tmpdir(),"studio-tls-"));
 t.after(()=>rmSync(dir,{recursive:true,force:true}));
 const cert=join(dir,"test.crt"),key=join(dir,"test.key");
 execFileSync("openssl",["req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=studio.example.org","-addext","subjectAltName=DNS:studio.example.org","-keyout",key,"-out",cert],{stdio:"ignore"});
 const p=networkPolicy(8765,dir,{STRATO_BIND:"0.0.0.0",STRATO_ALLOWED_CLIENTS:"127.0.0.1",STRATO_TLS_CERT:cert,STRATO_TLS_KEY:key});
 p.update(origin);
 const server=https.createServer(p.tls,(req,res)=>{res.statusCode=p.accept(req)?200:403;res.end();});
 await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
 t.after(()=>server.close());
 const get=extra=>new Promise((resolve,reject)=>https.get({hostname:"127.0.0.1",port:server.address().port,ca:p.tls.cert,servername:"studio.example.org",headers:{Host:"studio.example.org:9443",...extra}},r=>{r.resume();resolve(r.statusCode);}).on("error",reject));
 assert.equal(await get({}),200);
 assert.equal(await get({"X-Forwarded-Proto":"https"}),403);
 assert.equal(p.accept(request("10.0.0.3",undefined,{})),"");
});
