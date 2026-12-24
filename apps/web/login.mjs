// SPDX-License-Identifier: EUPL-1.2
const $=id=>document.getElementById(id);
const texts={
 it:{remember:"Resta connesso per 7 giorni su questo dispositivo personale",title:"Accedi a StratoTensor Studio",subtitle:"Usa il tuo account locale o LDAP.",username:"Nome utente",passwordLabel:"Password",
  nameHint:"Inserisci il nome utente",passwordHint:"Inserisci la password",otp:"Aggiungi codice MFA",code:"Codice MFA a sei cifre",
  show:"Mostra password",hide:"Nascondi password",submit:"Accedi",or:"oppure",sso:"Accedi con SSO",
  privacy:"Informativa privacy",usage:"Uso accettabile",tagline:"Inferenza, conoscenza e training in un unico ambiente.",
  progress:"Accesso in corso…",unauthorized:"Verifica le credenziali, l’approvazione e il codice MFA, se attivo.",
  limited:"Troppi tentativi. Riprova fra cinque minuti.",popup:"Consenti le finestre a comparsa per accedere.",error:"Accesso non riuscito. Riprova."},
 en:{remember:"Stay signed in for 7 days on this personal device",title:"Sign in to StratoTensor Studio",subtitle:"Use your local or LDAP account.",username:"Username",passwordLabel:"Password",
  nameHint:"Enter your username",passwordHint:"Enter your password",otp:"Add MFA code",code:"Six-digit MFA code",
  show:"Show password",hide:"Hide password",submit:"Sign in",or:"or",sso:"Sign in with SSO",privacy:"Privacy notice",usage:"Acceptable use",
  tagline:"Inference, knowledge and training in one workspace.",progress:"Signing in…",unauthorized:"Check your credentials, approval and MFA code if enabled.",
  limited:"Too many attempts. Try again in five minutes.",popup:"Allow pop-ups to sign in.",error:"Sign-in failed. Please try again."}
};
export function loginLanguage(){
 try{const saved=localStorage.getItem("strato.login.language");if(["it","en"].includes(saved))return saved;}catch{}
 return navigator.language.toLowerCase().startsWith("it")?"it":"en";
}
export function loginScreen(providers,authenticate){
 const form=$("account-login"),message=$("login-message"),otp=$("login-otp"),toggle=$("toggle-otp"),
  language=$("login-language"),password=$("login-password"),reveal=$("reveal-password");
 let popup,copy,pending=false;
 const access=$("sign-in");
 document.documentElement.setAttribute("data-login","");
 language.value=loginLanguage();
 function visibility(show){
  password.type=show?"text":"password";reveal.setAttribute("aria-pressed",String(show));
  reveal.setAttribute("aria-label",show?copy.hide:copy.show);
 }
 function translate(){
  const lang=language.value;copy=texts[lang];access.lang=lang;
  for(const el of access.querySelectorAll("[data-copy]"))el.textContent=copy[el.dataset.copy];
  $("login-name").placeholder=copy.nameHint;password.placeholder=copy.passwordHint;
  otp.placeholder=copy.code;otp.setAttribute("aria-label",copy.code);
  $("privacy-link").href="policies.html#privacy-"+lang;
  $("usage-link").href="policies.html#usage-"+lang;
  visibility(false);message.textContent="";
 }
 translate();
 form.dataset.ready='true';
 language.onchange=()=>{translate();try{localStorage.setItem("strato.login.language",language.value);}catch{}};
 reveal.onclick=()=>visibility(password.type==="password");
 toggle.onclick=()=>{
  otp.hidden=!otp.hidden;otp.disabled=otp.hidden;otp.required=!otp.hidden;
  toggle.setAttribute("aria-expanded",String(!otp.hidden));
  if(otp.hidden)otp.value="";else otp.focus();
 };
 async function send(op,data){
  if(pending)return;
  pending=true;access.inert=true;message.textContent=copy.progress;
  password.value=otp.value="";visibility(false);
  try{
   await authenticate(op,data);
   window.removeEventListener("message",onMessage);
   form.reset();document.documentElement.removeAttribute("data-login");$("main").focus();
  }catch(e){message.textContent=copy[e.code]||copy.error;}
  finally{access.inert=false;pending=false;}
 }
 form.onsubmit=e=>{e.preventDefault();void send("login",Object.fromEntries(new FormData(form)));};
 function onMessage(event){
  if(popup&&event.source===popup&&event.origin===location.origin&&/^[a-f0-9]{64}$/.test(event.data?.grant)){
   popup=null;void send("sso-redeem",{grant:event.data.grant});
  }
 }
 window.addEventListener("message",onMessage);
 for(const p of providers.filter(p=>p.type!=="ldap")){
  $("login-sso").hidden=false;
  const b=document.createElement("button");b.type="button";b.textContent=p.id;
  b.onclick=()=>{
   popup=window.open("/api/v1/account/start/"+p.id,"_blank","popup,width=550,height=720");
   if(!popup)message.textContent=copy.popup;
  };
  $("login-providers").append(b);
 }
}
