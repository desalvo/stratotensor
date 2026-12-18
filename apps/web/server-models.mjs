// SPDX-License-Identifier: EUPL-1.2
const $=id=>document.getElementById(id);
export function serverModels(show,reset,active){
 let token="",admin=false,catalog=null,pending=false;
 const chat=$("chat-engine"),bench=$("bench-engine");
 const controls=["chat","bench"];
 const profile=area=>({model:$(area+"-engine").value,threads:Number($(area+"-threads").value)});
 async function call(data){
  const res=await fetch("/api/v1/server/models",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
    body:JSON.stringify(data),credentials:"omit",redirect:"error",cache:"no-store",signal:AbortSignal.timeout(245000)});
  if(!res.ok)throw Error(({401:"Please sign in again.",403:"Administrator access required.",429:"Server busy. Retry when the current request finishes.",503:"Could not load or verify this model. Check storage, network access and server logs."})[res.status]||"Model service unavailable.");
  return res.json();
 }
 function lock(value){
  pending=value;
  for(const node of document.querySelectorAll("#server-models button,#run-benchmark,#bench-engine,#bench-threads"))node.disabled=value;
 }
 function choose(id){
  if(active())return;
  chat.value=id;
  reset();show("chat");
  $("native-prompt").focus();
 }
 function render(data){
  catalog=data;
  for(const area of controls){
   const select=$(area+"-engine"),threads=$(area+"-threads");
   const before=select.value,n=threads.value;
   select.replaceChildren(...data.models.filter(m=>m.installed).map(m=>new Option(m.id,m.id)));
   select.value=[...select.options].some(o=>o.value===before)?before:data.default;
   threads.replaceChildren(...(data.threads?Array.from({length:8},(_,i)=>new Option(String(i+1),String(i+1))):[new Option("GPU · automatic","0")]));
   threads.value=n||String(data.threads);
   $(area+"-profile").hidden=false;
   threads.parentElement.hidden=!data.threads;
  }
  const list=$("engine-list");list.replaceChildren();
  for(const model of data.models){
   const row=document.createElement("div");row.className="entry";
   const info=document.createElement("div"),name=document.createElement("strong"),status=document.createElement("small");
   name.textContent=model.id;name.style.overflowWrap="anywhere";
   status.textContent=model.installed?"Installed":admin?"Available from Hugging Face":"Ask an administrator to install";
   info.append(name,status);row.append(info);
   const actions=document.createElement("div");actions.className="actions";
   const button=(label,fn)=>{const b=document.createElement("button");b.type="button";b.textContent=label;b.onclick=fn;actions.append(b);};
   if(model.installed){
    button("New chat",()=>{
     if(active()){$("engine-message").textContent="Finish generation first.";return;}
     if($("native-history").childElementCount&&!confirm("Start a new chat?"))return;
     choose(model.id);
    });
    button("Benchmark",()=>{bench.value=model.id;show("benchmarks");});
   }else if(admin)button("Download to server",async()=>{
    if(pending||!confirm("Download "+model.id+" from "+model.source+" to shared server storage? Review the model license before use."))return;
    lock(true);$("engine-message").textContent="Downloading and checking SHA-256 · "+model.id;
    try{render(await call({action:"download",model:model.id}));$("engine-message").textContent="Verified and installed · "+model.id;}
    catch(e){$("engine-message").textContent=e.message;}finally{lock(false);}
   });
   const link=document.createElement("a");link.href="https://huggingface.co/"+model.source;link.target="_blank";link.rel="noopener noreferrer";link.textContent="Model card";
   actions.append(link);row.append(actions);list.append(row);
  }
 }
 $("run-benchmark").onclick=async()=>{
  if(pending)return;
  lock(true);const status=$("bench-result"),spec=profile("bench");
  status.textContent="Loading model and measuring generation…";
  try{
   const r=await call({action:"benchmark",profile:spec});
   status.textContent=r.rate.toFixed(2)+" tokens/s · "+r.tokens+" generated in "+r.seconds.toFixed(3)+" s · "+r.promptTokens+" input tokens";
   const item=document.createElement("li");item.textContent=r.model+" · "+(r.threads?r.threads+" CPU threads":r.backend)+" · "+status.textContent;
   $("bench-runs").prepend(item);
   if($("bench-runs").children.length>10)$("bench-runs").lastChild.remove();
  }catch(e){status.textContent=e.message;}finally{lock(false);}
 };
 $("chat-benchmark").onclick=()=>{
  bench.value=chat.value;
  $("bench-threads").value=$("chat-threads").value;
  show("benchmarks");
 };
 let prior="";
 chat.onfocus=()=>{prior=chat.value;};
 chat.onchange=()=>{
  if($("native-history").childElementCount&&!confirm("Switch models and start a new chat?")){chat.value=prior;return;}
  prior=chat.value;
  if($("native-history").childElementCount)reset();
 };
 async function refresh(){
  if(!token||pending)return;
  lock(true);
  try{render(await call({action:"list"}));$("engine-message").textContent="";}
  catch(e){$("engine-message").textContent=e.message;}finally{lock(false);}
 }
 $("engine-reload").onclick=refresh;
 return {async login(key,user){token=key;admin=user.role==="admin";$("server-models").hidden=false;await refresh();},
  selected:()=>catalog?profile("chat"):null};
}
