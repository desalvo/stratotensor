// SPDX-License-Identifier: EUPL-1.2
import {clipPanel,maxBytes,readVerified} from "./audio-clip.mjs";
import {trainingPanel} from "./training.mjs";
import {citationReview} from "../shared/citations.mjs";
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
async function verifiedFile(item){
 const raw=bytes(item.data);
 const digest=await crypto.subtle.digest("SHA-256",raw);
 const hex=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
 if(hex!==item.sha)throw Error("Download failed verification.");
 download(item.name,[raw]);
}
function download(name,parts){
 const a=tag("a");
 a.href=URL.createObjectURL(new Blob(parts,{type:"application/octet-stream"}));a.download=name;
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
export function workspace(show,changed,stageClip){
 let token="",user=null,chat,attachment="",documentsEnabled=false;
 const modal=$("workspace-dialog"),body=$("workspace-body");
 $("workspace-close").onclick=()=>modal.close();
 let disposeClip,clipRequest=0;
 function closeClip(){
  clipRequest++;disposeClip?.();disposeClip=undefined;
 }
 modal.addEventListener("close",()=>{if(!modal.open)closeClip();});
 function open(title){
  closeClip();
  body.replaceChildren(tag("h2",title));
  if(!modal.open)modal.showModal();
 }
 async function call(op,data={},area="sandbox"){
  const headers={"Content-Type":"application/json"};
  if(token)headers.Authorization="Bearer "+token;
  const r=await fetch("/api/v1/"+area+"/"+op,{method:"POST",headers,body:JSON.stringify(data),credentials:"omit",
   cache:"no-store",redirect:"error",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(op==="finish"?310000:30000)});
  if(!r.ok){
   const msg={400:"Check the values or file format.",401:"Sign in to open this link.",403:"Access denied.",404:"Item missing, expired or revoked.",413:"Library quota exceeded.",422:"Unsupported text or document limit reached. Try one reply, a shorter title or an editable format.",424:"PDF text extraction requires Poppler on the server.",429:"Server busy. Retry shortly."};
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
 let memoryMode="off",paused=false,editing="",count=0,limit=64,memoryPending=false;
 function memoryStatus(){
  $("memory-pause").hidden=memoryMode==="off";
  $("memory-pause").setAttribute("aria-pressed",String(paused));
  $("memory-pause").textContent=paused?"Resume for this chat":"Pause for this chat";
  const label=memoryMode==="off"?"Off":paused?"Paused for this chat":memoryMode==="manual"?"Saved notes only":"Adaptive";
  $("memory-status").textContent=label+" · "+count+" of "+limit+" notes";
 }
 function editNote(item){
  editing=item?.id||"";
  $("memory-text").value=item?.text||"";
  $("memory-kind").value=item?.kind||"topic";
  $("memory-save").textContent=editing?"Save changes":"Add note";
  $("memory-cancel").hidden=!editing;
  if(editing)$("memory-text").focus();
 }
 async function updateMemory(op="list",data={}){
  if(memoryPending)return;
  memoryPending=true;
  $("memory-controls").disabled=$("memory-refresh").disabled=true;
  try{
   const result=await call(op,data,"memory");
   memoryMode=result.mode;count=result.items.length;limit=result.limit;
   $("memory-mode").value=memoryMode;
   if(op==="save"||op==="clear"||op==="forget"&&editing===data.id)editNote();
   const list=$("memory-list");list.replaceChildren();
   for(const item of result.items){
    const detail=(item.kind==="topic"?"Matching topic":"General preference")+
     (item.learned?" · Learned ×"+item.confirmations:" · Manual")+" · "+date(item.updated);
    const actions=line(list,item.text,detail);
    actions.append(button("Edit",()=>editNote(item)),button("Forget",async()=>{
     if(confirm("Forget this note? Messages and existing backups are unchanged."))await updateMemory("forget",{id:item.id});
    }));
   }
   $("memory-clear").disabled=count===0&&memoryMode==="off";
   $("memory-controls").disabled=false;
   memoryStatus();
  }catch(e){
   $("memory-mode").value=memoryMode;
   $("memory-controls").disabled=op==="list";
   if(op==="list"){memoryMode="off";$("memory-list").replaceChildren();$("memory-pause").hidden=true;}
   $("memory-status").textContent=({400:"Use a short, single-line note without private credentials or links.",409:"This note already exists.",413:"Memory full. Forget a note first."})[e.status]||"Memory update failed. Refresh notes.";
  }finally{memoryPending=false;$("memory-refresh").disabled=false;}
 }
 $("memory-mode").onchange=()=>updateMemory("mode",{mode:$("memory-mode").value});
 $("memory-pause").onclick=()=>{paused=!paused;memoryStatus();};
 $("memory-cancel").onclick=()=>editNote();
 $("memory-refresh").onclick=()=>updateMemory();
 $("memory-form").onsubmit=e=>{
  e.preventDefault();
  updateMemory("save",{text:$("memory-text").value,kind:$("memory-kind").value,...(editing?{id:editing}:{})});
 };
 $("memory-clear").onclick=()=>{
  if(confirm("Forget every note and turn off memory? Messages and existing backups are unchanged."))updateMemory("clear",{confirm:true});
 };
 function sharing(entry,isChat,refresh){
  open(isChat?"Share this conversation":"Share this file");
  body.append(tag("p",isChat?"Read-only access to the current questions, answers and available reply files. Later turns stay private. Check for sensitive content, including personal details repeated by the model.":"Only this file will be shared."));
  const mode=tag("select");
  mode.append(new Option("Sign-in required · anyone with this link","authenticated"),new Option("Public · anyone with this link","public"));
  const hours=tag("input");hours.type="number";hours.min="1";hours.max="8760";hours.value="24";
  const label=tag("label","Link lifetime in hours");label.append(hours);
  body.append(mode,label,button("Create link",async()=>{
   if(mode.value==="public"&&!confirm("Allow access without signing in?"))return;
   const result=await call(isChat?"share-chat":"share",{id:entry.id,access:mode.value,hours:Number(hours.value)});
   const url=new URL("/web/",result.externalOrigin||location.origin);url.hash="share="+result.secret;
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
  await verifiedFile(item);
 }
 function documents(enabled){
  documentsEnabled=enabled;
  for(const control of document.querySelectorAll(".document-export"))control.hidden=!enabled;
 }
 function exportButton(id,turn){
  const control=button(turn?"Export reply":"Export chat",()=>exportDialog(id,turn));
  control.className="document-export";control.hidden=!documentsEnabled;
  return control;
 }
 function exportDialog(id,turn){
  open(turn?"Export reply":"Export conversation");
  const title=tag("input"),format=tag("select");
  title.maxLength=80;title.required=true;title.value=turn?"Reply":"Conversation";
  title.id="export-title";format.id="export-format";
  const name=tag("label","Document title"),type=tag("label","Format");
  name.append(title);type.append(format);
  for(const [id,label] of [["pdf","PDF · Print"],["docx","DOCX · Word"],["odt","ODT · Writer"],
    ["xlsx","XLSX · Excel"],["ods","ODS · Calc"],["pptx","PPTX · PowerPoint"],["odp","ODP · Impress"],
    ["txt","TXT · Plain text"],["md","Markdown · Literal transcript"],["html","HTML · Offline page"],
    ["json","JSON · Messages"],["csv","CSV · Table"]]){
   format.append(new Option(label,id));
  }
  const hint=tag("small"),feedback=tag("p");feedback.setAttribute("role","status");
  format.onchange=()=>{
   hint.textContent=["xlsx","ods","csv"].includes(format.value)?
    (turn?"Pipe tables and tab-separated rows become text cells. Other text is split by line.":"One row per message. All cells contain literal text."):
    ["pptx","odp"].includes(format.value)?"Headings start new slides. Maximum 40 slides.":
    ["txt","md","html","json"].includes(format.value)?"UTF-8 · Text only, without attachments.":
    format.value==="pdf"?"A4 · For unsupported characters choose DOCX or ODT.":"Editable paragraphs and headings.";
  };
  format.onchange();
  const build=button("Create document",async()=>{
   if(!title.value.trim()){feedback.textContent="Enter a document title.";return;}
   feedback.textContent="Preparing document…";
   let file;
   try{file=await call("export",{id,...(turn?{turn}:{}),format:format.value,title:title.value.trim()});}
   catch(e){feedback.textContent=e.message;return;}
   if(modal.open&&build.isConnected){
    open("Document ready");
    const status=tag("p","Private temporary file · "+size(file.size));
    status.setAttribute("role","status");
    const buttons=tag("div",null,"actions");
    const save=button("Save to Library",async()=>{
     await lib("save",{id:file.id});status.textContent="Saved to your Library.";save.remove();
    });
    buttons.append(button("Download",()=>getFile(file.id)),save,
     button("Share file",()=>sharing(file,false,()=>files())));
    body.append(tag("strong",file.name),status,buttons);
   }
   if(!$("artifacts").hidden){await files();await chats();}
  });
  build.className="primary";
  body.append(tag("p",turn?"Only this answer will be exported.":"Includes all saved questions and answers in this chat at creation time."),
   name,type,hint,tag("small","Private sandbox · Up to 100 turns and 48 KiB of text. Creating a document restarts the cleanup period for this chat."),build,feedback);
 }
 async function view(data,request,secret,chatId){
  open(secret?"Shared conversation":"Conversation");
  async function add(page){
   for(const turn of page.turns){
    const row=tag("article");row.append(tag("small",date(turn.created)),tag("h3","You"),tag("pre",turn.question),tag("h3","Assistant"),tag("pre",turn.answer));
    const review=citationReview(turn.answer,turn.excerpts);
    if(review)row.append(tag("p",review.message,"citation-review "+review.status));
    if(turn.file)row.append(button("Download "+turn.name,()=>getFile(turn.file,secret)));
    if(!secret&&chatId)row.append(exportButton(chatId,turn.seq));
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
   open("Shared file");body.append(tag("p",first.name),button("Download",()=>verifiedFile(first)));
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
   const a=line(out,entry.name,date(entry.created)+" · "+size(entry.size)+" · Chat "+entry.chat.slice(0,8)+(entry.scope?" · "+entry.scope+" export":""));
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
   a.append(button("Read",async()=>view(await request(0),request,null,entry.id)),exportButton(entry.id));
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
 async function openClip(item,local){
  if(item.size>maxBytes)throw Error("Choose a WAV of at most 32 MiB.");
  const request=++clipRequest;
  const raw=local?new Uint8Array(await item.arrayBuffer()):await readVerified(item,offset=>{
   if(request!==clipRequest)throw Error("Audio selection changed.");
   return lib("read",{id:item.id,offset});
  });
  if(request!==clipRequest)return;
  open("Audio clip");
  try{
   disposeClip=clipPanel(body,item.name,raw,download,(name,text)=>{
    if(attachment)throw Error("Remove the current text attachment in Chat first.");
    attachment=text;$("attached-name").textContent=name;$("attached").hidden=false;
    modal.close();show("chat");
   },file=>{stageClip(file);modal.close();show("chat");});
  }catch(e){body.append(tag("p",e.message));}
 }
 $("clip-open").onchange=async e=>{
  const input=e.target;input.disabled=true;
  try{if(input.files[0])await openClip(input.files[0],true);}
  catch(err){$("library-progress").textContent=err.message;}
  finally{input.disabled=false;input.value="";}
 };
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
   if(/\.wav$/i.test(item.name))a.append(button("Edit clip",()=>openClip(item,false)));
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
 function renderNetwork(n){
  $("external-origin").value=n.origin;
  $("external-origin").disabled=$("network-save").disabled=n.locked;
  $("network-mode").textContent=n.bind+":"+n.port+" · "+(n.tls?"Native TLS · clients "+(n.clients||"none"):"TLS offload · trusted proxies "+(n.proxies||"none"))+
    (n.locked?" · Set by STRATO_EXTERNAL_URL":"");
  $("network-result").textContent=n.origin?"Studio address: "+n.origin+"/web/":"Local access only";
 }
 $("network-form").onsubmit=async e=>{
  e.preventDefault();
  const origin=$("external-origin").value.trim();
  if(!confirm("Changing the external address affects remote access and new share links. Apply now?"))return;
  try{
   renderNetwork(await call("network",{origin},"server"));
   $("network-result").textContent="Saved. "+$("network-result").textContent;
  }catch(err){$("network-result").textContent=err.status===400?"Use https://host[:port] without a path, query or credentials.":err.message;}
 };
 async function settings(){
  renderNetwork(await call("network",{},"server"));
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
 const training=trainingPanel({call:(op,data)=>call(op,data,"training"),show,tag,button,verifiedFile});
 async function plugins(){
  const r=await call("plugins"),out=$("runtime-plugins");out.replaceChildren(tag("h2","Server plugins"));
  for(const id of ["rag","mcp","documents","training"]){
   const a=line(out,id==="documents"?"Documents · PDF, Office, OpenDocument":id==="training"?"Training · small CPU Transformer":id.toUpperCase(),!r.installed[id]?"Package missing":r[id]?"Enabled":"Disabled");
   if(user.role==="admin"&&(r.installed[id]||r[id])){
    const b=button(r[id]?"Disable":"Enable",async()=>{
     await call("plugin-set",{name:id,enabled:!r[id]});await changed();await plugins();
    });b.id="enable-"+id;a.append(b);
   }
  }
  out.append(tag("p","Knowledge requires RAG or MCP. Documents only exports your conversations. Disabling training pauses queued and running jobs at the last saved checkpoint."));
 }
 async function page(id){
  if(!token)return;
  training.page(id);
  try{
   if(id==="library")await library();
   if(id==="artifacts"){await chats();await files();}
   if(id==="settings"&&user.role==="admin")await settings();
   if(id==="plugins")await plugins();
  }catch(e){$("notice").textContent=e.message;}
 }
 return {page,shared,documents,reset(){closeClip();chat=undefined;detach();paused=false;memoryStatus();},memory:()=>!memoryPending&&!paused&&memoryMode!=="off"?memoryMode:"",current:()=>chat,context:()=>attachment,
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
   closeClip();token=key;user=account;
   training.login();
   $("personal-memory").hidden=false;
   await updateMemory();
   $("runtime-plugins").hidden=$("server-files").hidden=$("library-shortcut").hidden=false;
   $("network-settings").hidden=$("server-settings").hidden=account.role!=="admin";
   document.querySelector('#nav [data-page="library"]').hidden=false;
   await shared();
  },
  complete(result,row){
   detach();
   if(result.file){
    if(result.memory_used!==undefined){
     const event=result.file.memory;
     row.append(tag("small",result.memory_used+" personal notes supplied"+
      (event==="full"?" · Memory full":event?" · Memory "+event:"")));
     if(event)void updateMemory();
    }
    chat=result.file.chat;const strip=tag("div",null,"actions");
    strip.append(button("Download",()=>getFile(result.file.id)),button("Save to Library",async()=>{
     await lib("save",{id:result.file.id});strip.append(tag("small","Saved"));
    }),button("Share chat",()=>sharing({id:result.file.chat},true,()=>chats())));
    if(result.file.turn)strip.append(exportButton(result.file.chat,result.file.turn));
    row.append(strip);
   }else if(result.storage_error)row.append(tag("small","Server could not save this response. Start a new conversation."));
  }};
}
