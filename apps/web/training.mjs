// SPDX-License-Identifier: EUPL-1.2
// Managed jobs are server-owned. Never persist training data or credentials in browser storage.
const $=id=>document.getElementById(id);
const running=j=>["queued","running"].includes(j.status);
const number=n=>Number.isFinite(n)?n.toFixed(3):"—";
const encoder=new TextEncoder();
const help=e=>({
 400:"Check the data size, seed and tokenizer. For a character model use symbols from the training portion of its original dataset.",
 403:"Training is disabled. An administrator can enable it in Plugins.",
 409:"Job state changed. Refresh jobs before retrying.",413:"Training storage limit reached. Delete a finished job first.",
 429:"The queue or server is busy. Wait before submitting another job."
})[e.status]||e.message;

function plot(job){
 const ns="http://www.w3.org/2000/svg";
 const canvas=document.createElementNS(ns,"svg");
 canvas.setAttribute("viewBox","0 0 360 70");
 canvas.setAttribute("role","img");
 canvas.setAttribute("aria-label","Held-out loss from "+number(job.initial)+" to "+number(job.validation));
 const points=[[0,job.initial],...job.history.map(([step,,value])=>[step,value])];
 const peak=Math.max(0.01,...points.map(p=>p[1]));
 const line=document.createElementNS(ns,"polyline");
 line.setAttribute("fill","none");line.setAttribute("stroke","currentColor");line.setAttribute("stroke-width","2");
 line.setAttribute("points",points.map(([x,y])=>(3+354*x/job.steps)+","+(66-62*y/peak)).join(" "));
 canvas.append(line);return canvas;
}

export function trainingPanel({call,show,tag,button,verifiedFile}){
 let page="",epoch=0,timer,jobs=[],enabled=false;
 const method=$("cpu-method"),base=$("cpu-base"),text=$("cpu-text"),tokenizer=$("cpu-tokenizer");
 const status=$("cpu-status"),summary=$("cpu-jobs-status");
 function configure(){
  const needs=method.value!=="scratch";
  $("cpu-base-field").hidden=!needs;
  $("cpu-experts-field").hidden=needs;
  base.required=needs;tokenizer.disabled=needs;
  const source=jobs.find(j=>j.id===base.value);
  if(needs&&source)tokenizer.value=source.tokenizer;
  $("cpu-start").disabled=!enabled||(needs&&!source);
  status.textContent=!enabled?"An administrator can enable the training package in Plugins.":
   needs&&!source?"Choose one of your completed training jobs, or start from scratch.":"";
 }
 function size(){
  $("cpu-size").textContent=[...text.value].length+" characters · "+encoder.encode(text.value).length+" / 32768 bytes";
 }
 text.oninput=size;method.onchange=base.onchange=configure;
 $("cpu-example").onclick=()=>{
  if(text.value&&!confirm("Replace the text in the form?"))return;
  text.value="alpha beta gamma ".repeat(64);size();
  if(!$("cpu-name").value)$("cpu-name").value="Sequence experiment";
 };
 $("cpu-file").onchange=async e=>{
  const file=e.target.files[0];e.target.value="";
  if(!file)return;
  try{
   if(file.size>32768)throw Error();
   const value=new TextDecoder("utf-8",{fatal:true}).decode(await file.arrayBuffer());
   text.value=value;size();
  }catch{status.textContent="Choose a valid UTF-8 text file of at most 32 KiB.";}
 };
 $("cpu-form").onsubmit=async e=>{
  e.preventDefault();
  if(!enabled||$("cpu-start").disabled)return;
  const data={name:$("cpu-name").value,mode:method.value,tokenizer:tokenizer.value,dataset:text.value,
   seed:Number($("cpu-seed").value),steps:Number($("cpu-steps").value)};
  if(method.value!=="scratch")data.base=base.value;
  else data.experts=Number($("cpu-experts").value);
  if([...data.dataset].length<96||encoder.encode(data.dataset).length>32768){
   status.textContent="Training text must have at least 96 characters and fit within 32 KiB.";return;
  }
  $("cpu-start").disabled=true;
  try{
   await call("submit",data);text.value="";size();show("jobs");
  }catch(err){configure();status.textContent=help(err);}
 };
 function sample(job){
  const area=tag("form",null,"sample-form"),input=tag("input"),send=tag("button","Generate sample"),output=tag("pre");
  input.placeholder="Enter a prefix from your dataset";input.required=true;input.maxLength=256;
  input.setAttribute("aria-label","Sample prefix");input.autocomplete="off";input.spellcheck=false;
  output.setAttribute("role","status");area.append(input,send,output);
  area.onsubmit=async e=>{
   e.preventDefault();send.disabled=true;
   try{output.textContent=(await call("generate",{id:job.id,prompt:input.value,tokens:32})).text;}
   catch(err){output.textContent=help(err);}finally{send.disabled=false;}
  };
  return area;
 }
 function evaluation(job){
  const area=tag("details",null,"training-eval"),form=tag("form",null,"sample-form");
  const input=tag("textarea"),send=tag("button","Evaluate text"),out=tag("pre");
  input.placeholder="New text outside the training set · up to 2 KiB";
  input.required=true;input.maxLength=2048;input.autocomplete="off";input.spellcheck=false;
  input.setAttribute("aria-label","Independent evaluation text");
  out.setAttribute("role","status");
  form.append(input,send,out);
  area.append(tag("summary","Evaluate on new text"),form);
  form.onsubmit=async e=>{
   e.preventDefault();
   const text=input.value;
   if(!text.trim()||encoder.encode(text).length>2048){out.textContent="Enter up to 2048 UTF-8 bytes.";return;}
   send.disabled=true;out.textContent="Evaluating…";
   try{
    const r=await call("evaluate",{id:job.id,text});
    if(r.sha!==job.sha)throw Error("Checkpoint changed. Refresh jobs.");
    out.textContent=r.targets+" "+(r.tokenizer==="byte"?"bytes":"characters")+" scored · loss "+number(r.loss)+" · perplexity "+number(r.perplexity)+
     (r.parent?"\nParent loss "+number(r.parent.loss)+" · change "+number(r.delta)+" (lower is better)":job.parent_sha?"\nParent unavailable":"")+
     (r.routes.length?"\nExpert assignments "+r.routes.join(" / "):"");
   }catch(err){out.textContent=err.status===400?"Use unseen text with the original vocabulary, up to 2048 UTF-8 bytes.":help(err);}
   finally{send.disabled=false;}
  };
  return area;
 }
 function render(job){
  const card=tag("article",null,"cpu-run");
  card.dataset.job=job.id;card.dataset.status=job.status;card.dataset.step=job.step;
  const title=tag("div",null,"card-title");
  title.append(tag("h2",job.name),tag("strong",job.status,"pill"));
  const progress=tag("progress");progress.max=job.steps;progress.value=job.step;
  progress.setAttribute("aria-label","Training steps");
  card.append(title,tag("p",job.mode+" · "+job.tokenizer+" · seed "+job.seed+" · "+job.trainable+" / "+job.params+" trainable parameters"),
   progress,tag("p",job.step+" / "+job.steps+" steps · "+job.tokens+" tokens · "+number(job.seconds)+" s CPU training · "+number(job.tokens_per_second)+" tokens/s"));
  if(job.experts)card.append(tag("p","MoE · top "+job.top_k+" of "+job.experts+" · training assignments per expert · "+job.routes.join(" / ")));
  if(job.step){
   card.append(tag("p","Training loss "+number(job.loss)+" · Validation loss "+number(job.initial)+" → "+number(job.validation)),plot(job));
  }
  const actions=tag("div",null,"actions");
  function act(op,label){
   return button(label,async()=>{
    if(op==="delete"&&!confirm("Delete this dataset and checkpoint? Existing backups and derived models are unchanged."))return;
    try{await call(op,{id:job.id});await refresh();}catch(e){summary.textContent=help(e);}
   });
  }
  if(running(job))actions.append(act("cancel","Stop job"));
  else{
   if(job.status!=="completed"&&enabled)actions.append(act("resume","Resume"));
   actions.append(button("Download checkpoint",async()=>{
    const blob=await call("checkpoint",{id:job.id});
    await verifiedFile({...blob,name:"strato-"+job.id+"-"+blob.step+".json"});
   }),act("delete","Delete job"));
   if(job.step&&enabled)card.append(sample(job));
   if(job.status==="completed"&&enabled)card.append(evaluation(job));
  }
  card.append(actions);
  return card;
 }
 async function refresh(){
  clearTimeout(timer);
  const current=++epoch;
  if(!["training","jobs","overview"].includes(page)||document.hidden)return;
  try{
   const result=await call("list",{});
   if(current!==epoch)return;
   jobs=result.jobs;enabled=result.enabled;
   const active=jobs.filter(running).length;
   $("job-count").textContent=String(active);
   $("job-caption").textContent=jobs.length+" saved jobs";
   if(page==="training"){
    const selected=base.value;
    base.replaceChildren(new Option("Choose a completed job",""));
    for(const job of jobs.filter(j=>j.status==="completed"))base.add(new Option(job.name+(job.experts?" · MoE 2/"+job.experts:"")+" · "+job.id.slice(0,8),job.id));
    if([...base.options].some(o=>o.value===selected))base.value=selected;
    $("cpu-form").hidden=!enabled;configure();size();
   }
   if(page==="jobs"){
    summary.textContent=jobs.length?(active+" active · "+jobs.length+" of 8 saved jobs"+(enabled?"":" · Training disabled")):"No training jobs yet.";
    const output=$("cpu-runs");
    const previous=new Map([...output.children].map(c=>[c.dataset.job,c]));
    const nodes=jobs.map(job=>{
     const prior=previous.get(job.id);previous.delete(job.id);
     return prior&&prior.dataset.status===job.status&&prior.dataset.step===String(job.step)&&
      prior.dataset.enabled===String(enabled)?prior:render(job);
    });
    for(const node of previous.values())node.remove();
    nodes.forEach((card,i)=>{
     card.dataset.enabled=String(enabled);
     const old=output.children[i];
     if(old===card)return;
     if(old?.dataset.job===card.dataset.job)old.replaceWith(card);else output.insertBefore(card,old||null);
    });
   }
   if(active&&page!=="training")timer=setTimeout(refresh,1200);
  }catch(e){
   if(current!==epoch)return;
   if(page==="training")status.textContent=help(e);
   if(page==="jobs")summary.textContent=help(e);
   if(page==="overview")$("job-count").textContent="—";
  }
 }
 $("cpu-refresh").onclick=refresh;
 document.addEventListener("visibilitychange",()=>{if(page&&!document.hidden)void refresh();});
 return {
  login(){
   $("cpu-panel").hidden=$("cpu-jobs").hidden=false;
   $("job-label").textContent="Active training jobs";
   $("job-count").textContent="—";$("job-caption").textContent="Managed account";
  },
  page(id){page=id;void refresh();}
 };
}
