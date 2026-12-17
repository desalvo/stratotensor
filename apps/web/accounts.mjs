// SPDX-License-Identifier: EUPL-1.2
// Session and enrollment secrets live only in this tab.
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
 let token="",user=null,providers=[],popup,working=false;
 const panel=$("account-panel"),status=$("account-status");
 async function call(op,body={}){
  const headers={"Content-Type":"application/json"};
  if(token)headers.Authorization="Bearer "+token;
  const r=await fetch("/api/v1/account/"+op,{method:"POST",headers,body:JSON.stringify(body),
    redirect:"error",credentials:"omit",cache:"no-store",signal:AbortSignal.timeout(20000)});
  const data=await r.json();
  if(!r.ok){
   const messages={"last-admin":"Keep at least one active local administrator.",
    "owns-documents":"This account owns documents. Disable it to keep them.",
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
 async function login(op,body){
  const result=await call(op,body);token=result.token;user=result.user;
  setTimeout(()=>location.reload(),Math.max(0,result.expires*1000-Date.now()));
  panel.replaceChildren();
  await render();
  await connect(token,user);
  return "Signed in. Open Knowledge to manage documents or Chat to choose sources.";
 }
 function start(config){
  providers=config;
  const f=form(panel,"account-login","Local or LDAP sign-in");
  field(f,"Username","name").required=true;
  field(f,"Password","password","password").required=true;
  field(f,"MFA code if enabled","otp").inputMode="numeric";
  submit(f,"Sign in",data=>{f.elements.password.value="";f.elements.otp.value="";run(()=>login("login",data));});
  for(const p of providers.filter(p=>p.type!=="ldap")){
   button(panel,"Continue with "+p.id,()=>{
    popup=window.open("/api/v1/account/start/"+p.id,"_blank","popup,width=550,height=720");
    if(!popup)status.textContent="Allow pop-ups to sign in.";
   });
  }
 }
 window.addEventListener("message",e=>{
  if(!token&&popup&&e.source===popup&&e.origin===location.origin&&/^[a-f0-9]{64}$/.test(e.data?.grant)){
   popup=null;run(()=>login("sso-redeem",{grant:e.data.grant}));
  }
 });
 function change(op,data){
  run(async()=>{
   try{await call(op,data);}
   catch(e){
    if(e.code!=="owns-documents")throw e;
    if(!confirm("Permanently delete "+data.name+" AND all their uploaded documents? Cancel to keep both."))return "Account retained.";
    await call("remove",{name:data.name,delete_documents:true});
   }
   await render();
  });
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
 function directory({users,groups}){
  const admin=node("article");admin.id="directory";panel.append(admin);
  admin.append(node("h2","Users and groups"),node("p","Roles grant administrator privileges. Groups control document access."));
  const create=detail(admin,"Add user"),add=form(create,"account-add","Approval required after creation");
  field(add,"Username (lowercase)","name").required=true;
  field(add,"Email","email","email");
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
  const filter=field(admin,"Find a user by name or email","filter","search");
  const list=node("div");admin.append(list);
  filter.oninput=()=>{for(const d of list.children)d.hidden=!d.dataset.search.includes(filter.value.toLowerCase());};
  for(const a of users){
   const name=a.name,self=name===user.name;
   const d=detail(list,[name,a.role,a.status,a.provider,a.mfa?"MFA on":"",a.groups.join(", ")].filter(Boolean).join(" · "));
   d.dataset.search=(name+" "+a.email).toLowerCase();d.dataset.user=name;
   // Build the editor on demand even for a large directory.
   d.ontoggle=()=>{
    if(!d.open||d.childElementCount>1)return;
    const edit=form(d,"edit-"+name,"Identity · "+a.provider+" / "+a.subject);
    field(edit,"Email","email","email",a.email);
    field(edit,"Role","role",["user","admin"],a.role).disabled=self;
    const membership=choices(edit,"Groups",groups,a.groups);
    submit(edit,"Save user",data=>change("edit",{name,...data,groups:membership()}));
    if(self)return;
    const actions=node("div",null,"actions");d.append(actions);
    if(a.status!=="active")button(actions,"Approve",()=>change("approve",{name}));
    else button(actions,"Disable",()=>change("disable",{name}));
    if(a.mfa)button(actions,"Reset MFA",()=>{if(confirm("Remove MFA and revoke sessions for "+name+"?"))change("reset-mfa",{name});});
    button(actions,"Remove user",()=>{if(confirm("Remove account "+name+"?"))change("remove",{name});});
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
   location.reload();
  }));
  button(panel,"Refresh account",()=>run(render));
  user=(await call("me")).user;
  panel.firstChild.textContent=user.name+" · "+user.role;
  panel.append(node("p","Groups · "+(user.groups.join(", ")||"none")));
  security();
  if(user.role==="admin")directory(await call("directory"));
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
