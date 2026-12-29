// SPDX-License-Identifier: EUPL-1.2
import {citationReview} from "../shared/citations.mjs";
import {serverModels} from "./server-models.mjs";
import {workspace} from "./workspace.mjs";
import {accountPanel} from "./accounts.mjs";
import {sources,hfSearchUrl,hfRepoUrl,hfFilesUrl,hfDownloadUrl,normalizeModel} from "./catalog.mjs";
import {tasks,attachmentInfo,planRequest,sourceUrl,mcpDraft,searchText} from "./workflows.mjs";
import {exportText} from "./artifact-export.mjs";
import {turnSpeed,localCredential,inferenceCall,inferenceStream} from "./inference-session.mjs";
import {numericCitationWarnings,exactRows,knowledgeCall,workbookUpload,validateSource,validateWebSource,ragPrompt,sourceRequest} from "./knowledge-session.mjs";
const $=id=>document.getElementById(id);
const pages=[["overview","⌂","Overview"],["accounts","◎","Account"],["chat","▤","Chat"],["chat-options","⚙","Chat options"],["library","▥","Library"],["models","◫","Models"],["knowledge","▱","Knowledge"],["training","⌁","Training"],["jobs","▥","Jobs"],["hardware","▦","Hardware"],["cluster","⌘","Cluster"],["agents","⊞","Agents & MCP"],["artifacts","▧","Artifacts"],["optimization","◇","Optimization"],["plugins","⊕","Plugins"],["updates","↻","Updates"],["benchmarks","↗","Benchmarks"],["settings","⚙","Settings"]];
const key="stratotensor.studio.v1";
const pluginCatalog=[["inference","LLM inference"],["hip","AMD HIP / ROCm"],["cuda","NVIDIA CUDA"],["vulkan","Vulkan"],["metal","Metal"],["npu","NPU backends"],["rag","RAG & knowledge"],["training","Foundation training"],["optimization","Model optimization"],["image","Image generation"],["video","Video generation"],["audio","Audio & music"],["artifacts","Document artifacts"],["mcp","MCP gateway"],["agents","Agent orchestration"],["cluster","Distributed compute"],["studio","Web Studio"]];
const defaults=()=>({catalog:[],jobs:[],mcp:[],deployment:{mode:"standalone",channel:"stable",plugins:{}},settings:{appearance:"dark",backend:"auto",memory:8192,context:4096,source:"hf",responseProfile:"balanced"}});
let state=defaults();
try {const saved=JSON.parse(localStorage.getItem(key));if(saved&&Array.isArray(saved.catalog)&&Array.isArray(saved.jobs)&&saved.settings) state=saved;}catch{}
if(!Array.isArray(state.mcp))state.mcp=[];
let chatFiles=[],ragSources=[];
let sheetsConfigured=false,reviewedSheet=null;
let indexToken="",indexBusy=false,indexConfigured=false,indexWebConfigured=false,indexSources=[],indexEpoch=0,ragHits=[],ragSelection=new Set();
let nativeToken="",nativeHistory=[],nativeBusy=false,nativeBlocked=false,nativeEpoch=0,nativeRequestId="",nativeStarted=false,nativeStopping=false;
let ragEnabled=false,mcpEnabled=false;
const storage=workspace(show,async()=>{
 clearRag();await refreshDevices();if(indexConfigured)await reloadPersonal();
},stageClip);
let managed=false,identity=null,inferenceEnabled=false;
const engines=serverModels(show,nativeReset,()=>nativeBusy);
const accounts=accountPanel(async(token,user)=>{
 const first=!identity;
 identity=user;indexToken=token;indexEpoch++;
 if(inferenceEnabled){
  nativeToken=token;nativeControls();
  $("native-status").textContent="Signed in as "+user.name+".";
 }
 await refreshDevices();
 if(indexConfigured)await reloadPersonal();
 if(first){
  if(inferenceEnabled){
   $("quick-chat").textContent="Open chat ↑";
   $("quick-prompt").placeholder="Write a message for your selected model…";
  }
  show("overview");
 }
 await storage.login(token,user);
 if(first&&inferenceEnabled)void engines.login(token,user);
});
async function reloadPersonal(ids){
 await indexOperation(async call=>{
  if(ids)await call("activate",{ids});
  indexSources=await call("list");clearRag();$("index-results").replaceChildren();renderIndexSources();
  return ids?"Personal RAG selection saved.":"Documents refreshed.";
 });
 $("rag-feedback").textContent=$("index-status").textContent;
}
$("rag-reload").onclick=()=>reloadPersonal();
$("rag-apply").onclick=()=>reloadPersonal([...$("rag-documents").querySelectorAll("input:checked")].map(x=>x.value));
function renderPersonal(){
 const list=$("rag-documents");list.replaceChildren();
 $("rag-feedback").textContent="";
 if(!indexSources.length)list.append(el("p","No documents available. Add a source in Knowledge."));
 for(const s of indexSources){
  const label=el("label"),check=el("input");check.type="checkbox";check.value=s.id;check.checked=s.active===true;
  label.append(check,el("span",s.label+" · "+s.id+" · "+s.owner));list.append(label);
  check.onchange=()=>{clearRag();knowledgeControls();$("rag-feedback").textContent="Save to apply your changes.";};
 }
}
function nativeControls(){
 const connected=Boolean(nativeToken);
 for(const id of ["native-credential","native-connect"])$(id).disabled=connected||nativeBusy;
 $("native-prompt").disabled=!connected||nativeBusy||nativeBlocked;
 $("native-send").disabled=!connected||nativeBusy||nativeBlocked||indexBusy;
 $("chat-device").disabled=$("chat-engine").disabled=$("chat-threads").disabled=nativeBusy;
 $("native-budget").disabled=$("reply-length").disabled=nativeBusy;
 $("media-add").disabled=!connected||nativeBusy;
 $("media-clear").disabled=nativeBusy;
 $("native-send").hidden=nativeBusy;
 $("native-stop").hidden=!nativeBusy;
 $("native-reset").disabled=!connected||nativeBusy;
 $("native-disconnect").disabled=nativeBusy||!connected;
 $("native-stop").disabled=!nativeStarted||nativeStopping||!nativeBusy;
 knowledgeControls();
 $("dash-inference").textContent=connected?"Local model conversation connected (experimental).":"Local text connection not authorized.";
}
let stagedClip;
function stageClip(file){
 if(!nativeToken||nativeBusy||nativeBlocked||!engines.inputs().includes("audio"))
  throw Error("Select an available audio model in Chat first.");
 if(file.size>3*1024**2)throw Error("Shorten the clip to 3 MiB or less for chat.");
 if(stagedClip||$("message-file").files.length||storage.context())
  throw Error("Remove the current attachment in Chat first.");
 stagedClip=file;
 $("media-name").textContent=file.name+" · current message only";
 $("media-chip").hidden=false;
}
function clearMedia(){stagedClip=undefined;$("message-file").value="";$("media-chip").hidden=true;$("media-name").textContent="";}
$("media-clear").onclick=clearMedia;
$("native-budget").oninput=()=>$("reply-length").value="custom";
$("media-add").onclick=()=>{
 const kinds=engines.inputs();
 if(!kinds.length){$("native-status").textContent="This model accepts text only. Choose an image or audio provider configured by your administrator.";return;}
 $("message-file").accept=[...(kinds.includes("image")?["image/png","image/jpeg","image/webp"]:[]),...(kinds.includes("audio")?["audio/wav","audio/mpeg",".wav",".mp3"]:[])].join(",");
 $("message-file").click();
};
$("message-file").onchange=()=>{
 stagedClip=undefined;
 const file=$("message-file").files[0];
 if(!file)return clearMedia();
 const kind=file.type.split("/")[0];
 if(!engines.inputs().includes(kind)||!file.size||file.size>3*1024**2){
  clearMedia();$("native-status").textContent="Choose a supported image or audio file up to 3 MiB.";return;
 }
 $("media-name").textContent=file.name+" · current message only";
 $("media-chip").hidden=false;
};
async function encodeMedia(file){
 const mime=({"audio/x-wav":"audio/wav","audio/mp3":"audio/mpeg"})[file.type]||file.type;
 if(!engines.inputs().includes(mime.split("/")[0])||file.size>3*1024**2)throw Error("Unsupported attachment for this model.");
 const bytes=new Uint8Array(await file.arrayBuffer());
 let raw="";
 for(let i=0;i<bytes.length;i+=16384)raw+=String.fromCharCode(...bytes.subarray(i,i+16384));
 return {mime,data:btoa(raw)};
}
$("native-prompt").onkeydown=e=>{
 if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&!matchMedia("(pointer: coarse)").matches){e.preventDefault();$("native-send").click();}
};
function nativeReset(){clearMedia();storage.reset();clearRag();nativeHistory=[];nativeBlocked=false;$("native-history").replaceChildren();$("native-prompt").value="";nativeControls();}
function nativeDisconnect(){nativeEpoch++;nativeToken="";nativeBusy=false;$("native-credential").value="";nativeReset();$("native-status").textContent="Disconnected; session text cleared.";}
function nativeTurn(role,text){const row=el("div",undefined,"native-turn");row.append(el("strong",role),el("p",text));$("native-history").append(row);$("native-history").scrollTop=$("native-history").scrollHeight;return row;}
$("native-connect").addEventListener("click",async()=>{
 if(nativeBusy||nativeToken)return;
 const token=$("native-credential").value;$("native-credential").value="";
 if(!localCredential(token)){$("native-status").textContent="Enter the 64-digit Studio credential.";return;}
 const epoch=++nativeEpoch;nativeBusy=true;nativeControls();$("native-status").textContent="Checking local inference…";
 try{
  const result=await inferenceCall("health",token);
  if(epoch!==nativeEpoch)return;
  if(result?.ready!==true||result.mode!=="resident-reference")throw Error("Local inference unavailable.");
  nativeToken=token;$("native-status").textContent=result.backend==="hip-ggml-hybrid-reference"?"Connected to the experimental HIP hybrid model (gfx1151).":"Connected to the operator-selected local model.";
 }catch(err){if(epoch===nativeEpoch)$("native-status").textContent=err.message;}
 finally{if(epoch===nativeEpoch){nativeBusy=false;nativeControls();}}
});
$("native-disconnect").addEventListener("click",nativeDisconnect);
$("native-reset").addEventListener("click",()=>{if(!nativeBusy){nativeReset();$("native-status").textContent="New conversation."; }});
$("native-stop").addEventListener("click",async()=>{
 if(!nativeStarted||nativeStopping||!nativeBusy)return;
 const id=nativeRequestId;nativeStopping=true;nativeControls();
 $("native-status").textContent="Stop requested; waiting for the native token boundary…";
 try{
  const result=await inferenceCall("cancel",nativeToken,{request_id:id});
  if(nativeRequestId===id&&nativeBusy&&result?.accepted!==true)throw Error("Stop was not acknowledged.");
 }catch{
  if(nativeRequestId===id&&nativeBusy){nativeStopping=false;nativeControls();$("native-status").textContent="Stop not acknowledged; waiting for generation to finish or retry Stop.";}
 }
});
const speed=$("chat-speed");
try{speed.checked=localStorage.getItem("strato.chatSpeed")==="1";}catch{}
function showSpeed(){
 $("native-history").classList.toggle("show-speed",speed.checked);
 for(const note of $("native-history").querySelectorAll(".turn-speed"))note.textContent=speed.checked?note.dataset.speed:"";
}
showSpeed();
speed.addEventListener("change",()=>{
 showSpeed();
 try{localStorage.setItem("strato.chatSpeed",speed.checked?"1":"0");}catch{}
});
function chooseWeather(row,lookup){
 const it=lookup.language==="it",options=el("div",undefined,"web-options");
 const message=it?"Quale località intendi?":"Which location do you mean?";
 $("native-status").textContent=message;
 row.lastChild.textContent=message;
 return new Promise(resolve=>{
  function add(name,value){
   const button=el("button",name);
   button.type="button";
   button.onclick=()=>{options.remove();resolve(value);};
   options.append(button);
  }
  for(const item of lookup.choices)add(item.label,item.id);
  add(it?"Modifica domanda":"Edit question",null);
  row.append(options);
  options.firstElementChild.focus();
  row.scrollIntoView({block:"nearest"});
 });
}
$("native-send").addEventListener("click",async()=>{
 if(!nativeToken||nativeBusy||nativeBlocked||indexBusy)return;
 const file=stagedClip||$("message-file").files[0];
 const question=$("native-prompt").value.trim();
 const prompt=question||(file?(file.type.startsWith("image/")?"Describe this image.":"Transcribe this audio."):"");
 let body,rag;try{rag=ragPrompt(prompt+(storage.context()?"\n\n[StratoTensor attachment]\n"+storage.context():""),ragHits.filter((_,i)=>ragSelection.has(i)));body=sourceRequest(nativeHistory,rag,1);}catch(err){$("native-status").textContent=err.message;return;}
 const selected=engines.selected();
 const cpuOutline=selected?.device==="cpucontext:hip:gfx1151:0";
 const outline=cpuOutline||selected?.device==="context:hip:gfx1151:0";
 if(outline&&!cpuOutline&&!confirm("Select earlier messages alongside the GPU answer? With history, local Lemonade on XDNA receives up to 320 characters from each of the six latest user turns, which may contain excerpts. Studio adds the current question and classifies it locally."))return;
 const draft=["draft:hip:gfx1151:0","prefetch:hip:gfx1151:0"].includes(selected?.device);
 if(selected?.device==="prefetch:hip:gfx1151:0"&&!confirm("Use one GPU generation with optional local FLM proposals? The NPU may receive this conversation, including context, memory and excerpts. The GPU checks proposed tokens and runs alone during cooldown."))return;
 if(selected?.device==="draft:hip:gfx1151:0"&&!confirm("Verify one answer with "+selected.model+" on the GPU and qwen3-0.6b-FLM on the local Lemonade NPU? Both receive this conversation, including context, memory and excerpts. The GPU may verify a second pass, which takes longer. If FLM is skipped or stopped after a prefix check, you receive the GPU answer."))return;
 if(selected?.device?.match(/^(openai|lemonade|ollama|llamacpp|vllm):/)&&!confirm("Send this conversation, including any attachments, memory and selected excerpts, to the configured local provider "+selected.model+"?"))return;
 if(selected)body.profile=selected;
 const epoch=nativeEpoch;nativeBusy=true;nativeStarted=false;nativeStopping=false;
 nativeRequestId=crypto.randomUUID().replaceAll("-","");nativeControls();
 $("native-status").textContent="Starting local generation…";
 const userRow=nativeTurn("You",prompt+(file?" · "+file.name:"")),answerRow=nativeTurn("Assistant","Waiting for first token…");
 if(rag.citations.length){
  const details=el("details");details.append(el("summary","Supplied excerpts ("+rag.citations.length+") — not verified model citations"));
  for(const hit of rag.citations)details.append(excerptCard(hit,hit.ref));
  userRow.append(details);
 }
 let text="",committed=false;
 try{
  if(managed&&rag.citations.length){
   const state=await (await fetch("/api/v1/status",{cache:"no-store"})).json();
   if(rag.citations.some(h=>h.method==="mcp"?!state.mcpConfigured:!state.ragConfigured)){
    clearRag();throw Error("Retrieval plugin disabled. Select excerpts again.");
   }
   const current=await knowledgeCall("list",indexToken);
   if(epoch!==nativeEpoch)return;
   if(rag.citations.some(h=>!current.some(s=>s.active===true&&s.id===h.source_id&&s.sha256===h.sha256&&s.label===h.label&&s.original_sha256===h.original_sha256&&s.source_url===h.source_url&&s.source_format===h.source_format))){
    indexSources=current;clearRag();renderIndexSources();throw Error("Access or source changed. Select excerpts again.");
   }
  }
  if(managed&&question){
   $("native-status").textContent="Checking whether sources are needed…";
   let lookup=await engines.web(question);
   if(epoch!==nativeEpoch)return;
   while(lookup.status==="clarify"&&lookup.choices?.length){
    const choice=await chooseWeather(answerRow,lookup);
    if(epoch!==nativeEpoch)return;
    if(!choice){
     $("native-status").textContent="";
     requestAnimationFrame(()=>$("native-prompt").focus());
     return;
    }
    $("native-status").textContent=answerRow.lastChild.textContent="Checking the selected location…";
    lookup=await engines.web(question,choice);
    if(epoch!==nativeEpoch)return;
   }
   if(lookup.hits.length){
    const details=el("details",undefined,"web-evidence"),excerpts=[];
    const others=[...(lookup.alternatives||[])];
    for(const {url,text} of lookup.hits){
     const u=new URL(url);
     if(!["https:","http:"].includes(u.protocol)||u.username||u.password)continue;
     try{
      const enriched=sourceRequest(nativeHistory,rag,1,[...excerpts,text]);
      body=selected?{...enriched,profile:selected}:enriched;
     }catch{others.unshift({url,text});continue;} // Keep oversized matches visible outside model context.
     excerpts.push(text);
     const anchor=link("[Web "+excerpts.length+"] "+u.hostname,u);
     details.append(anchor,el("p",text));
    }
    if(excerpts.length){
     const via={google:"Google via SearXNG",bing:"Bing via SearXNG",searxng:"SearXNG",
      duckduckgo:"DuckDuckGo",brave:"Brave Search",wikipedia:"Wikipedia","open-meteo":"Open-Meteo"}[lookup.engine];
     if(lookup.attempts?.length){
      const tried=lookup.attempts.map(x=>x.engine==="google"?"Google":"Bing").join(", ");
      details.append(el("small","Earlier attempts without usable sources · "+tried));
     }
     details.prepend(el("summary","Web sources · "+excerpts.length+(via?" · "+via+(lookup.internal?" (local)":""):"")));
    }else{
     lookup.status="context";
     details.prepend(el("summary","Web matches"));
    }
    if(others.length){
     details.append(el("strong","Other matches outside the model context"));
     for(const {url,text} of others){
      const u=new URL(url);
      if(["https:","http:"].includes(u.protocol)&&!u.username&&!u.password)
       details.append(link(u.hostname,u),el("p",text));
     }
    }
    details.open=excerpts.length>1||others.length>0;
    userRow.append(details);
   }
   const detail={forecast:"The weather service returned no verified forecast.",
    place:"Weather location unclear. Include the municipality or a nearby city.",
    challenge:"The provider returned no results (HTTP 202 or verification required).",
    rate:"Search rate limit reached. Try again later.",
    denied:"The search provider denied access.",
    blocked:"The domain policy blocks this search engine.",
    filtered:"No returned links passed local URL and domain checks.",
    temporary:"The search service is temporarily unavailable.",
    internal:"Internal SearXNG is unavailable. Check the plugin in Plugin Manager.",
    provider:"The provider returned an unexpected response.",timeout:"The web request timed out.",
    dns:"The server could not resolve the search provider.",tls:"A secure connection to the search provider failed."};
   const warning=detail[lookup.reason]||{blocked:"Web lookup skipped for privacy or source restrictions.",
    empty:"No matching public pages were readable.",unavailable:"Web search unavailable.",
    context:"No web excerpts fit this conversation."}[lookup.status];
   if(warning){
    const provider={google:"Google",bing:"Bing",duckduckgo:"DuckDuckGo",brave:"Brave Search",
     wikipedia:"Wikipedia",searxng:"SearXNG","open-meteo":"Open-Meteo"}[lookup.engine];
    let explanation=(provider?provider+" · ":"")+warning;
    if(lookup.internal&&lookup.attempts?.length){
     explanation=lookup.attempts.map(({engine,reason})=>
      (engine==="google"?"Google":"Bing")+" · "+(detail[reason]||
       (reason==="empty"?"No links returned.":"No readable pages."))).join(" ");
     if(lookup.attempts.length===1&&lookup.reason==="denied")
      explanation+=" Ask the administrator to enable "+(lookup.engine==="google"?"Bing":"Google")+" for fallback.";
    }
    userRow.append(el("small",explanation+" Answering without web evidence.","web-evidence"));
    try{
     const local=sourceRequest(nativeHistory,rag,1,[],true);
     body=selected?{...local,profile:selected}:local;
    }catch{ /* Keep the validated request at the context limit. */ }
   }
  }
  body.max_new_tokens=await engines.limit();
  if(!Number.isInteger(body.max_new_tokens)||body.max_new_tokens<1||body.max_new_tokens>1024)throw Error("Choose a limit from 1 to 1,024 in Chat options.");
  if((draft||outline)&&(body.max_new_tokens<3||file))throw Error("GPU + NPU mode needs text and at least three output tokens.");
  if(file)body.media=await encodeMedia(file);
  if(epoch!==nativeEpoch)return;
  const terminal=await inferenceStream(nativeToken,body,nativeRequestId,event=>{
   if(epoch!==nativeEpoch)return;
   if(event.type==="start"){nativeStarted=true;nativeControls();$("native-status").textContent="Prefilling on the local model…";return;}
   text=event.text;answerRow.lastChild.textContent=text||"(Awaiting text)";
   $("native-history").scrollTop=$("native-history").scrollHeight;
   if(!nativeStopping)$("native-status").textContent=event.generated_tokens+" tokens generated…";
  },storage.current(),storage.memory());
  if(epoch!==nativeEpoch)return;
  if(terminal.type==="error"&&terminal.error==="draft verification failed")throw Error("GPU decisions differed with the FLM draft. No answer saved. Switch to ggml HIP and retry.");
  if(terminal.type==="error")throw Error(terminal.error==="invalid or unsupported generation request"?"Unsupported request or model context exceeded. Shorten the chat or pause personal memory.":"Local inference unavailable.");
  if(terminal.finish_reason==="cancelled"){
   $("native-status").textContent="Generation stopped; incomplete reply discarded. You can resend or edit your message.";
   return;
  }
  answerRow.lastChild.textContent=text||"(No text returned)";
  const review=citationReview(text,rag.citations.length);
  if(review){
   const conflicts=numericCitationWarnings(text,rag.citations);
   const note=conflicts.length?el("p","A number differs from the same wording in "+conflicts.join(", ")+". Check the original excerpts. "+review.message,"citation-review unknown"):
    el("p",review.message,"citation-review "+review.status);
   note.setAttribute("role","status");answerRow.append(note);
  }
  if(managed)storage.complete(terminal,answerRow);
  turnSpeed(terminal).forEach((value,i)=>{
   const note=el("small",speed.checked?value:"","turn-speed");
   note.dataset.speed=value;
   note.title=i?"Generation rate reported by the model. n/a means no separate timing.":
    "New input includes context, sources and instructions. ≈ includes the first decision. n/a means no separate timing.";
   (i?answerRow:userRow).append(note);
  });
  nativeHistory.push({role:"user",content:prompt},{role:"assistant",content:text});committed=true;
  $("native-prompt").value="";clearRag();clearMedia();
  nativeBlocked=!text.trim()||/<\|im_(?:start|end)\|>/.test(text)||nativeHistory.length>30;
  $("native-status").textContent=terminal.finish_reason==="length"?(terminal.context_limited?"Model context full. Start a new chat.":"Output limit reached · "+terminal.generated_tokens+" tokens. Choose a longer reply or ask to continue."):nativeBlocked?"Start a new chat.":"";
  if(outline){
   const c=terminal.outline;
   const prompts=nativeHistory.filter(m=>m.role==="user").reverse();
   if(c&&c.sources.length&&c.sources.every(i=>i<=prompts.length)){
    const card=el("details");
    card.append(el("summary",(cpuOutline?"Local CPU context · ":"Local NPU context · ")+c.intent+" · selected messages"));
    card.append(el("small",cpuOutline?"The CPU ranks recent user messages by shared words. The GPU answers the full conversation.":prompts.length>1?"Studio includes the current question. The NPU selects earlier messages.":"Current question only. No NPU selection needed."));
    for(const i of c.sources){
     const excerpt=prompts[i-1].content;
     card.append(el("p",excerpt.length>180?excerpt.slice(0,180)+"…":excerpt));
    }
    if(prompts.length>1){
     const rating=el("div"),status=el("small","Were the selected messages relevant? Local review only.");
     rating.append(status);
     for(const label of ["Relevant","Partly relevant","Irrelevant"]){
      const button=el("button",label);
      button.type="button";
      button.setAttribute("aria-pressed","false");
      button.addEventListener("click",()=>{
       for(const item of rating.querySelectorAll("button"))item.setAttribute("aria-pressed",String(item===button));
       status.textContent="Your assessment · "+label+" · cleared on reset";
      });
      rating.append(button);
     }
     card.append(rating);
    }
    answerRow.append(card);
   }else{
    const reason={empty:"empty reply",size:"reply too long",json:"invalid JSON",container:"expected a list",
     count:"too many items",type:"expected integers",current:"current turn repeated",range:"unknown message",
     duplicate:"repeated message",late:"late reply"}[c?.issue];
    answerRow.append(el("small",(cpuOutline?"GPU answer · no local selection":"GPU answer · no validated NPU context selection")+(reason?" · "+reason:"")));
   }
  }
  if(terminal.draft){
   const {accepted,proposed,gpuMs,draftMs}=terminal.draft;
   const skipped={short:"short answer",late:"draft expected too late",cooldown:"recent drafts did not help"}[terminal.draft.skipReason];
   const note=el("small",terminal.draft.incremental?
    "One GPU generation · "+gpuMs.toFixed(0)+" ms · "+(proposed?
     accepted+" of "+proposed+" tokens accepted":
     ({empty:"empty FLM stream",late:"no timely proposal",prefix:"prefix not usable",short:"short reply",cooldown:"GPU only during adaptive cooldown"}[terminal.draft.skipReason]||"GPU only")):
    terminal.draft.prefetch?
    "GPU answer · "+gpuMs.toFixed(0)+" ms first pass · "+(terminal.draft.bypassed?
     ({empty:"empty FLM stream",late:"FLM missed the window",prefix:"FLM prefix differed",short:"short reply",cooldown:"FLM paused"}[terminal.draft.skipReason]||"no proposal"):
     accepted+" of "+proposed+" tokens accepted · "+draftMs.toFixed(0)+" ms extra verification"):
    terminal.draft.skipReason==="prefix"?
    "GPU answer · FLM prefix differed · "+gpuMs.toFixed(0)+" ms + "+draftMs.toFixed(0)+" ms prefix check":
    terminal.draft.bypassed?
    "GPU only · FLM skipped"+(skipped?" ("+skipped+")":"")+" · "+gpuMs.toFixed(0)+" ms"+(draftMs?" + "+draftMs.toFixed(0)+" ms verification":""):
    "Verified GPU + NPU · "+(proposed?accepted+" of "+proposed+" proposed tokens accepted":
    terminal.draft.expired?"GPU continued before FLM was ready":"no usable draft prefix")+
    " · GPU alone "+gpuMs.toFixed(0)+" ms · with FLM "+draftMs.toFixed(0)+" ms");
   answerRow.append(note);
  }
  if(terminal.reused_tokens)$("native-status").textContent+=($("native-status").textContent?" · ":"")+"ggml · "+terminal.reused_tokens+"/"+terminal.prompt_tokens+" prompt tokens reused";

 }catch(err){if(epoch===nativeEpoch)$("native-status").textContent=err.message;}
 finally{
  if(!committed){userRow.remove();answerRow.remove();}
  if(epoch===nativeEpoch){nativeBusy=false;nativeStarted=false;nativeStopping=false;nativeRequestId="";nativeControls();}
 }
});

if(!state.deployment||typeof state.deployment!=="object")state.deployment={mode:"standalone",channel:"stable",plugins:{}};
if(!state.deployment.plugins||typeof state.deployment.plugins!=="object")state.deployment.plugins={};
function notice(text){$("notice").textContent=text;}
function save(){try{localStorage.setItem(key,JSON.stringify(state));}catch{notice("Local storage unavailable; changes are session-only.");}}
function el(tag,text,cls){const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(cls)node.className=cls;return node;}
function action(text,fn){const b=el("button",text);b.type="button";b.addEventListener("click",fn);return b;}

$("exact-template").oninput=()=>{$("exact-result").textContent="";};
$("exact-form").onsubmit=e=>{
 e.preventDefault();
 const output=$("exact-result"),input=$("exact-template"),draft=input.value;
 const templates=draft.split("\n").map(line=>line.trim()).filter(Boolean);
 if(!templates.length||templates.length>16||templates.some(t=>[...t].length>180||t.split("{value}").length!==2)){
  output.textContent="Enter 1 to 16 lines of up to 180 characters with one {value} each.";return;
 }
 output.textContent="Checking active documents…";
 void indexOperation(async call=>{
  const result=await call("rag-quotes",templates.length===1?{template:templates[0]}:{templates});
  const rows=exactRows(templates,result,indexSources);
  if(input.value===draft)output.replaceChildren(...rows.map((text,i)=>el("p",rows.length===1?text:(i+1)+". "+text)));
  return "Exact lookup completed.";
 }).then(()=>{if(input.value===draft&&$("index-status").textContent!=="Exact lookup completed.")output.textContent=$("index-status").textContent;});
};
function clearRag(){
 $("exact-result").textContent="";
 ragHits=[];ragSelection.clear();$("native-rag-results").replaceChildren();
 $("native-rag-status").textContent=indexToken?"Retrieve and select excerpts for the next message.":"Connect in Knowledge first.";
}
function knowledgeControls(){
 const connected=indexConfigured&&Boolean(indexToken),busy=indexBusy||nativeBusy;
 $("persistent-knowledge").hidden=!indexConfigured;
 $("persistent-rag").hidden=!indexConfigured||!(ragEnabled||(managed&&mcpEnabled));
 $("exact-lookup").hidden=!ragEnabled;
 $("personal-rag").hidden=!managed||!connected||!indexConfigured;
 $("personal-rag").querySelector("h2").textContent=ragEnabled?"My RAG documents":"My MCP documents";
 $("personal-rag").querySelector("p").textContent=mcpEnabled?
  "Selected documents can be searched through MCP with your account. New documents start off.":
  "Choose documents for chat. Only selected excerpts go to the model.";
 for(const control of $("personal-rag").querySelectorAll("button,input"))control.disabled=busy;
 const pending=managed&&[...$("rag-documents").querySelectorAll("input")].some(x=>x.checked!==indexSources.find(s=>s.id===x.value)?.active);
 $("index-credential").disabled=connected||busy;
 $("index-connect").disabled=connected||busy;
 $("index-disconnect").disabled=!connected||busy;
 $("index-refresh").disabled=!connected||busy;
 $("index-ingest").hidden=!connected;
 $("index-search").hidden=!connected;
 $("sheet-form").hidden=!connected||!sheetsConfigured;
 for(const id of ["sheet-file","sheet-name","sheet-preview","sheet-clear","sheet-id","sheet-label"])$(id).disabled=!connected||busy||!sheetsConfigured;
 $("sheet-save").disabled=!connected||busy||!sheetsConfigured||!reviewedSheet;
 $("index-web-ingest").hidden=!connected||!indexWebConfigured;
 for(const id of ["index-web-id","index-web-label","index-web-url","index-web-save"])$(id).disabled=!connected||busy||!indexWebConfigured;
 for(const id of ["index-id","index-label","index-file","index-text","index-save","index-query","index-source","index-find"])$(id).disabled=!connected||busy;
 for(const button of $("index-sources").querySelectorAll("button"))button.disabled=!connected||busy;
 $("rag-mode-field").hidden=!managed;
 $("native-rag-mode").disabled=!connected||busy||!nativeToken;
 const selector=$("native-rag-mode");
 for(const option of selector.options){
  option.disabled=option.hidden=option.value==="mcp"?!(managed&&mcpEnabled):!ragEnabled;
 }
 if(selector.selectedOptions[0]?.disabled)selector.value=managed&&mcpEnabled&&!ragEnabled?"mcp":"keyword";
 const method=selector.value;
 $("rag-method-note").hidden=!managed||method==="keyword";
 $("rag-method-note").textContent=method==="mcp"?
  "Read-only MCP search in your active documents. Only selected excerpts are sent to the model.":method==="semantic"?
  "Local vector similarity only. Unknown terms may give no results.":
  "Combines keywords and local vectors. Inspect the matches before sharing them with the model.";
 $("native-rag-source").disabled=!connected||busy||!nativeToken;
 $("native-rag-query").disabled=!connected||busy||!nativeToken;
 $("native-rag-search").disabled=!connected||busy||!nativeToken||pending;
 $("exact-form").querySelector("button").disabled=!connected||busy||pending;
 if(pending)$("exact-result").textContent="Save the selection before searching.";
 $("native-rag-clear").disabled=busy||!ragHits.length;
 for(const check of $("native-rag-results").querySelectorAll("input"))check.disabled=!connected||busy||!nativeToken;
 $("native-send").disabled=!nativeToken||nativeBusy||nativeBlocked||indexBusy;
}
function excerptCard(hit,ref){
 const row=el("article",undefined,"rag-excerpt");
 row.append(el("strong",(ref?"["+ref+"] ":"")+hit.label+" · "+hit.source_id),el("small","Text SHA-256 "+hit.sha256+" · Unicode offsets "+hit.start+"–"+hit.end),el("p",hit.text));
 if(hit.source_format&&hit.source_format!=="text")row.append(el("small",hit.source_format.toUpperCase()+" original SHA-256 "+hit.original_sha256));
 if(hit.cosine!==undefined){
  const method=hit.bm25===null?"Semantic":"Keyword + semantic";
  row.append(el("small",method+" · cosine "+hit.cosine.toFixed(3),"rag-match"));
 }else if(hit.method==="mcp")row.append(el("small","MCP · strato_search_knowledge","rag-match"));
 else if(hit.method==="hybrid")row.append(el("small","Keyword match","rag-match"));
 if(hit.source_format==="web")row.append(el("small",hit.source_url));
 return row;
}
function searchRequest(prefix){
 const query=$(prefix+"-query").value,source_id=$(prefix+"-source").value;
 return source_id?{query,source_id}:{query};
}
$("index-source").addEventListener("change",()=>{
 $("index-results").replaceChildren();
 $("index-status").textContent="Search again to see results for this selection.";
});
$("native-rag-mode").addEventListener("change",()=>{clearRag();knowledgeControls();});
$("native-rag-query").addEventListener("input",()=>{clearRag();knowledgeControls();});
$("native-rag-source").addEventListener("change",()=>{clearRag();knowledgeControls();});

function renderSourceFilters(){
 for(const id of ["index-source","native-rag-source"]){
  const select=$(id),previous=select.value;
  const personal=managed&&id==="native-rag-source";
  const choices=personal?indexSources.filter(s=>s.active===true):indexSources;
  select.replaceChildren(new Option(personal?"All active documents":"All sources",""));
  for(const s of choices)select.add(new Option(s.label+" · "+s.id,s.id));
  if(previous&&choices.some(s=>s.id===previous))select.value=previous;
 }
}
function refreshPage(source){
 if(!indexWebConfigured||!indexToken||indexBusy||nativeBusy)return;
 if(!confirm("Fetch this page again and replace the indexed text if it changed?\n"+source.source_url))return;
 void indexOperation(async call=>{
  const result=await call("refresh-url",{id:source.id,revision:source.revision});
  if(!result.changed)return "Page unchanged.";
  clearRag();$("index-results").replaceChildren();
  indexSources=await call("list");renderIndexSources();
  return "Page updated. Review the new URL and excerpts before use.";
 });
}
function renderIndexSources(){
 $("sharing").replaceChildren();
 if(managed)renderPersonal();
 renderSourceFilters();
 const output=$("index-sources");output.replaceChildren();
 if(!indexSources.length)output.append(el("p","No persistent sources."));
 for(const source of indexSources){
  const row=el("div",undefined,"entry"),info=el("div");
  info.append(el("strong",source.label),el("small",source.id+" · "+source.size_bytes+" text bytes · SHA-256 "+source.sha256));
  if(source.source_format&&source.source_format!=="text")info.append(el("small",source.source_format.toUpperCase()+" original SHA-256 "+source.original_sha256));
  if(source.source_format==="web")info.append(el("small",source.source_url));
  const buttons=el("div",undefined,"actions");
  if(managed){
   info.append(el("small","Owner · "+source.owner+(source.owned?" · "+source.audience:" · shared with you")));
   if(source.owned&&source.original_available)buttons.append(action("Original",()=>void indexOperation(async()=>{
    await storage.original(source);return "Original downloaded.";
   })));
   if(source.owned&&identity?.role==="admin")buttons.append(action("Share",()=>void indexOperation(async call=>{
    const panel=$("sharing");panel.replaceChildren();
    await accounts.sharing(panel,source,await call("sharing",{id:source.id}),data=>void indexOperation(async call=>{
     await call("share",data);indexSources=await call("list");renderIndexSources();return "Visibility saved.";
    }));
    panel.scrollIntoView({block:"nearest"});return "Choose visibility and save.";
   })));
  }
  if((!managed||source.owned)&&source.source_format==="web"&&indexWebConfigured)buttons.append(action("Refresh page",()=>refreshPage(source)));
  row.append(info,buttons);
  if(!managed||source.owned)buttons.append(action("Delete",()=>{if(!indexBusy&&!nativeBusy&&indexToken&&confirm("Delete persistent source "+source.id+"?"))void indexOperation(async call=>{const result=await call("delete",{id:source.id});clearRag();$("index-results").replaceChildren();indexSources=await call("list");renderIndexSources();return result.deleted?"Source deleted.":"Source already absent.";});}));
  output.append(row);
 }
}
async function indexOperation(work){
 if(!indexToken||indexBusy||nativeBusy)return;
 const token=indexToken,epoch=indexEpoch;indexBusy=true;knowledgeControls();$("index-status").textContent="Working…";
 const call=async(action,body)=>{
  const data=await knowledgeCall(action,token,body);
  if(epoch!==indexEpoch)throw Error("Knowledge session changed.");
  return data;
 };
 try{const message=await work(call);if(epoch===indexEpoch)$("index-status").textContent=message;}
 catch(err){if(epoch===indexEpoch)$("index-status").textContent=err.message;}
 finally{if(epoch===indexEpoch){indexBusy=false;knowledgeControls();}}
}
function indexDisconnect(){
 originalText=null;
 clearWorkbook();indexEpoch++;indexToken="";indexBusy=false;indexSources=[];renderSourceFilters();clearRag();
 $("index-credential").value="";$("index-ingest").reset();$("index-web-ingest").reset();$("index-search").reset();$("native-rag-query").value="";$("native-rag-mode").value="keyword";
 $("index-sources").replaceChildren();$("index-results").replaceChildren();
 $("index-status").textContent="Disconnected; visible index data cleared.";knowledgeControls();
}
$("index-connect").addEventListener("click",async()=>{
 if(indexToken||indexBusy||nativeBusy)return;
 const token=$("index-credential").value;$("index-credential").value="";
 if(!localCredential(token)){$("index-status").textContent="Enter the 64-digit knowledge credential.";return;}
 const epoch=++indexEpoch;indexBusy=true;knowledgeControls();$("index-status").textContent="Checking local index…";
 try{const sources=await knowledgeCall("list",token);if(epoch!==indexEpoch)return;indexToken=token;indexSources=sources;renderIndexSources();clearRag();$("index-status").textContent="Connected to the persistent index.";}
 catch(err){if(epoch===indexEpoch)$("index-status").textContent=err.message;}
 finally{if(epoch===indexEpoch){indexBusy=false;knowledgeControls();}}
});
$("index-disconnect").addEventListener("click",indexDisconnect);
$("index-refresh").addEventListener("click",()=>void indexOperation(async call=>{indexSources=await call("list");clearRag();$("index-results").replaceChildren();renderIndexSources();return "Source list refreshed.";}));
let originalText=null;
$("index-text").addEventListener("input",()=>{originalText=null;});
$("index-file").addEventListener("change",async e=>{
 const file=e.target.files[0];e.target.value="";if(!file||!indexToken||indexBusy||nativeBusy)return;
 const epoch=indexEpoch;
 try{
  if(file.size<1||file.size>262144)throw Error("Text file exceeds the 256 KiB limit.");
  const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
  if(epoch!==indexEpoch||indexBusy||nativeBusy)return;
  originalText=text;$("index-text").value=text;if(!$("index-label").value)$("index-label").value=file.name;
  $("index-status").textContent="Text loaded locally. Review and submit to index.";
 }catch(err){if(epoch===indexEpoch)$("index-status").textContent=err.message;}
});
$("index-ingest").addEventListener("submit",e=>{
 e.preventDefault();let data;try{data=validateSource($("index-id").value,$("index-label").value,originalText??$("index-text").value);}catch(err){$("index-status").textContent=err.message;return;}
 if(indexSources.some(s=>s.id===data.id)&&!confirm("Replace persistent source "+data.id+"?"))return;
 void indexOperation(async call=>{
  const result=await call("ingest",data);originalText=null;clearRag();$("index-results").replaceChildren();e.target.reset();
  indexSources=await call("list");renderIndexSources();return result.changed?"Source indexed.":"Source already identical.";
 });
});
$("index-web-ingest").addEventListener("submit",e=>{
 e.preventDefault();if(!indexWebConfigured)return;
 let data;try{data=validateWebSource($("index-web-id").value,$("index-web-label").value,$("index-web-url").value);}catch(err){$("index-status").textContent=err.message;return;}
 if(indexSources.some(s=>s.id===data.id)&&!confirm("Replace persistent source "+data.id+"?"))return;
 void indexOperation(async call=>{
  const result=await call("ingest-url",data);clearRag();$("index-results").replaceChildren();e.target.reset();
  indexSources=await call("list");renderIndexSources();return result.changed?"Web page indexed. Inspect search excerpts before use.":"Web page already identical.";
 });
});
function forgetPreview(){
 reviewedSheet=null;
 $("sheet-review").hidden=true;
 $("sheet-text").value="";
 $("sheet-status").textContent="";
 $("sheet-save").disabled=true;
}
function clearWorkbook(){
 forgetPreview();
 $("sheet-form").reset();
}
$("sheet-clear").addEventListener("click",clearWorkbook);
$("sheet-file").addEventListener("change",()=>{
 forgetPreview();
 $("sheet-id").value="";
 $("sheet-label").value=$("sheet-file").files[0]?.name||"";
});
$("sheet-name").addEventListener("input",forgetPreview);
function sheetOperation(work){
 if(!sheetsConfigured||indexBusy||nativeBusy||!indexToken)return;
 $("sheet-status").textContent="Working…";
 const epoch=indexEpoch;
 void indexOperation(work).then(()=>{
  if(indexEpoch===epoch)$("sheet-status").textContent=$("index-status").textContent;
 });
}
$("sheet-preview").addEventListener("click",()=>{
 if(indexBusy||nativeBusy)return;
 forgetPreview();
 sheetOperation(async call=>{
  const epoch=indexEpoch;
  const payload=await workbookUpload($("sheet-file").files[0],$("sheet-name").value);
  if(indexEpoch!==epoch||!sheetsConfigured)throw Error("Session changed.");
  const result=await call("preview-sheet",payload);
  if(!sheetsConfigured)throw Error("Spreadsheet preview disabled.");
  reviewedSheet={...payload,sha256:result.sha256,original_sha256:result.original_sha256};
  $("sheet-text").value=result.text;
  $("sheet-review").hidden=false;
  return "Review all cells before indexing. No changes saved.";
 });
});
$("sheet-form").addEventListener("submit",e=>{
 e.preventDefault();
 if(!reviewedSheet)return;
 const id=$("sheet-id").value,label=$("sheet-label").value;
 if(indexSources.some(s=>s.id===id)&&!confirm("Replace persistent source "+id+"?"))return;
 sheetOperation(async call=>{
  validateSource(id,label,$("sheet-text").value);
  const result=await call("ingest-sheet",{...reviewedSheet,id,label});
  clearWorkbook();clearRag();$("index-results").replaceChildren();
  indexSources=await call("list");renderIndexSources();
  return result.changed?"Spreadsheet indexed.":"Spreadsheet already identical.";
 });
});
$("index-search").addEventListener("submit",e=>{
 e.preventDefault();void indexOperation(async call=>{
  const hits=await call("search",searchRequest("index"));
  $("index-results").replaceChildren(...hits.map(h=>excerptCard(h)));
  return hits.length?hits.length+" matching excerpts.":"No matching excerpts.";
 });
});
$("native-rag-search").addEventListener("click",()=>{
 if(!indexToken||indexBusy||nativeBusy||!nativeToken)return;
 clearRag();void indexOperation(async call=>{
  const request=searchRequest("native-rag");
  let note="";
  if(managed&&$("native-rag-mode").value==="mcp"){
   ragHits=(await call("mcp-search",request)).map(hit=>({...hit,method:"mcp"}));
   note=" · MCP · strato_search_knowledge";
  }else if(managed){
   const {hits,mode,encoder,covered}=await call("rag-search",{...request,mode:$("native-rag-mode").value});
   ragHits=hits.map(hit=>({...hit,method:mode}));
   if(mode!=="keyword"){
    note=encoder==="it-en-v1"?" · IT/EN glossary":" · Local vectors "+encoder.slice(0,12);
    if(!covered)note+=mode==="hybrid"?" · Keywords only for this query.":" · No known terms. Try Keywords.";
   }
  }else ragHits=await call("search",request);
  for(const [i,hit] of ragHits.entries()){
   const row=excerptCard(hit),label=el("label"),check=el("input");check.type="checkbox";
   check.addEventListener("change",()=>{
    if(check.checked&&ragSelection.size>=3){check.checked=false;return;}
    if(check.checked)ragSelection.add(i);else ragSelection.delete(i);
    $("native-rag-status").textContent=ragSelection.size+" selected for the next message.";
   });
   label.append(check,el("span","Include this excerpt"));row.prepend(label);$("native-rag-results").append(row);
  }
  $("native-rag-status").textContent=(ragHits.length?"Inspect and select excerpts.":"No matching excerpts.")+note;
  return "Chat retrieval completed.";
 }).then(()=>{if(!ragHits.length&&$("index-status").textContent!=="Chat retrieval completed.")$("native-rag-status").textContent=$("index-status").textContent;});
});
$("native-rag-clear").addEventListener("click",()=>{clearRag();knowledgeControls();});

function link(text,url){const a=el("a",text,"button");a.href=url.href;a.target="_blank";a.rel="noopener noreferrer";return a;}
function show(page){if(page==="knowledge"&&!indexConfigured||page==="agents"&&!mcpEnabled||page==="library"&&!identity)return;
 void storage.page(page);if(!pages.some(p=>p[0]===page))return;for(const [id,,title] of pages){$(id).hidden=id!==page;const b=$("nav").querySelector('[data-page="'+id+'"]');if(id===page){b.setAttribute("aria-current","page");$("crumb").textContent=title;}else b.removeAttribute("aria-current");}notice("");if(innerWidth<=720)setCollapsed(true);$("main").focus({preventScroll:true});window.scrollTo(0,0);}
for(const [id,icon,title] of pages){const b=action("",()=>show(id));b.dataset.page=id;b.hidden=["accounts","library","knowledge","agents"].includes(id);b.setAttribute("aria-label",title);const g=el("span",icon,"glyph");g.setAttribute("aria-hidden","true");b.append(g,el("span",title,"nav-text"));$("nav").append(b);}
document.querySelectorAll("[data-go]").forEach(b=>b.addEventListener("click",()=>show(b.dataset.go)));
function setCollapsed(value){document.documentElement.classList.toggle("collapsed",value);$("nav-toggle").setAttribute("aria-expanded",String(!value));}
$("nav-toggle").addEventListener("click",()=>setCollapsed(!document.documentElement.classList.contains("collapsed")));
function theme(value){document.documentElement.dataset.theme=value==="light"?"light":"dark";$("appearance").value=document.documentElement.dataset.theme;}
$("theme").addEventListener("click",()=>{state.settings.appearance=document.documentElement.dataset.theme==="dark"?"light":"dark";theme(state.settings.appearance);save();});
function render(){
  $("model-count").textContent=state.catalog.length;if(!identity)$("job-count").textContent=state.jobs.length;
  renderDashboard();
  const catalog=$("catalog");catalog.replaceChildren();if(!state.catalog.length)catalog.append(el("p","No catalog entries."));
  const filter=$("catalog-filter").value.trim().toLowerCase();
  state.catalog.forEach((m,i)=>{if(![m.name,m.source,m.format].some(v=>typeof v==="string"&&v.toLowerCase().includes(filter)))return;const row=el("div",undefined,"entry"),info=el("div"),buttons=el("div",undefined,"actions");info.append(el("strong",m.name),el("small",m.source+" · "+m.format+" · Metadata only"));buttons.append(action("Remove",()=>{state.catalog.splice(i,1);save();render();}));row.append(info,buttons);catalog.append(row);});
  for(const id of ["chat-model","train-model"]){const select=$(id),previous=select.value;select.replaceChildren(new Option("Select a model",""));state.catalog.forEach(m=>select.add(new Option(m.name,m.id)));if([...select.options].some(o=>o.value===previous))select.value=previous;}
  const jobs=$("jobs-list");jobs.replaceChildren();if(!state.jobs.length)jobs.append(el("p","No training drafts."));
  state.jobs.forEach((j,i)=>{const row=el("div",undefined,"entry"),info=el("div");info.append(el("strong",j.name),el("small",j.method+" · "+j.epochs+" epochs · Draft, not submitted"));row.append(info,action("Delete",()=>{state.jobs.splice(i,1);save();render();}));jobs.append(row);});
}
$("catalog-filter").addEventListener("input",render);
function addModel(model){if(state.catalog.length>=500){notice("Catalog limit reached.");return;}if(!state.catalog.some(m=>m.id===model.id)){state.catalog.push(model);save();render();}notice("Metadata reference saved. Model is not installed.");}
$("local-file").addEventListener("change",async e=>{const f=e.target.files[0];if(!f)return;try{const ext=f.name.toLowerCase().split(".").pop();if(!["gguf","safetensors"].includes(ext))throw new Error("Unsupported extension");const head=new Uint8Array(await f.slice(0,8).arrayBuffer());if(head.length<8 || (ext==="gguf"&&String.fromCharCode(...head.slice(0,4))!=="GGUF"))throw new Error("Invalid file header");addModel({id:"local:"+f.name+":"+f.size+":"+f.lastModified,name:f.name,source:"Local file",format:ext,size:f.size});}catch(err){notice(err.message);}finally{e.target.value="";}});
function sourceNote(){const s=sources[$("source").value];$("source-note").textContent=s.mode==="api"?"Public API search sends the query to Hugging Face. No credentials or documents are sent.":s.mode==="external"?"Opens the source's official catalog. In-app API integration is not yet available.":s.mode==="local"?"Search saved local metadata; not installed weights.":"Administrator-managed sources are planned.";for(const id of ["format","sort"])$(id).disabled=s.mode!=="api";$("results").replaceChildren();}
let request=0;
$("source").addEventListener("change",()=>{request++;sourceNote();});
async function fetchJson(url){const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),15000);try{const r=await fetch(url,{credentials:"omit",referrerPolicy:"no-referrer",signal:controller.signal});if(!r.ok)throw new Error("HTTP "+r.status);const reader=r.body?.getReader();if(!reader)throw new Error("Missing response");const chunks=[];let total=0;try{while(true){const {done,value}=await reader.read();if(done)break;total+=value.byteLength;if(total>4*1024*1024)throw new Error("Response too large");chunks.push(value);}}finally{await reader.cancel();}const data=new Uint8Array(total);let pos=0;for(const chunk of chunks){data.set(chunk,pos);pos+=chunk.byteLength;}return JSON.parse(new TextDecoder().decode(data));}finally{clearTimeout(timeout);}}
async function files(model,container){try{container.replaceChildren(el("p","Loading file list…"));const data=await fetchJson(hfFilesUrl(model.id));container.replaceChildren();if(data.private||data.gated)throw new Error("Private or gated downloads require future authenticated support.");const names=Array.isArray(data.siblings)?data.siblings.map(x=>x.rfilename).filter(x=>typeof x==="string"&&/\.(gguf|safetensors)$/i.test(x)).slice(0,100):[];if(!names.length)container.append(el("p","No supported model files listed."));for(const name of names){let url;try{url=hfDownloadUrl(model.id,data.sha,name);}catch{continue;}const row=el("div",undefined,"entry");row.append(el("span",name),action("Download to device",()=>{if(confirm("Open browser download? Review license and model card first. Files are not verified or installed.")){const a=link("Download",url);a.click();}}),action("Save reference",()=>addModel({id:model.id+"@"+data.sha+"/"+name,name:model.id+" / "+name,source:"Hugging Face",format:name.split(".").pop(),revision:data.sha})));if(engines.canInstall()&&name.toLowerCase().endsWith(".gguf"))row.append(action("Install on server",()=>engines.install(model.id,data.sha,name)));container.append(row);}}catch(err){container.replaceChildren(el("p","File listing unavailable: "+err.message));}}
$("search-form").addEventListener("submit",async e=>{e.preventDefault();const n=++request,s=sources[$("source").value],q=$("query").value.trim(),out=$("results");out.replaceChildren();if(s.mode==="local"){for(const m of state.catalog.filter(x=>x.name.toLowerCase().includes(q.toLowerCase())))out.append(el("p",m.name+" · "+m.format));if(!out.childNodes.length)out.append(el("p","No matching references."));return;}if(s.mode==="external"){const url=new URL(s.url);if($("source").value==="ollama"&&q)url.searchParams.set("q",q);out.append(el("p","Continue browsing the official catalog."),link("Open "+s.name+" ↗",url));return;}if(s.mode!=="api")return;out.append(el("p","Loading public models…"));try{const data=await fetchJson(hfSearchUrl(q,$("format").value,$("sort").value));if(n!==request)return;if(!Array.isArray(data))throw new Error("Unexpected catalog response");out.replaceChildren();for(const m of data.slice(0,30).map(normalizeModel).filter(Boolean)){const row=el("div",undefined,"entry"),info=el("div"),buttons=el("div",undefined,"actions"),fileList=el("div");info.append(el("strong",m.id),el("small",m.task+" · License: "+m.license+" · "+(m.downloads??"Unknown")+" downloads"+(m.gated?" · Gated":"")));buttons.append(link("Model card",hfRepoUrl(m.id)),action("Files & downloads",()=>files(m,fileList)));row.append(info,buttons);out.append(row,fileList);}if(!out.childNodes.length)out.append(el("p","No matching models."));}catch(err){if(n===request)out.replaceChildren(el("p","Search unavailable: "+err.message));}});
$("train-form").addEventListener("submit",e=>{e.preventDefault();if(!$("train-form").reportValidity()||state.jobs.length>=100)return;const scratch=$("method").value==="Foundation pretraining from scratch";if(!scratch&&!$("train-model").value){notice("Select a base model.");return;}state.jobs.push({name:$("job-name").value,model:scratch?null:$("train-model").value,method:$("method").value,scratch:scratch?{architecture:$("scratch-architecture").value,parameterMillions:Number($("scratch-params").value),tokenMillions:Number($("scratch-tokens").value),initialization:"random"}:null,dataset:$("dataset").value,epochs:Number($("epochs").value),batch:Number($("batch").value),lr:Number($("lr").value),rank:Number($("rank").value)});save();render();notice("Training draft saved locally.");});
$("reset-chat").addEventListener("click",()=>{$("prompt").value="";chatFiles=[];$("chat-plan").replaceChildren();renderWorkflows();notice("Draft cleared.");});
$("settings-form").addEventListener("submit",e=>{e.preventDefault();state.settings={appearance:$("appearance").value,backend:$("backend").value,memory:Number($("memory").value),context:Number($("context").value),source:$("default-source").value,responseProfile:state.settings.responseProfile||"balanced"};theme(state.settings.appearance);$("source").value=state.settings.source;request++;sourceNote();save();notice("Preferences saved locally; not applied to runtime.");});
$("clear").addEventListener("click",()=>{if(confirm("Remove all local model references, drafts and preferences?")){state=defaults();if(managed){nativeReset();clearRag();}else{nativeDisconnect();indexDisconnect();}chatFiles=[];ragSources=[];$("prompt").value="";$("chat-plan").replaceChildren();$("rag-results").replaceChildren();save();render();settings();request++;sourceNote();renderWorkflows();renderDeployment();notice("Local data cleared.");}});
function settings(){theme(state.settings.appearance);for(const id of ["backend","memory","context"])$(id).value=state.settings[id];const source=["hf","modelscope","ollama","local"].includes(state.settings.source)?state.settings.source:"hf";$("default-source").value=source;$("source").value=source;}
$("cpu").textContent=(navigator.hardwareConcurrency||"Unknown")+" logical processors reported by browser; not runtime inventory.";
function quantEstimate(){
  const bits=Number($("quant-bits").value),n=Number($("quant-params").value)*1000000;
  if(![2,3,4,5,6,8].includes(bits)||!Number.isSafeInteger(n)||n<1000000||n>1e12)return;
  const bytes=Math.ceil(n/32)*(4+4*bits);
  $("quant-estimate").textContent="Estimated packed weights: "+(bytes/1e9).toFixed(2)+" GB; FP32: "+(n*4/1e9).toFixed(2)+" GB. Not total runtime memory.";
}
$("optimization-form").addEventListener("submit",e=>{e.preventDefault();quantEstimate();});
$("quant-bits").addEventListener("change",quantEstimate);
$("response-profile").value=["balanced","direct","research","creative"].includes(state.settings.responseProfile)?state.settings.responseProfile:"balanced";
$("response-profile").addEventListener("change",()=>{state.settings.responseProfile=$("response-profile").value;save();notice("Local response preference saved; no inference backend connected.");});
function renderWorkflows(){
  renderDashboard();
  const files=$("chat-files");files.replaceChildren();
  chatFiles.forEach((f,i)=>{const row=el("div",undefined,"entry");row.append(el("span",f.name+" · "+f.kind+" · "+(f.size/1024).toFixed(1)+" KiB"),action("Remove",()=>{chatFiles.splice(i,1);renderWorkflows();}));files.append(row);});
  const rag=$("rag-sources");rag.replaceChildren();if(!ragSources.length)rag.append(el("p","No session sources."));
  ragSources.forEach((s,i)=>{const row=el("div",undefined,"entry");row.append(el("span",s.name+" · "+(s.kind==="text"?"Searchable text":"Reference only")),action("Remove",()=>{ragSources.splice(i,1);$("rag-results").replaceChildren();renderWorkflows();}));rag.append(row);});
  const mcp=$("mcp-list");mcp.replaceChildren();if(!state.mcp.length)mcp.append(el("p","No server drafts."));
  state.mcp.forEach((s,i)=>{const row=el("div",undefined,"entry"),info=el("div");info.append(el("strong",s.name),el("small",s.endpoint+" · Disabled"));row.append(info,action("Remove",()=>{state.mcp.splice(i,1);save();renderWorkflows();}));mcp.append(row);});
}
for(const [id,s] of Object.entries(tasks))$("chat-task").add(new Option(s.label,id));
function taskChanged(){
  const spec=tasks[$("chat-task").value];$("chat-output").replaceChildren(...spec.outputs.map(x=>new Option(x.toUpperCase(),x)));
  $("chat-capability").textContent="Requires "+spec.capability+"; model capability has not yet been verified.";
  $("chat-plan").replaceChildren();
}
$("chat-task").addEventListener("change",taskChanged);
$("chat-attachments").addEventListener("change",e=>{try{const next=[...e.target.files].map(attachmentInfo);if(chatFiles.length+next.length>8||[...chatFiles,...next].reduce((n,f)=>n+f.size,0)>512*1024*1024)throw Error("Attachment session limit exceeded");chatFiles.push(...next);renderWorkflows();}catch(err){notice(err.message);}finally{e.target.value="";}});
$("plan-chat").addEventListener("click",()=>{try{const plan=planRequest($("chat-task").value,$("chat-output").value,$("prompt").value,chatFiles);const out=$("chat-plan");out.replaceChildren(el("p","Draft valid: "+plan.requiredCapability+" → "+plan.format.toUpperCase()+". No execution backend connected."));if($("chat-knowledge").value==="session"){for(const hit of searchText(ragSources,plan.prompt.slice(0,1000),3))out.append(el("p","Local source: "+hit.source+" · character "+hit.offset+" — "+hit.text));}}catch(err){notice(err.message);}});
function addSource(s){if(ragSources.length>=32)throw Error("Maximum 32 session sources");ragSources.push(s);renderWorkflows();}
$("rag-text-form").addEventListener("submit",e=>{e.preventDefault();try{const name=$("rag-name").value.trim(),text=$("rag-text").value;if(!name||!text.trim()||text.length>262144)throw Error("Invalid text source");addSource({kind:"text",name,text});e.target.reset();notice("Text indexed in session only.");}catch(err){notice(err.message);}});
$("rag-url-form").addEventListener("submit",e=>{e.preventDefault();try{const url=sourceUrl($("rag-url").value);addSource({kind:"url",name:url});e.target.reset();notice("URL reference added; no page was fetched.");}catch(err){notice(err.message);}});
$("rag-file").addEventListener("change",async e=>{try{const files=[...e.target.files];if(ragSources.length+files.length>32)throw Error("Maximum 32 session sources");const next=[];for(const f of files){const info=attachmentInfo(f);if(info.kind==="text"){if(f.size>262144)throw Error("Text file exceeds 256 KiB preview limit");next.push({kind:"text",name:f.name,text:await f.text()});}else if(info.kind==="document"){next.push({kind:"document",name:f.name,size:f.size});}else throw Error("Unsupported knowledge source");}if(ragSources.length+next.length>32)throw Error("Maximum 32 session sources");ragSources.push(...next);renderWorkflows();notice("Session sources added; only text is searchable.");}catch(err){notice(err.message);}finally{e.target.value="";}});
$("rag-search-form").addEventListener("submit",e=>{e.preventDefault();const out=$("rag-results");out.replaceChildren();try{const hits=searchText(ragSources,$("rag-query").value);if(!hits.length)out.append(el("p","No matching text chunks."));for(const hit of hits){const row=el("article");row.append(el("strong",hit.source+" · character "+hit.offset),el("p",hit.text));
 if(hit.source_format&&hit.source_format!=="text")row.append(el("small",hit.source_format.toUpperCase()+" original SHA-256 "+hit.original_sha256));out.append(row);}}catch(err){notice(err.message);}});
$("mcp-form").addEventListener("submit",e=>{e.preventDefault();try{if(state.mcp.length>=32)throw Error("Maximum 32 server drafts");state.mcp.push(mcpDraft($("mcp-name").value,$("mcp-url").value));save();renderWorkflows();e.target.reset();notice("Disabled MCP draft saved; no connection made.");}catch(err){notice(err.message);}});
$("artifact-form").addEventListener("submit",e=>{e.preventDefault();try{const artifact=exportText($("artifact-title").value,$("artifact-text").value,$("artifact-format").value);const url=URL.createObjectURL(new Blob([artifact.content],{type:artifact.mime+";charset=utf-8"}));const a=el("a");a.href=url;a.download=artifact.filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);notice("Local text export requested; no model executed.");}catch(err){notice(err.message);}});
function renderDashboard(){
  $("header-jobs").textContent=state.jobs.length+" drafts";
  $("dash-mcp").textContent=state.mcp.length;
  const list=$("dash-models");list.replaceChildren();
  if(!state.catalog.length)list.append(el("p","No saved model references. Browse a model source to get started.","mini-note"));
  for(const m of state.catalog.slice(0,4)){const row=el("div");row.append(el("strong",String(m.name||"Model")),el("span",String(m.format||"Reference"),"muted"));list.append(row);}
}
function renderDeployment(){
  $("header-channel").value=state.deployment.channel==="early-release"?"early-release":"stable";
  $("cluster-mode").value=state.deployment.mode==="clustered"?"clustered":"standalone";
  const list=$("plugin-plan");list.replaceChildren();
  for(const [id,title] of pluginCatalog){
    if(id==="rag"||id==="mcp"||id==="artifacts")continue;
    const row=el("div",undefined,"plugin-row"),info=el("div"),status=el("small","Not verified · planning only","muted");
    info.append(el("strong",title),status);
    const select=el("select");select.setAttribute("aria-label",title+" release channel");
    for(const [v,t] of [["stable","Stable"],["early-release","Early-release"]]){const opt=el("option",t);opt.value=v;select.append(opt);}
    select.value=state.deployment.plugins[id]?.channel==="early-release"?"early-release":"stable";
    const label=el("label",undefined,"toggle-label"),check=el("input");check.type="checkbox";check.checked=state.deployment.plugins[id]?.selected===true;label.append(check,el("span","Select"));
    function persist(){state.deployment.plugins[id]={channel:select.value,selected:check.checked};save();notice("Local plugin preference saved; no package installed.");}
    check.addEventListener("change",persist);select.addEventListener("change",persist);
    row.append(info,select,label);list.append(row);
  }
}
$("header-channel").addEventListener("change",()=>{state.deployment.channel=$("header-channel").value;save();notice("Local channel preference saved; no update applied.");});
$("save-cluster").addEventListener("click",()=>{state.deployment.mode=$("cluster-mode").value;save();notice("Deployment preference saved locally; no cluster joined.");});
$("quick-chat").addEventListener("click",()=>{const target=$(managed&&inferenceEnabled?"native-prompt":"prompt");target.value=$("quick-prompt").value;show(target.id==="prompt"?"chat-options":"chat");target.focus();});
document.querySelectorAll("[data-source]").forEach(b=>b.addEventListener("click",()=>{show("models");$("source").value=b.dataset.source;request++;sourceNote();}));
document.querySelectorAll("[data-training]").forEach(b=>b.addEventListener("click",()=>{show("training");const method=$("method");if([...method.options].some(o=>o.value===b.dataset.training)){method.value=b.dataset.training;method.dispatchEvent(new Event("change"));}}));
function renderInventory(data){
 if(!data?.available||!Array.isArray(data.devices)||data.devices.length>256)return;
 const a=data.activity,output=$("device-list"),qualified=a?.qualified||[];
 const fmt=v=>Number.isFinite(v)?(v/2**30).toFixed(2)+" GiB":"—";
 const load=v=>Number.isFinite(v)&&v>=0&&v<=100?v+"%":"counter unavailable";
 output.replaceChildren();
 for(const device of data.devices){
  const row=el("div",undefined,"entry"),info=el("div");
  const name=String(device.id).split("/").pop(),node=a?.nodes?.find(d=>d.node===name);
  const card=a?.cards?.find(d=>d.node===name);
  let state=device.state==="ready"?"Reference ready":"Detected only";
  if(node)state=!node.present?"Missing /dev node":node.rw?"Accessible":"Restricted";
  info.append(el("strong",String(device.id)),el("small",String(device.name)));
  if(card)info.append(el("p","GPU · "+load(card.busy)+" · VRAM "+fmt(card.vramUsed)+" / "+fmt(card.vramTotal)+" · GTT "+fmt(card.gttUsed)+" / "+fmt(card.gttTotal)));
  if(name.startsWith("accel"))info.append(el("p","NPU · "+load(node?.busy)+(node?.present===false?" · check LXC passthrough":node?.rw?" · requires an NPU provider":"")));
  row.append(info,el("span",state,"muted"));output.append(row);
 }
 $("device-load").textContent=qualified.length?"Verified native accelerators · "+qualified.join(", "):"";
}
function renderActivity(a){
 const info=a?.runtime,m=a?.worker,last=a?.last;
 const backend=info?.backend==="cuda-ggml-hybrid-reference"?"CUDA + CPU":info?.backend==="hip-ggml-hybrid-reference"?"HIP + CPU":
  info?.backend==="cpu-ggml-packed-reference"?"CPU":"—";
 const plan=info?[info.packed_kernel,info.plan,info.threads+" thread(s)"].join(" · "):"No telemetry";
 $("dash-backend").textContent=backend;
 const model=info&&a?.modelId;
 $("dash-plan").textContent=model?model+" · "+plan:plan;
 $("runtime-model").textContent=model?"Model · "+model:info?"Model name unavailable":a?"No native decoder selected":"Waiting for model telemetry";
 $("dash-rate").textContent=last?.seconds>0&&!last.cancelled?(last.tokens/last.seconds).toFixed(1):"—";
 $("runtime-plan").textContent=backend+" · "+plan;
 const mib=n=>Number.isFinite(n)?(n/1048576).toFixed(1)+" MiB":"—";
 const weights=info?.device_weight_payload_bytes;
 $("runtime-memory").hidden=!(weights>0);
 $("runtime-memory").textContent=weights>0?"GPU weights "+mib(weights)+" · Workspace "+mib(info.device_workspace_bytes)+" · Budget "+mib(info.device_budget_bytes):"";
 $("runtime-startup").hidden=!a?.decision;
 $("runtime-startup-title").textContent="Startup selection · "+(a?.startupModelId||"model unavailable");
 $("runtime-last").textContent=last?"Last run · "+last.tokens+" tokens in "+last.seconds.toFixed(3)+" s incl. prefill · "+last.gpu_projections+" completed GPU projections"+(last.cancelled?" · cancelled":""):"No completed run";
 $("runtime-window").textContent=m?.window_ms?"Sample · "+m.window_ms+" ms":"No process sample";
 $("runtime-cpu").textContent=Number.isFinite(m?.cpu_percent)?m.cpu_percent+"%":"—";
 for(const type of ["gpu","npu"]){
  const value=m?.[type+"_ms"];
  $("runtime-"+type).textContent=Number.isFinite(value)&&m.window_ms>0?
   value.toFixed(2)+" ms · "+(100*value/m.window_ms).toFixed(1)+"% engine time":"Counter unavailable";
 }
 const totals=v=>["gpu","npu"].map(key=>key.toUpperCase()+" "+(Number.isFinite(v?.[key+"_total_ms"])?v[key+"_total_ms"]+" ms":"—")).join(" · ");
 $("runtime-total").textContent="Observed since start · "+totals(m);
 $("runtime-external").hidden=!a?.external;
 $("runtime-external").textContent=a?.external?"Separate process · observed since start · "+totals(a.external):"";
 $("runtime-host").textContent=a?.hardware?[a.hardware.cpu,...a.hardware.gpus,...a.hardware.npus].join(" · "):"";
 $("runtime-choice").textContent=a?.decision||"";
 $("runtime-nodes").textContent=(a?.nodes||[]).map(d=>d.node+" · "+d.driver+" · "+(d.rw?"read/write":"restricted")).join("  |  ");
}
let sampling=false;
setInterval(async()=>{
 if(!managed||!indexToken){renderActivity(null);return;}
 if(document.hidden||sampling||($("hardware").hidden&&$("overview").hidden))return;
 const epoch=indexEpoch;
 sampling=true;
 try{
  const res=await fetch("/api/v1/devices",{headers:{Authorization:"Bearer "+indexToken},cache:"no-store",redirect:"error",signal:AbortSignal.timeout(4500)});
  const data=res.ok?await res.json():null;
  if(epoch===indexEpoch){renderActivity(data?.activity);renderInventory(data);}
 }catch{if(epoch===indexEpoch)renderActivity(null);}
 finally{sampling=false;}
},2500);

async function refreshDevices(){
  $("device-list").replaceChildren();$("device-load").textContent="";
  $("device-status").textContent="Checking local control service…";
  try{
    const options={signal:AbortSignal.timeout(5000),redirect:"error",cache:"no-store"};
    const status=await fetch("/api/v1/status",options);
    if(!status.ok)throw Error("Control service unavailable");
    const s=await status.json();
    if(s.schema!==1||s.mode!=="standalone-preview"||typeof s.readOnly!=="boolean")throw Error("Unknown control protocol");
    inferenceEnabled=s.inferenceConfigured===true;
    if(s.accountsConfigured===true&&!managed){
     managed=true;
     document.querySelector('#nav [data-page="accounts"]').hidden=false;
     for(const area of ["index","native"]){
      $(area+"-credential").parentNode.hidden=true;
      $(area+"-connect").hidden=$(area+"-disconnect").hidden=true;
      $(area+"-status").textContent="Sign in on the Account page.";
     }
     accounts.start(s.providers,s.avatarsConfigured);show("accounts");
    }
    indexConfigured=s.knowledgeConfigured===true;indexWebConfigured=s.knowledgeWebConfigured===true;
    sheetsConfigured=s.knowledgeSheetsConfigured===true;
    if(!sheetsConfigured)clearWorkbook();
    storage.documents(!!s.documentsConfigured);
    ragEnabled=!!s.ragConfigured;mcpEnabled=!!s.mcpConfigured;
    for(const [id,enabled] of [["knowledge",indexConfigured],["agents",mcpEnabled]]){
     for(const b of document.querySelectorAll('[data-page="'+id+'"],[data-go="'+id+'"]'))b.hidden=!enabled;
     if(!enabled&&!$(id).hidden)show("overview");
    }
    if(ragHits.some(h=>h.method==="mcp"?!mcpEnabled:!ragEnabled))clearRag();
    if(!indexConfigured){
     if(!managed&&(indexToken||indexBusy))indexDisconnect();
     originalText=null;$("index-ingest").reset();indexSources=[];ragSources=[];renderSourceFilters();
     for(const id of ["index-sources","index-results","rag-results","rag-documents","sharing"])$(id).replaceChildren();
     renderWorkflows();
    }
    knowledgeControls();
    $("resident-chat").hidden=s.inferenceConfigured!==true;
    $("chat-unavailable").hidden=!!s.inferenceConfigured;
    if(s.inferenceConfigured===true){nativeControls();}else if(nativeToken||nativeBusy){nativeDisconnect();$("dash-inference").textContent="No inference backend connected.";}

    $("dash-service").textContent="Standalone";
    $("dash-service-detail").textContent=s.inferenceConfigured||s.knowledgeConfigured?"Local service configured; no cluster":"Read-only service online; no cluster";
    if(managed&&!indexToken)return;
    const response=await fetch("/api/v1/devices",{...options,headers:managed?{Authorization:"Bearer "+indexToken}:{},signal:AbortSignal.timeout(5000)});
    if(!response.ok)throw Error("Inventory unavailable");
    const data=await response.json();
    renderActivity(data.activity);
    if(!data.available||!Array.isArray(data.devices)||data.devices.length>256)throw Error("Inventory unavailable");
    $("device-status").textContent=data.devices.length+" detected devices; readiness is backend-specific.";
    renderInventory(data);
  }catch{
    if(document.documentElement.hasAttribute("data-login")&&!managed)$("login-message").textContent="Studio unavailable. Reload to retry.";
    $("device-status").textContent="Inventory unavailable. Static GUI or native control service not connected.";
  }
}
$("refresh-devices").addEventListener("click",refreshDevices);
settings();sourceNote();render();quantEstimate();taskChanged();renderWorkflows();renderDeployment();show("overview");
refreshDevices().then(()=>storage.shared());
async function syncRuntime(){
 if(!identity||indexBusy||nativeBusy||document.hidden)return;
 try{
  const s=await (await fetch("/api/v1/status",{cache:"no-store"})).json();
  storage.documents(!!s.documentsConfigured);
  if(s.ragConfigured!==ragEnabled||s.mcpConfigured!==mcpEnabled){
   clearRag();await refreshDevices();if(indexConfigured)await reloadPersonal();
  }
 }catch{/* Server-side access checks are authoritative. */}
}
function reconnect(){
 if(!managed&&document.documentElement.hasAttribute("data-login"))void refreshDevices();
 else void syncRuntime();
}
window.addEventListener("online",reconnect);
window.addEventListener("focus",reconnect);
setInterval(syncRuntime,30000);
