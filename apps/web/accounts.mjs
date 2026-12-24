// SPDX-License-Identifier: EUPL-1.2
// A stored handle requires a separate HttpOnly cookie. The bearer stays in memory.
import {loginScreen,loginLanguage} from "./login.mjs";
const $=id=>document.getElementById(id);
function node(tag,text,cls){
 const e=document.createElement(tag);if(text)e.textContent=text;if(cls)e.className=cls;return e;
}
function field(parent,title,name,type="text",value=""){
 const label=node("label",title),input=node(Array.isArray(type)?"select":"input");
 if(Array.isArray(type))for(const v of type)input.add(new Option(v,v));
 else{input.type=type;input.autocomplete="off";input.spellcheck=false;}
 input.name=name;input.value=value;label.append(input);parent.append(label);return input;
}
function choices(parent,title,items,current=[]){
 const group=node("fieldset"),options=[];
 group.append(node("legend",title));
 for(const item of items){
  const label=node("label"),input=node("input");input.type="checkbox";input.value=item;
  input.checked=current.includes(item);options.push(input);label.append(input,node("span",item));group.append(label);
 }
 parent.append(group);return ()=>options.filter(x=>x.checked).map(x=>x.value);
}
function button(parent,title,work){
 const b=node("button",title);b.type="button";b.onclick=work;parent.append(b);return b;
}
function form(parent,id,title){
 const f=node("form");f.id=id;f.append(node("h3",title));parent.append(f);return f;
}
function submit(f,title,work){
 const b=node("button",title);b.type="submit";f.append(b);
 f.onsubmit=e=>{e.preventDefault();work(Object.fromEntries(new FormData(f)));};
}
function detail(parent,title){
 const d=node("details");d.append(node("summary",title));parent.append(d);return d;
}

export function accountPanel(connect){
 let token="",user=null,providers=[],avatars=false,working=false;
 const panel=$("account-panel"),status=$("account-status");
 const tabKey="strato.tab",deviceKey="strato.remember";
 let activeTab="",expiryTimer;
 function readHandle(){
  try{const id=sessionStorage.getItem(tabKey);if(id)return id;}catch{}
  try{return localStorage.getItem(deviceKey);}catch{return null;}
 }
 function forget(id){
  clearTimeout(expiryTimer);
  try{sessionStorage.removeItem(tabKey);sessionStorage.removeItem("strato.benchmark");}catch{}
  try{if(id&&localStorage.getItem(deviceKey)===id)localStorage.removeItem(deviceKey);}catch{}
  activeTab="";
 }
 function expire(){
  forget(activeTab);
  location.reload();
 }
 window.addEventListener("storage",event=>{
  if(event.key===deviceKey&&activeTab&&event.oldValue===activeTab&&!event.newValue)expire();
 });
 async function call(op,body={},withAvatar=true){
  const headers={"Content-Type":"application/json"};
  const resume=["login","sso-redeem","resume","logout"].includes(op);
  if(resume)headers["X-Studio-Tab"]=["login","sso-redeem"].includes(op)&&$("login-remember").checked?"remember":"1";
  if(op==="logout"&&activeTab)headers["X-Studio-Handle"]=activeTab;
  if(op==="me"&&avatars&&withAvatar)headers["X-Studio-Avatar"]="1";
  if(token)headers.Authorization="Bearer "+token;
  const r=await fetch("/api/v1/account/"+op,{method:"POST",headers,body:JSON.stringify(body),
    redirect:"error",credentials:resume?"same-origin":"omit",cache:"no-store",signal:AbortSignal.timeout(20000)});
  const data=await r.json();
  if(!r.ok){
   const messages={capacity:"Insufficient Library capacity. Reduce the pending quota or expand storage.",
    "last-admin":"Keep at least one active local administrator.",
    "protected-admin":"The initial administrator is protected.",
    missing:"Account or group no longer available.",conflict:"Name or identity already used.",
    invalid:"Check names, provider ID and password length.",limited:"Too many attempts. Try again in five minutes.",
    unauthorized:"Check approval, credentials, a fresh MFA code or session expiry.",forbidden:"Operation not allowed."};
   const error=Error(messages[data.error]||"Service unavailable or busy. Try again.");error.code=data.error;throw error;
  }
  return data;
 }
 async function run(work){
  if(working)return;
  working=true;panel.inert=true;status.textContent="Working…";
  try{status.textContent=await work()||"Saved.";}
  catch(e){status.textContent=e.message;}
  finally{working=false;panel.inert=false;}
 }
 function schedule(seconds){
  if(!Number.isSafeInteger(seconds)||seconds<0)return;
  clearTimeout(expiryTimer);
  expiryTimer=setTimeout(expire,seconds*1000);
 }
 let checking=false;
 async function checkSession(){
  // Returning from sleep can delay timers or restore a frozen page. Never
  // reset a conversation, renew a session or replay a request on focus.
  if(!token||checking||document.hidden||document.documentElement.hasAttribute("data-login"))return;
  checking=true;
  const before=token;
  try{
   const result=await call("me",{},false);
   if(token===before)schedule(result.remaining);
  }catch(e){
   if(token===before&&e.code==="unauthorized")expire();
  }finally{checking=false;}
 }
 window.addEventListener("pageshow",checkSession);
 window.addEventListener("focus",checkSession);
 document.addEventListener("visibilitychange",checkSession);
 async function login(op,body){
  const result=await call(op,body);
  token=result.token;user=result.user;
  if(op!=="resume")forget(readHandle());
  activeTab=result.tab||"";
  if(activeTab){
   try{sessionStorage.setItem(tabKey,activeTab);}catch{}
   if(op!=="resume"&&$("login-remember").checked){
    try{localStorage.setItem(deviceKey,activeTab);}catch{}
   }
  }
  // The server owns the deadline. Client wall clocks may be hours ahead.
  schedule(result.remaining??Math.max(0,result.expires-Math.floor(Date.now()/1000)));
  panel.replaceChildren();
  await render();
  await connect(token,user);
  status.textContent="Signed in. Open Library to manage your files or Plugins to check available services.";
 }
 async function start(config,enabled){
  providers=config;avatars=enabled;
  const id=readHandle();
  if(id){
   const screen=$("sign-in"),message=$("login-message");
   screen.inert=true;
   const italian=loginLanguage()==="it";
   message.textContent=italian?"Ripristino della sessione…":"Restoring session…";
   try{
    const retries=[0,500,1500];
    for(const [attempt,delay] of retries.entries()){
     if(delay)await new Promise(resolve=>setTimeout(resolve,delay));
     try{
      await login("resume",{tab:id});
      document.documentElement.removeAttribute("data-login");
      $("main").focus();
      return;
     }catch(e){
      if(e.code==="unauthorized"){
       forget(id);
       if(token){location.reload();return;}
       break;
      }
      // Once authenticated, never switch identities in a partially populated UI.
      if(token||attempt===retries.length-1){
       screen.inert=false;
       message.textContent=italian?"Sessione temporaneamente non disponibile. ":"Session temporarily unavailable. ";
       button(message,italian?"Riprova":"Retry",()=>location.reload());
       button(message,italian?"Accedi di nuovo":"Sign in again",()=>{forget(id);location.reload();});
       return;
      }
     }
    }
   }finally{screen.inert=false;}
  }
  loginScreen(config,login);
 }
 function change(op,data){
  run(async()=>{
   const result=await call(op,data);
   await render();
   if(op==="remove"){
    await connect(token,user);
    return "Account removed. "+result.documents+" documents "+(result.transferred_to?"transferred to "+result.transferred_to+".":"deleted.");
   }
  });
 }
 function displayName(a){
  return [a.first_name,a.last_name].filter(Boolean).join(" ")||a.name;
 }
 function badge(avatar){
  const icon=$("account-icon"),label=displayName(user);
  const letters=label.split(/\s+/u).slice(0,2).map(x=>Array.from(x)[0]).join("").toUpperCase();
  icon.textContent=letters;
  if(avatar){
   const img=new Image();img.alt="";img.onerror=()=>{icon.textContent=letters;};
   img.src=avatar;icon.replaceChildren(img);
  }
  $("account-name").textContent=label;
  $("account-badge").title=label+" · "+user.name;
  $("account-badge").hidden=false;
 }
 function auditView(){
  const section=detail(panel,"Server audit");
  const filter=form(section,"audit-filter","Account and activity log");
  const criteria=node("div",null,"fields");filter.append(criteria);
  field(criteria,"Actor","actor");
  field(criteria,"Action","action").placeholder="account-edit";
  field(criteria,"Target","target");
  field(criteria,"Outcome","outcome",["","ok","authorized","denied","invalid","limited","conflict","failure"]);
  field(criteria,"From","since","datetime-local");
  field(criteria,"Until","until","datetime-local");
  const summary=node("p"),rows=node("div",null,"audit-list"),tools=node("div",null,"actions");
  section.append(summary,rows,tools);
  let cursor,params={},events=[];
  function fetchPage(before){
   run(async()=>{
    const result=await call("audit",before?{...params,before}:params);
    cursor=result.before;events=result.events;
    summary.textContent=events.length+" events · UTC · up to "+result.days+" days or "+result.max_events+" events.";
    rows.replaceChildren();
    for(const e of events){
     const line=node("div");
     line.append(node("small","#"+e.seq+" · "+new Date(e.at*1000).toISOString().replace(".000Z","Z")),
      node("strong",(e.actor||"—")+" · "+e.action+" · "+e.outcome),
      node("span",[e.target,e.detail].filter(Boolean).join(" · ")));
     rows.append(line);
    }
    older.disabled=!cursor;download.disabled=!events.length;
    return "Audit refreshed.";
   });
  }
  submit(filter,"Search events",data=>{
   params=Object.fromEntries(Object.entries(data).filter(([,v])=>v));
   for(const k of ["since","until"])if(params[k])params[k]=Math.floor(Date.parse(params[k])/1000);
   fetchPage();
  });
  const older=button(tools,"Older events",()=>fetchPage(cursor));
  const download=button(tools,"Export page (JSON)",()=>{
   const a=node("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(events,null,2)],{type:"application/json"}));
   a.download="stratotensor-audit-"+events[0].seq+".json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  });
  older.disabled=download.disabled=true;
  button(tools,"Verify integrity",()=>run(async()=>{
   const result=await call("audit-verify");
   return (result.valid?"Audit chain verified.":"Audit integrity check failed.")+" Checked "+result.checked+" entries.";
  }));
  section.ontoggle=()=>{if(section.open&&!events.length)fetchPage();};
 }
 function personalFields(f,a={}){
  field(f,"First name","first_name","text",a.first_name);
  field(f,"Last name","last_name","text",a.last_name);
  field(f,"Email","email","email",a.email);
 }
 function security(){
  const local=user.provider==="local";
  if(!local&&!providers.some(p=>p.id===user.provider&&p.type==="ldap"))return;
  const d=detail(panel,user.mfa?"MFA enabled · Manage security":"Security · Set up MFA");
  const m=form(d,"account-mfa",user.mfa?"Disable MFA":"Use an authenticator app");
  field(m,"Current password","password","password").required=true;
  if(user.mfa){
   field(m,"New six-digit code","otp").required=true;
   submit(m,"Disable MFA",data=>{m.reset();change("mfa-disable",data);});
  }else submit(m,"Start setup",data=>run(async()=>{
   m.reset();const {secret}=await call("mfa-start",data);m.remove();
   const f=form(d,"account-confirm","Enter this private key in your app");
   f.append(node("code",secret),node("p","TOTP · SHA-1 · 6 digits · 30 seconds. Confirm within five minutes."));
   field(f,"Code from the app","otp").required=true;
   submit(f,"Enable MFA",data=>change("mfa-confirm",data));
   setTimeout(()=>{if(f.isConnected){f.remove();status.textContent="Setup expired. Refresh account to restart.";}},300000);
   return "Keep the enrollment key private.";
  }));
  if(local){
   const f=form(d,"account-password","Change password");
   field(f,"Current password","password","password").required=true;
   field(f,"New password (12+ characters)","new_password","password").minLength=12;
   field(f,"Fresh MFA code if enabled","otp");
   submit(f,"Update password",data=>{f.reset();change("change-password",data);});
  }
 }
 function directory({users,groups,capacity}){
  const admin=node("article");admin.id="directory";panel.append(admin);
  admin.append(node("h2","Users and groups"),node("p","Roles grant administrator privileges. Groups control document access."));
  const gb=bytes=>(Math.abs(bytes)/1e9).toFixed(2)+" GB";
  const label=capacity.remaining<0?" shortfall":" available for new quotas";
  admin.append(node("p","Library · "+gb(capacity.committed)+" committed · "+gb(capacity.written)+
   " stored · "+gb(capacity.remaining)+label+". Pending users reserve space at approval."));
  const create=detail(admin,"Add user"),add=form(create,"account-add","Approval required after creation");
  field(add,"Username (lowercase)","name").required=true;
  personalFields(add);
  field(add,"Role","role",["user","admin"],"user");
  const provider=field(add,"Provider","provider",["local",...providers.map(p=>p.id)],"local");
  const password=field(add,"Initial password (12+ characters)","password","password");
  const subject=field(add,"External subject or LDAP uid","subject");
  provider.onchange=()=>{
   const local=provider.value==="local";
   password.disabled=password.parentNode.hidden=!local;subject.disabled=subject.parentNode.hidden=local;
   password.required=local;subject.required=!local;password.value=subject.value="";
  };
  provider.onchange();submit(add,"Create pending user",data=>{password.value="";change("add",data);});
  const filter=field(admin,"Find by username, first name, last name or email","filter","search");
  const list=node("div");admin.append(list);
  filter.oninput=()=>{for(const d of list.children)d.hidden=!d.dataset.search.includes(filter.value.toLowerCase());};
  for(const a of users){
   const name=a.name,self=name===user.name;
   const d=detail(list,[name,displayName(a)===name?"":displayName(a),a.role,a.status,a.provider,a.mfa?"MFA on":"",a.groups.join(", ")].filter(Boolean).join(" · "));
   d.dataset.search=(name+" "+a.email+" "+displayName(a)).toLowerCase();d.dataset.user=name;
   // Build the editor on demand even for a large directory.
   d.ontoggle=()=>{
    if(!d.open||d.childElementCount>1)return;
    const edit=form(d,"edit-"+name,"Identity · "+a.provider+" / "+a.subject);
    personalFields(edit,a);
    field(edit,"Role","role",["user","admin"],a.role).disabled=self||name==="admin";
    const membership=choices(edit,"Groups",groups,a.groups);
    submit(edit,"Save user",data=>change("edit",{name,...data,groups:membership()}));
    const quota=form(d,"quota-"+name,"Personal Library");
    const amount=field(quota,"Quota in GB · "+(a.library.used/1e9).toFixed(3)+" GB used","gb","number",a.library.gb);
    amount.min="1";amount.max="10000";amount.required=true;
    submit(quota,"Save quota",data=>run(async()=>{
     const r=await fetch("/api/v1/library/quota",{method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},body:JSON.stringify({name,gb:Number(data.gb)})});
     if(r.status===507)throw Error("Insufficient Library capacity. Expand storage or choose a smaller quota.");
     if(!r.ok)throw Error("Unable to change quota.");await render();return "Library quota saved.";
    }));
    if(self)return;
    const actions=node("div",null,"actions");d.append(actions);
    if(a.status!=="active")button(actions,"Approve",()=>change("approve",{name}));
    else if(name!=="admin")button(actions,"Disable",()=>change("disable",{name}));
    if(a.mfa)button(actions,"Reset MFA",()=>{if(confirm("Remove MFA and revoke sessions for "+name+"?"))change("reset-mfa",{name});});
    if(name!=="admin"){
     const remove=detail(d,"Remove user");
     const f=form(remove,"remove-"+name,"Remove "+name+" and revoke all sessions");
     const dest=field(f,"Knowledge documents","transfer_to",["",...users.filter(b=>b.name!==name&&b.status==="active").map(b=>b.name)]);
     dest.options[0].textContent="Delete all owned documents (default)";
     for(const option of [...dest.options].slice(1))option.textContent="Transfer privately to "+option.value;
     f.append(node("p","Transfers clear every share and chat selection. Disable the user instead to keep their account."));
     submit(f,"Remove user",()=>{
      const to=dest.value;
      if(confirm("Remove "+name+" and "+(to?"transfer all owned documents to "+to:"permanently delete all owned documents")+"?"))
       change("remove",to?{name,transfer_to:to}:{name});
     });
    }
    if(a.provider==="local"){
     const reset=form(d,"reset-"+name,"Reset password and revoke sessions");
     field(reset,"New password (12+ characters)","password","password").required=true;
     submit(reset,"Reset password",data=>{reset.reset();change("reset-password",{name,...data});});
    }
   };
  }
  admin.append(node("h3","Groups"));
  const names=users.map(a=>a.name);
  for(const name of [null,...groups]){
   const d=detail(admin,name||"Add group");if(name)d.dataset.group=name;
   d.ontoggle=()=>{
    if(!d.open||d.childElementCount>1)return;
    const f=form(d,name?"group-edit-"+name:"group-add",name?"Edit group":"New group");
    field(f,"Group name",name?"new_name":"name","text",name||"").required=true;
    const members=choices(f,"Members",names,users.filter(a=>a.groups.includes(name)).map(a=>a.name));
    submit(f,name?"Save group":"Create group",data=>change(name?"group-edit":"group-add",{name,...data,members:members()}));
    if(name)button(d,"Remove group",()=>{if(confirm("Remove "+name+" and its access grants?"))change("group-remove",{name});});
   };
  }
 }
 async function render(){
  panel.replaceChildren();
  panel.append(node("h2",user.name+" · "+user.role));
  button(panel,"Sign out",()=>run(async()=>{
   try{await call("logout");}catch(e){if(e.code!=="unauthorized")throw e;}
   expire();
  }));
  button(panel,"Refresh account",()=>run(render));
  const current=await call("me");user=current.user;
  badge(current.avatar);
  panel.firstChild.textContent=displayName(user)+" · "+user.role;
  if(avatars){
   panel.append(node("p","Gravatar receives the hash of your email when Studio requests your photo."));
   button(panel,user.gravatar?"Disable Gravatar":"Enable Gravatar",()=>change("avatar-preference",{gravatar:!user.gravatar}));
  }
  panel.append(node("p","Groups · "+(user.groups.join(", ")||"none")));
  security();
  if(user.role==="admin"){directory(await call("directory"));auditView();}
 }
 async function sharing(parent,source,access,save){
  const {users,groups}=await call("directory");
  const f=form(parent,"share-source","Share "+source.label);
  const scope=field(f,"Visible to","audience",["private","all","selected"],access.audience);
  const selected=node("div");f.append(selected);
  const people=choices(selected,"Users",users.map(a=>a.name).filter(n=>n!==user.name),access.users);
  const teams=choices(selected,"Groups",groups,access.groups);
  scope.onchange=()=>{selected.hidden=scope.value!=="selected";};scope.onchange();
  submit(f,"Save visibility",({audience})=>save({id:source.id,audience,users:selected.hidden?[]:people(),groups:selected.hidden?[]:teams()}));
  button(f,"Cancel",()=>f.remove());
 }
 return {start,sharing};
}
