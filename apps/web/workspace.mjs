// SPDX-License-Identifier: EUPL-1.2
const $=id=>document.getElementById(id);
function tag(name,text,cls){
 const n=document.createElement(name);if(text)n.textContent=text;if(cls)n.className=cls;return n;
}
function button(label,work){
 const b=tag("button",label);b.type="button";b.onclick=async()=>{
  b.disabled=true;
  try{await work();}catch(e){alert(e.message);}finally{b.disabled=false;}
 };return b;
}
const bytes=encoded=>Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
function encode(data){
 let binary="";
 for(let i=0;i<data.length;i+=16384)binary+=String.fromCharCode(...data.subarray(i,i+16384));
 return btoa(binary);
}
const size=n=>n<1000?n+" B":n<1e6?(n/1000).toFixed(1)+" KB":n<1e9?(n/1e6).toFixed(1)+" MB":(n/1e9).toFixed(2)+" GB";
const date=n=>new Date(n*1000).toLocaleString();
function download(name,parts){
 const a=tag("a");
 a.href=URL.createObjectURL(new Blob(parts,{type:"application/octet-stream"}));a.download=name;
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
export function workspace(show,changed){
 let token="",user=null,chat,attachment="";
 const modal=$("workspace-dialog"),body=$("workspace-body");
 $("workspace-close").onclick=()=>modal.close();
 function open(title){
  body.replaceChildren(tag("h2",title));
  if(!modal.open)modal.showModal();
 }
 async function call(op,data={},area="sandbox"){
  const headers={"Content-Type":"application/json"};
  if(token)headers.Authorization="Bearer "+token;
  const r=await fetch("/api/v1/"+area+"/"+op,{method:"POST",headers,body:JSON.stringify(data),credentials:"omit",
   cache:"no-store",redirect:"error",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(op==="finish"?310000:30000)});
  if(!r.ok){
   const msg={400:"Check the values or file format.",401:"Sign in to open this link.",403:"Access denied.",404:"Item missing, expired or revoked.",413:"Library quota exceeded.",429:"Server busy. Retry shortly."};
   const e=Error(msg[r.status]||"Request failed.");e.status=r.status;throw e;
  }
  return r.json();
 }
 const lib=(op,data)=>call(op,data,"library");
 function line(parent,title,detail){
  const row=tag("div",null,"entry workspace-row"),info=tag("div");
  info.append(tag("strong",title),tag("small",detail));row.append(info);
  const actions=tag("div",null,"actions");row.append(actions);parent.append(row);return actions;
 }
 function sharing(entry,isChat,refresh){
  open(isChat?"Share this conversation":"Share this file");
  body.append(tag("p",isChat?"Read-only access to the current questions, answers and available reply files. Later turns stay private. Check for sensitive content.":"Only this file will be shared."));
  const mode=tag("select");
  mode.append(new Option("Sign-in required · anyone with this link","authenticated"),new Option("Public · anyone with this link","public"));
  const hours=tag("input");hours.type="number";hours.min="1";hours.max="8760";hours.value="24";
  const label=tag("label","Link lifetime in hours");label.append(hours);
  body.append(mode,label,button("Create link",async()=>{
   if(mode.value==="public"&&!confirm("Allow access without signing in?"))return;
   const result=await call(isChat?"share-chat":"share",{id:entry.id,access:mode.value,hours:Number(hours.value)});
   const url=new URL("/web/",location.origin);url.hash="share="+result.secret;
   const field=tag("input");field.readOnly=true;field.value=url.href;
   open("Link ready");body.append(tag("p","Expires "+date(result.expires)+". Creating a new link revokes the previous one."),field,
    button("Copy link",async()=>{await navigator.clipboard.writeText(field.value);field.select();}));
   field.select();await refresh();
  }));
 }
 function links(actions,entry,isChat,refresh){
  actions.append(button("Share",()=>sharing(entry,isChat,refresh)));
  if(entry.access)actions.append(button("Revoke "+entry.access+" link",async()=>{
   await call(isChat?"revoke-chat":"revoke",{id:entry.id});await refresh();
  }));
 }
 async function getFile(id,secret){
  const item=await (secret?call("redeem",{id,secret}):call("download",{id}));
  download(item.name,[bytes(item.data)]);
 }
 async function view(data,request,secret){
  open(secret?"Shared conversation":"Conversation");
  async function add(page){
   for(const turn of page.turns){
    const row=tag("article");row.append(tag("small",date(turn.created)),tag("h3","You"),tag("pre",turn.question),tag("h3","Assistant"),tag("pre",turn.answer));
    if(turn.file)row.append(button("Download "+turn.name,()=>getFile(turn.file,secret)));
    body.append(row);
   }
   if(page.after){
    const next=button("Next turn",async()=>{
     const more=await request(page.after);next.remove();await add(more);
    });body.append(next);
   }
  }
  await add(data);
 }
 let pending=/^#share=([a-f0-9]{64})$/.exec(location.hash)?.[1];
 if(pending)history.replaceState(null,"",location.pathname);
 async function shared(){
  if(!pending)return;
  const secret=pending,request=after=>call("redeem",{secret,after});
  try{
   const first=await call("redeem",{secret});pending="";
   if(first.turns)return view(first,request,secret);
   open("Shared file");body.append(tag("p",first.name),button("Download",()=>download(first.name,[bytes(first.data)])));
  }catch(e){
   if(e.status===401&&!token){$("login-message").textContent=e.message;return;}
   pending="";open("Link unavailable");body.append(tag("p",e.message));
  }
 }
 async function files(before){
  const out=$("saved-files"),records=await call("list",before?{before}:{});
  if(!before)out.replaceChildren();
  out.querySelector(".more")?.remove();
  if(!records.files.length&&!before)out.append(tag("p","No temporary files."));
  for(const entry of records.files){
   const a=line(out,entry.name,date(entry.created)+" · "+size(entry.size)+" · Chat "+entry.chat.slice(0,8));
   a.append(button("Download",()=>getFile(entry.id)),button("Save to Library",async()=>{
    await lib("save",{id:entry.id});$("file-feedback").textContent=entry.name+" saved to your Library.";
   }));
   links(a,entry,false,()=>files());
   a.append(button("Delete",async()=>{
    if(confirm("Delete this file and revoke its link? The answer remains in chat history.")){await call("delete",{id:entry.id});await files();}
   }));
  }
  if(records.before){const b=button("More files",()=>files(records.before));b.className="more";out.append(b);}
 }
 async function chats(before){
  const out=$("saved-chats"),records=await call("chats",before?{before}:{});
  if(!before)out.replaceChildren();
  out.querySelector(".more")?.remove();
  if(!records.chats.length&&!before)out.append(tag("p","Your completed chats will appear here."));
  for(const entry of records.chats){
   const a=line(out,entry.title||"Conversation",date(entry.touched)+" · "+entry.id.slice(0,8));
   const request=after=>call("history",{id:entry.id,after});
   a.append(button("Read",async()=>view(await request(0),request)));
   links(a,entry,true,()=>chats());
   a.append(button("Delete",async()=>{
    if(confirm("Delete this conversation, its temporary files and all links?")){
     await call("delete-chat",{id:entry.id});if(chat===entry.id){chat=undefined;$("native-reset").click();}
     await chats();await files();
    }
   }));
  }
  if(records.before){const b=button("More chats",()=>chats(records.before));b.className="more";out.append(b);}
 }
 async function savePersonal(item){
  const writable=window.showSaveFilePicker?await (await window.showSaveFilePicker({suggestedName:item.name})).createWritable():null;
  const parts=[];
  try{
   for(let offset=0;offset<item.size;){
    const block=await lib("read",{id:item.id,offset});offset=block.offset;
    const raw=bytes(block.data);if(writable)await writable.write(raw);else parts.push(raw);
   }
   if(writable)await writable.close();else download(item.name,parts);
  }catch(e){await writable?.abort();throw e;}
 }
 async function library(before){
  const out=$("library-files"),r=await lib("list",before?{before}:{});
  $("library-usage").textContent=size(r.used)+" of "+r.gb+" GB used · "+size(r.reserved)+" reserved for uploads";
  $("library-meter").max=r.gb*1e9;$("library-meter").value=r.used+r.reserved;
  if(!before)out.replaceChildren();
  out.querySelector(".more")?.remove();
  if(!r.files.length&&!before)out.append(tag("p","Upload a file or save a reply from Artifacts."));
  for(const item of r.files){
   const a=line(out,item.name,size(item.size)+" · "+date(item.created));
   a.append(button("Download",()=>savePersonal(item)));
   if(/\.(txt|md|csv|json|html|log|pdf|docx|pptx|xlsx|odt|odp|ods)$/i.test(item.name)){
    a.append(button("Use in chat",async()=>{
     const preview=await lib("context",{id:item.id});
     open("Select context for the next turn");
     const area=tag("textarea");area.value=preview.text;area.rows=10;
     body.append(tag("p","Review and trim the extracted text. The model accepts up to 16 KiB including history. Only this selection will be attached."),area,button("Attach",()=>{
      if(!area.value.trim()||new TextEncoder().encode(area.value).length>12000)throw Error("Choose up to 12,000 bytes of text.");
      attachment=area.value;$("attached-name").textContent=item.name;$("attached").hidden=false;
      modal.close();show("chat");
     }));
    }));
   }
   a.append(button("Delete",async()=>{
    if(confirm("Delete "+item.name+" from your Library?")){await lib("delete",{id:item.id});detach();await library();}
   }));
  }
  if(r.before){const b=button("More files",()=>library(r.before));b.className="more";out.append(b);}
 }
 async function upload(file){
  const status=$("library-progress");
  const {id,block}=await lib("begin",{name:file.name,size:file.size});
  try{
   for(let offset=0;offset<file.size;){
    const data=encode(new Uint8Array(await file.slice(offset,offset+block).arrayBuffer()));
    offset=(await lib("append",{id,offset,data})).offset;
    status.textContent=Math.floor(100*offset/file.size)+"% uploaded";
   }
   await lib("finish",{id});status.textContent="Saved "+file.name;
  }catch(e){await lib("delete",{id}).catch(()=>{});throw e;}
 }
 function detach(){attachment="";$("attached").hidden=true;}
 $("detach").onclick=detach;
 $("library-upload").onchange=async e=>{
  const input=e.target;input.disabled=true;
  try{for(const f of input.files)await upload(f);await library();}
  catch(err){$("library-progress").textContent=err.message;}
  finally{input.disabled=false;input.value="";}
 };
 async function settings(){
  const p=await call("policy");$("purge-days").value=p.days;$("purge-gb").value=p.gb;
  $("sandbox-used").textContent=size(p.used)+" used across this server.";
 }
 $("sandbox-policy").onsubmit=async e=>{
  e.preventDefault();
  if(!confirm("Apply these limits now? Expired and excess files will be deleted."))return;
  try{const p=await call("configure",{days:Number($("purge-days").value),gb:Number($("purge-gb").value)});
   $("sandbox-used").textContent=size(p.used)+" used · "+p.removed+" sandboxes cleared.";
  }catch(err){$("sandbox-used").textContent=err.message;}
 };
 async function plugins(){
  const r=await call("plugins"),out=$("runtime-plugins");out.replaceChildren(tag("h2","Server plugins"));
  for(const id of ["rag","mcp"]){
   const a=line(out,id.toUpperCase(),!r.installed[id]?"Package missing":r[id]?"Enabled":"Disabled");
   if(user.role==="admin"&&(r.installed[id]||r[id])){
    const b=button(r[id]?"Disable":"Enable",async()=>{
     await call("plugin-set",{name:id,enabled:!r[id]});await changed();await plugins();
    });b.id="enable-"+id;a.append(b);
   }
  }
  out.append(tag("p","Knowledge is available while at least one consumer is enabled. Disabling a plugin preserves documents."));
 }
 async function page(id){
  if(!token)return;
  try{
   if(id==="library")await library();
   if(id==="artifacts"){await chats();await files();}
   if(id==="settings"&&user.role==="admin")await settings();
   if(id==="plugins")await plugins();
  }catch(e){$("notice").textContent=e.message;}
 }
 return {page,shared,reset(){chat=undefined;detach();},current:()=>chat,context:()=>attachment,
  async original(source){
   const parts=[];
   for(let offset=0;;){
    const block=await call("original",{id:source.id,offset},"knowledge");
    if(block.sha!==source.original_sha256)throw Error("Source changed.");
    parts.push(bytes(block.data));offset=block.offset;if(offset===block.size)break;
   }
   download(source.id+"."+({web:"bin",text:"txt"}[source.source_format]||source.source_format),parts);
  },
  async login(key,account){
   token=key;user=account;
   $("runtime-plugins").hidden=$("server-files").hidden=$("library-shortcut").hidden=false;
   $("server-settings").hidden=account.role!=="admin";
   document.querySelector('#nav [data-page="library"]').hidden=false;
   await shared();
  },
  complete(result,row){
   detach();
   if(result.file){
    chat=result.file.chat;const strip=tag("div",null,"actions");
    strip.append(button("Download",()=>getFile(result.file.id)),button("Save to Library",async()=>{
     await lib("save",{id:result.file.id});strip.append(tag("small","Saved"));
    }),button("Share chat",()=>sharing({id:chat},true,()=>chats())));
    row.append(strip);
   }else if(result.storage_error)row.append(tag("small","Server could not save this response. Start a new conversation."));
  }};
}
