// SPDX-License-Identifier: EUPL-1.2
// Browser-only PCM editor. Read samples as little-endian even on big-endian hosts.
export const maxBytes=32*1024*1024;
const invalid=()=>{throw Error("Choose an intact 16-bit PCM WAV, mono or stereo, 8–96 kHz, up to 10 minutes and 32 MiB.");};
const label=(v,i)=>String.fromCharCode(...new Uint8Array(v.buffer,v.byteOffset+i,4));
export function parseWave(raw){
 if(!(raw instanceof Uint8Array)||raw.length<44||raw.length>maxBytes)invalid();
 const view=new DataView(raw.buffer,raw.byteOffset,raw.length);
 const u16=i=>view.getUint16(i,true),u32=i=>view.getUint32(i,true);
 if(label(view,0)!=="RIFF"||u32(4)!==raw.length-8||label(view,8)!=="WAVE")invalid();
 let rate,channels,samples;
 for(let p=12,count=0;p<raw.length;){
  if(++count>128||p+8>raw.length)invalid();
  const id=label(view,p),length=u32(p+4),start=p+8;
  p=start+length+(length%2);
  if(p>raw.length)invalid();
  if(id==="fmt "){
   if(rate||!(length===16||length===18&&u16(start+16)===0)||u16(start)!==1||u16(start+14)!==16)invalid();
   channels=u16(start+2);rate=u32(start+4);
   if(![1,2].includes(channels)||rate<8000||rate>96000||u16(start+12)!==channels*2||u32(start+8)!==rate*channels*2)invalid();
  }else if(id==="data"){
   if(!rate||samples||!length||length%(channels*2))invalid();
   samples=new DataView(raw.buffer,raw.byteOffset+start,length);
  }
 }
 if(!samples)invalid();
 const frames=samples.byteLength/(channels*2);
 if(frames>rate*600||frames<rate/1000)invalid();
 return {rate,channels,frames,samples,millis:Math.ceil(frames*1000/rate)};
}

export function selectClip(wav,start,end){
 if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||start>=end||end>wav.millis)
  throw Error("Set a nonempty interval in whole milliseconds inside this recording.");
 const frame=t=>Math.min(wav.frames,Math.round(t*wav.rate/1000));
 const first=frame(start),frames=frame(end)-first;
 if(!frames)throw Error("Choose at least one audio frame.");
 const width=2*wav.channels;
 const samples=new DataView(wav.samples.buffer,wav.samples.byteOffset+first*width,frames*width);
 return {start,end,rate:wav.rate,channels:wav.channels,frames,samples};
}

export function waveBytes({rate,channels,samples}){
 // Rebuild a canonical header and omit source metadata and all unselected frames.
 const out=new Uint8Array(44+samples.byteLength),v=new DataView(out.buffer);
 const word=(i,n)=>v.setUint16(i,n,true),dword=(i,n)=>v.setUint32(i,n,true);
 for(const [i,s] of [[0,"RIFF"],[8,"WAVEfmt "],[36,"data"]])out.set(new TextEncoder().encode(s),i);
 dword(4,out.length-8);dword(16,16);word(20,1);word(22,channels);dword(24,rate);
 dword(28,rate*channels*2);word(32,channels*2);word(34,16);dword(40,samples.byteLength);
 out.set(new Uint8Array(samples.buffer,samples.byteOffset,samples.byteLength),44);
 return out;
}

export function analyze({samples,channels,frames},bins=896){
 if(!Number.isInteger(bins)||bins<1||bins>4096)throw Error("Invalid waveform width.");
 return Array.from({length:channels},(_,ch)=>{
  let peak=0,power=0,rails=0;
  const envelope=new Float32Array(bins);
  for(let i=0;i<frames;i++){
   const n=samples.getInt16((i*channels+ch)*2,true);
   const v=Math.abs(n)/32768,col=Math.floor(i*bins/frames);
   if(n===-32768||n===32767)rails++;
   power+=v*v;peak=Math.max(peak,v);envelope[col]=Math.max(envelope[col],v);
  }
  return {peak,rms:Math.sqrt(power/frames),rails,envelope};
 });
}

const stamp=t=>new Date(t).toISOString().slice(11,23);
export function captions(text,limit){
 if(typeof text!=="string"||text.length>32768||/[\x00-\x09\x0b\x0c\x0e-\x1f\x7f-\x9f<>\u202a-\u202e\u2066-\u2069]/u.test(text))
  throw Error("Use up to 32,768 plain characters without markup.");
 const cues=[];
 for(const raw of text.split(/\r?\n/)){
  if(!raw.trim())continue;
  const hit=/^(\d{1,6}) +(\d{1,6}) +(.+)$/u.exec(raw.trim());
  if(!hit||!hit[3].trim()||[...hit[3]].length>100||cues.length>=300)
   throw Error("Enter start and end in milliseconds followed by up to 100 characters. Maximum 300 lines.");
  const start=Number(hit[1]),end=Number(hit[2]);
  if(start<(cues.at(-1)?.end??0)||start>=end||end>limit)
   throw Error("Use ordered, non-overlapping captions within the recording.");
  cues.push({start,end,text:hit[3].trim()});
 }
 return cues;
}
export function importCaptions(raw,limit){
 const invalid=()=>{throw Error("Choose a plain UTF-8 SRT or WebVTT file with single-line captions, no markup or settings, up to 64 KiB.");};
 if(!(raw instanceof Uint8Array)||raw.length>65536)invalid();
 let source;
 try{source=new TextDecoder("utf-8",{fatal:true}).decode(raw).replaceAll("\r\n","\n");}catch{invalid();}
 if(source.includes("\r"))invalid();
 const blocks=source.trimEnd().split(/\n{2,}/);
 const vtt=blocks[0]==="WEBVTT";
 if(vtt)blocks.shift();
 if(!blocks.length||blocks.length>300)invalid();
 function millis(stamp){
  const m=/^(\d\d):([0-5]\d):([0-5]\d)([.,])(\d{3})$/.exec(stamp);
  if(!m||m[4]!== (vtt?".":","))invalid();
  return Number(m[1])*3600000+Number(m[2])*60000+Number(m[3])*1000+Number(m[5]);
 }
 const lines=blocks.map(block=>{
  const parts=block.split("\n");
  if(/^\d{1,9}$/.test(parts[0]))parts.shift();
  if(parts.length!==2)invalid();
  const times=parts[0].split(" --> ");
  if(times.length!==2)invalid();
  if(vtt&&/&(?!amp;)/.test(parts[1]))invalid();
  const value=vtt?parts[1].replaceAll("&amp;","&"):parts[1];
  return millis(times[0])+" "+millis(times[1])+" "+value;
 }).join("\n");
 captions(lines,limit);
 return lines;
}

export function trimCues(cues,{start,end}){
 return cues.filter(c=>c.start<end&&c.end>start).map(c=>({
  start:Math.max(c.start,start)-start,end:Math.min(c.end,end)-start,text:c.text
 }));
}
export function subtitles(cues,format){
 if(!["srt","vtt"].includes(format)||!cues.length)throw Error("Add at least one caption inside the clip.");
 const vtt=format==="vtt",time=t=>vtt?stamp(t):stamp(t).replace(".",",");
 return (vtt?"WEBVTT\n\n":"")+cues.map(({start,end,text},i)=>
  (i+1)+"\n"+time(start)+" --> "+time(end)+"\n"+(vtt?text.replaceAll("&","&amp;"):text)+"\n").join("\n");
}

export async function readVerified(item,read){
 if(!Number.isInteger(item.size)||item.size<44||item.size>maxBytes)invalid();
 const raw=new Uint8Array(item.size);
 for(let offset=0,blocks=0;offset<item.size;){
  if(++blocks>128)throw Error("Too many Library blocks.");
  const part=await read(offset);
  if(part.size!==item.size||part.sha!==item.sha||typeof part.data!=="string"||part.data.length>700000)
   throw Error("Library file changed.");
  const bytes=Uint8Array.from(atob(part.data),c=>c.charCodeAt(0));
  if(!bytes.length||part.offset!==offset+bytes.length||part.offset>item.size)throw Error("Invalid Library range.");
  raw.set(bytes,offset);offset=part.offset;
 }
 if(!globalThis.crypto?.subtle)throw Error("Library verification requires a secure browser context.");
 const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",raw));
 if(Array.from(digest,n=>n.toString(16).padStart(2,"0")).join("")!==item.sha)throw Error("Download failed verification.");
 return raw;
}

// Admit only bounded, single-frame 8-bit RGB(A) PNGs. The browser decodes pixels.
const coverLimit=4*1024*1024;
export function coverSize(raw){
 const reject=()=>{throw Error("Invalid cover PNG");};
 if(!(raw instanceof Uint8Array)||raw.length<45||raw.length>coverLimit||
     raw.subarray(0,8).join()!=="137,80,78,71,13,10,26,10")reject();
 const view=new DataView(raw.buffer,raw.byteOffset,raw.length);
 const w=view.getUint32(16),h=view.getUint32(20);
 if(!w||!h||w>4096||h>4096||w*h>4000000||raw[24]!==8||![2,6].includes(raw[25]))reject();
 let pixels=false;
 for(let p=8,n=0;p+12<=raw.length;){
  const length=view.getUint32(p),kind=label(view,p+4);
  if(++n>512||p+length+12>raw.length||["acTL","fcTL","fdAT"].includes(kind))reject();
  if(p===8?(kind!=="IHDR"||length!==13):kind==="IHDR")reject();
  p+=length+12;
  if(kind==="IDAT"&&length)pixels=true;
  if(kind==="IEND"){
   if(length||p!==raw.length||!pixels)reject();
   return {w,h};
  }
 }
 reject();
}

export function duotone(pixels){
 // Rec. 709 luma over the opaque center crop. Map black to navy and white to mint.
 let total=0;
 for(let i=0;i<pixels.length;i+=4){
  const y=(.2126*pixels[i]+.7152*pixels[i+1]+.0722*pixels[i+2])/255;
  total+=y;
  pixels[i]=16+92*y;pixels[i+1]=34+197*y;pixels[i+2]=61+148*y;
 }
 return total/(pixels.length/4);
}

async function makeCover(file){
 if(file.size>coverLimit)throw Error("Cover too large");
 const bytes=new Uint8Array(await file.arrayBuffer()),{w,h}=coverSize(bytes);
 const bitmap=await createImageBitmap(new Blob([bytes],{type:"image/png"}));
 try{
  if(bitmap.width!==w||bitmap.height!==h)throw Error("Invalid cover dimensions");
  const image=document.createElement("canvas");image.width=image.height=224;
  const ctx=image.getContext("2d"),side=Math.min(w,h);
  ctx.fillStyle="black";ctx.fillRect(0,0,224,224);
  ctx.drawImage(bitmap,(w-side)/2,(h-side)/2,side,side,0,0,224,224);
  const crop=ctx.getImageData(0,0,224,224);
  const mean=duotone(crop.data);
  ctx.putImageData(crop,0,0);
  return {image,mean,w,h};
 }finally{bitmap.close();}
}

const codec="video/webm;codecs=vp8,opus";
const db=value=>value?(20*Math.log10(value)).toFixed(2)+" dBFS":"silence";
function paint(canvas,{clip,stats,cues,cover},ms=null){
 const ctx=canvas.getContext("2d");
 ctx.fillStyle="#0b1628";ctx.fillRect(0,0,960,540);
 ctx.font="bold 22px system-ui";ctx.fillStyle="#70e8d2";
 ctx.fillText("STRATOTENSOR   /   AUDIO",32,50);
 ctx.font="20px system-ui";ctx.fillStyle="#e9f4ff";
 ctx.fillText(clip.rate+" Hz   ·   "+(clip.channels===2?"Stereo":"Mono"),690,50);
 const left=cover?288:32,width=928-left;
 if(cover)ctx.drawImage(cover.image,32,128);
 stats.forEach(({peak,rms,envelope},ch)=>{
  const center=stats.length===1?242:164+ch*161,half=stats.length===1?126:55;
  ctx.fillStyle="#30435b";ctx.fillRect(left,center,width,1);
  ctx.fillStyle=ch?"#80adff":"#70e8d2";
  envelope.forEach((value,i)=>{
   const h=Math.round(value*half);
   if(h)ctx.fillRect(left+i,center-h,1,2*h);
  });
  ctx.font="18px system-ui";ctx.fillStyle="#d4e5f7";
  ctx.fillText(["Mono","L","R"][stats.length===1?0:ch+1]+"   ·   Peak "+db(peak)+"   ·   RMS "+db(rms),left,center-half-10,width);
 });
 const length=clip.end-clip.start;
 if(ms!==null){
  ctx.fillStyle="white";ctx.fillRect(left+Math.round(width*ms/length),84,2,312);
 }
 ctx.fillStyle="#b6cbdf";ctx.font="18px monospace";
 ctx.fillText(stamp(ms??0),32,425);ctx.fillText(stamp(length),785,425);
 ctx.fillStyle="white";ctx.font="bold 26px system-ui";
 const words=Array.from(cues.find(c=>c.start<=(ms??0)&&c.end>(ms??0))?.text??"");
 for(let i=0;i<words.length;i+=50)ctx.fillText(words.slice(i,i+50).join(""),32,470+36*(i/50),896);
}

// A recording contains only the generated canvas and decoded PCM. Never request a microphone.
async function play(canvas,plan,video,signal,progress){
 const {clip}=plan;
 if(video&&(clip.end-clip.start<1000||clip.end-clip.start>60000))
  throw Error("Select 1–60 seconds for WebM.");
 const context=new AudioContext(),tracks=[],chunks=[];
 let source,recorder,frame,timer;
 try{
  await new Promise((resolve,reject)=>{
   timer=setTimeout(()=>reject(Error("Audio could not start. Check the browser playback settings.")),5000);
   signal.addEventListener("abort",()=>resolve(),{once:true});
   context.resume().then(resolve,reject);
  });
  clearTimeout(timer);
  if(signal.aborted)return;
  source=context.createBufferSource();
  const buffer=context.createBuffer(clip.channels,clip.frames,clip.rate);
  for(let ch=0;ch<clip.channels;ch++){
   const channel=buffer.getChannelData(ch);
   for(let i=0;i<clip.frames;i++)channel[i]=clip.samples.getInt16((i*clip.channels+ch)*2,true)/32768;
  }
  source.buffer=buffer;
  if(video){
   const sink=context.createMediaStreamDestination();
   sink.channelCount=clip.channels;
   source.connect(sink);
   tracks.push(...sink.stream.getAudioTracks(),...canvas.captureStream(24).getVideoTracks());
   recorder=new MediaRecorder(new MediaStream(tracks),{mimeType:codec,videoBitsPerSecond:1500000});
  }else source.connect(context.destination);
  await new Promise((resolve,reject)=>{
   let total=0;
   const fail=()=>reject(Error("Recording interrupted or larger than 32 MiB. Keep Studio visible and try a shorter clip."));
   signal.addEventListener("abort",()=>resolve(),{once:true});
   timer=setTimeout(fail,clip.end-clip.start+5000);
   if(recorder){
    recorder.ondataavailable=({data})=>{
     total+=data.size;
     if(total>maxBytes)fail();else if(data.size)chunks.push(data);
    };
    recorder.onerror=fail;
    recorder.onstop=()=>source.onended===null&&total&&!signal.aborted?resolve():fail();
    recorder.start(500);
   }
   source.onended=()=>{
    source.onended=null;
    if(recorder?.state==="recording")recorder.stop();else if(recorder)fail();else resolve();
   };
   const start=context.currentTime;
   function tick(){
    const pos=Math.min(clip.end-clip.start,Math.max(0,Math.floor((context.currentTime-start)*1000)));
    paint(canvas,plan,pos);progress(pos);
    frame=requestAnimationFrame(tick);
   }
   tick();source.start();
  });
  if(video&&!signal.aborted){
   const blob=new Blob(chunks,{type:"video/webm"});
   const head=new Uint8Array(await blob.slice(0,4).arrayBuffer());
   if(head.join()!=="26,69,223,163")throw Error("Invalid WebM header.");
   return blob;
  }
 }finally{
  cancelAnimationFrame(frame);clearTimeout(timer);
  if(source){source.onended=null;source.disconnect();}
  if(recorder?.state==="recording")recorder.stop();
  for(const track of tracks)track.stop();
  await context.close();
 }
}

export function clipPanel(parent,name,raw,download,attach,stage){
 const wav=parseWave(raw);
 const stem=name.replace(/\.wav$/i,"").replace(/[^a-zA-Z0-9_-]+/g,"-").slice(0,64)+"-clip";
 const tag=(type,text="")=>{const el=document.createElement(type);el.textContent=text;return el;};
 const root=tag("div");root.className="audio-clip";
 const title=tag("strong",name);
 const canvas=tag("canvas");canvas.width=960;canvas.height=540;
 canvas.setAttribute("aria-label","Waveform of the selected clip");canvas.setAttribute("role","img");
 const fields=tag("div");fields.className="clip-range";
 function time(label,id,value){
  const outer=tag("label",label),input=tag("input");
  input.type="number";input.min=0;input.max=wav.millis;input.step=1;input.id=id;input.value=value;
  outer.append(input);fields.append(outer);return input;
 }
 const start=time("Start (ms)","clip-start",0),end=time("End (ms)","clip-end",wav.millis);
 const label=tag("label","Captions · one line per cue in original milliseconds");
 const text=tag("textarea");text.id="clip-cues";text.maxLength=32768;text.rows=3;
 text.placeholder="0 1000 First line\n1000 2500 Second line";label.append(text);
 const pick=tag("input");pick.type="file";pick.accept=".srt,.vtt";pick.id="clip-import";
 const importLabel=tag("label","Import SRT or WebVTT · optional, one line per cue");importLabel.append(pick);
 const details=tag("div"),status=tag("p"),actions=tag("div");
 status.setAttribute("role","status");status.id="clip-status";details.id="clip-details";actions.className="actions";
 const stop=tag("button","Stop");stop.type="button";stop.hidden=true;
 const playback=typeof AudioContext==="function";
 const video=playback&&typeof canvas.captureStream==="function"&&globalThis.MediaRecorder?.isTypeSupported?.(codec);
 const preview=tag("div");preview.className="clip-preview";preview.hidden=true;
 let active,cache,player,previewURL;
 function clearPreview(){
  if(!player)return;
  player.onerror=null;player.pause();player.removeAttribute("src");player.load();
  URL.revokeObjectURL(previewURL);
  player=previewURL=undefined;
  preview.replaceChildren();preview.hidden=true;
 }
 function review(blob){
  clearPreview();
  player=tag("video");
  player.controls=true;player.playsInline=true;player.preload="metadata";
  player.setAttribute("aria-label","Last recorded WebM");
  player.onerror=()=>{
   clearPreview();
   status.textContent="The recorded WebM could not be played in this browser.";
  };
  previewURL=URL.createObjectURL(blob);
  player.src=previewURL;
  const remove=tag("button","Close preview");remove.type="button";remove.onclick=clearPreview;
  preview.replaceChildren(tag("strong","Review WebM recording"),player,remove);
  preview.hidden=false;
 }
 const it=document.getElementById("login-language")?.value==="it";
 const coverLabel=tag("label",it?"Copertina PNG locale · ritaglio centrale a due colori":"Local PNG cover · duotone center crop");
 const art=tag("input");art.type="file";art.accept="image/png";art.id="clip-cover";
 const coverInfo=tag("p");coverInfo.id="clip-cover-info";coverInfo.setAttribute("role","status");
 const clearArt=tag("button",it?"Rimuovi copertina":"Remove cover");clearArt.type="button";clearArt.hidden=true;
 coverLabel.append(art);
 const hint=tag("small",it?"Solo per PNG e WebM. PNG statico RGB/RGBA a 8 bit, fino a 4 MiB e 4 MP.":"PNG and WebM only. Static 8-bit RGB/RGBA PNG up to 4 MiB and 4 MP.");
 coverLabel.append(hint);
 const artwork=tag("div");artwork.append(coverLabel,coverInfo,clearArt);
 artwork.hidden=typeof globalThis.createImageBitmap!=="function";
 let cover,loading=false;
 clearArt.onclick=()=>{
  if(loading||active)return;
  cover=undefined;clearArt.hidden=true;coverInfo.textContent="";refresh();
 };
 art.onchange=async()=>{
  const file=art.files[0];art.value="";
  if(!file||active||loading)return;
  loading=true;clearPreview();
  for(const control of [art,clearArt,...actions.children])control.disabled=true;
  cover=undefined;clearArt.hidden=true;
  coverInfo.textContent=it?"Lettura della copertina…":"Reading cover…";
  try{
   const selected=await makeCover(file);
   if(!root.isConnected)return;
   cover=selected;clearArt.hidden=false;
   coverInfo.textContent=cover.w+" × "+cover.h+(it?" · Luma media del ritaglio ":" · Mean crop luma ")+(cover.mean*100).toFixed(1)+"%";
  }catch{
   coverInfo.textContent=it?"PNG non valido o non supportato. Copertina rimossa.":"Invalid or unsupported PNG. Cover removed.";
  }finally{
   loading=false;
   for(const control of [art,clearArt,...actions.children])control.disabled=false;
   if(root.isConnected)refresh();
  }
 };
 function plan(){
  const clip=selectClip(wav,start.valueAsNumber,end.valueAsNumber);
  const cues=trimCues(captions(text.value,wav.millis),clip);
  const bins=cover?640:896;
  if(!cache||cache.start!==clip.start||cache.end!==clip.end||cache.bins!==bins)
   cache={start:clip.start,end:clip.end,bins,stats:analyze(clip,bins)};
  const stats=cache.stats;
  paint(canvas,{clip,cues,stats,cover});
  details.replaceChildren(tag("p",clip.frames+" frames · "+clip.rate+" Hz · "+cues.length+" captions"));
  stats.forEach(({peak,rms,rails},i)=>details.append(tag("p","Channel "+(i+1)+" · Peak "+db(peak)+" · RMS "+db(rms)+" · "+rails+" full-scale samples")));
  if(cues.length){
   const review=tag("details");
   review.append(tag("summary","Review included captions"));
   for(const c of cues)review.append(tag("p",stamp(c.start)+" – "+stamp(c.end)+" · "+c.text));
   details.append(review);
  }
  return {clip,cues,stats,cover};
 }
 function refresh(){
  clearPreview();
  try{plan();status.textContent="";}catch(e){
   details.replaceChildren();canvas.getContext("2d").clearRect(0,0,960,540);status.textContent=e.message;
  }
 }
 for(const field of [start,end,text])field.oninput=refresh;
 pick.onchange=async()=>{
  const file=pick.files[0];if(!file||active)return;
  const previous=text.value;
  pick.disabled=true;
  try{
   if(file.size>65536)throw Error("Choose a subtitle file up to 64 KiB.");
   const lines=importCaptions(new Uint8Array(await file.arrayBuffer()),wav.millis);
   if(active||!root.isConnected||text.value!==previous)return;
   if(previous.trim()&&!confirm("Replace all current captions with this file?"))return;
   text.value=lines;refresh();
  }catch(e){status.textContent=e.message;}
  finally{pick.value="";pick.disabled=Boolean(active);}
 };
 function action(title,work,timed=false){
  const btn=tag("button",title);btn.type="button";
  btn.onclick=async()=>{
   if(active||loading)return;
   if(timed)clearPreview();else player?.pause();
   const session=active=new AbortController();
   status.textContent="";
   const controls=[start,end,text,pick,art,clearArt,...actions.children];
   for(const c of controls)c.disabled=true;
   stop.hidden=!timed;
   try{
    const current=plan();
    const result=await work(current,session.signal);
    if(!session.signal.aborted&&result){
     const [ext,blob]=result;
     if(!blob?.size||blob.size>maxBytes)throw Error("Output missing or too large.");
     download(stem+"."+ext,[blob]);
     if(ext==="webm"&&root.isConnected)review(blob);
    }
    if(timed){paint(canvas,current);status.textContent=session.signal.aborted?"Stopped.":"Finished.";}
   }catch(e){status.textContent=e.message;}
   finally{for(const c of controls)c.disabled=false;stop.hidden=true;active=null;}
  };
  actions.append(btn);
 }
 const cancel=()=>active?.abort();
 stop.onclick=cancel;
 function visible(){if(document.hidden){cancel();player?.pause();}}
 const progress=ms=>{status.textContent=stamp(ms);};
 if(playback)action("Play", (current,signal)=>play(canvas,current,false,signal,progress),true);
 action("Download WAV",({clip})=>["wav",new Blob([waveBytes(clip)],{type:"audio/wav"})]);
 action("Download PNG",async()=>["png",await new Promise(resolve=>canvas.toBlob(resolve,"image/png"))]);
 if(video)action("Record WebM",(current,signal)=>play(canvas,current,true,signal,progress).then(b=>["webm",b]),true);
 for(const ext of ["srt","vtt"])action("Download "+ext.toUpperCase(),({cues})=>
  [ext,new Blob([subtitles(cues,ext)],{type:ext==="vtt"?"text/vtt":"application/x-subrip"})]);
 action("Attach WAV to chat",({clip})=>{
  if(clip.samples.byteLength+44>3*1024**2)throw Error("Shorten the clip to 3 MiB or less for chat.");
  stage(new File([waveBytes(clip)],stem+".wav",{type:"audio/wav"}));
 });
 action("Attach captions to chat",({cues})=>{
  const transcript=subtitles(cues,"vtt");
  if(new TextEncoder().encode(transcript).length>12000)throw Error("Choose a shorter excerpt for chat (12,000 bytes).");
  attach(stem+".vtt",transcript);
 });
 root.append(title,tag("small","Local processing · "+wav.millis+" ms · Only explicit attachments go to chat. Review before sending."),
  canvas,details,fields,artwork,importLabel,label,tag("small","A cue crossing a cut keeps its full text. Review captions before sharing."),actions,stop,status,preview,tag("small",video?"WebM records the selection in real time (1–60 seconds). Keep this tab visible.":"WebM recording unavailable in this browser."));
 if(!playback)root.append(tag("small","Audio playback unavailable in this browser."));
 parent.append(root);refresh();document.addEventListener("visibilitychange",visible);
 return ()=>{cancel();clearPreview();document.removeEventListener("visibilitychange",visible);root.remove();};
}
