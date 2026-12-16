// SPDX-License-Identifier: EUPL-1.2
export const tasks=Object.freeze({
  chat:{label:"Chat / text",capability:"text-generation",outputs:["txt","md","json","html","pdf","docx","pptx","xlsx","csv","odt","ods","odp"]},
  image:{label:"Generate image",capability:"text-to-image",outputs:["png","jpg","webp"]},
  editImage:{label:"Edit image",capability:"image-to-image",input:"image",outputs:["png","jpg","webp"]},
  video:{label:"Generate video",capability:"text-to-video",outputs:["mp4","webm","gif"]},
  animate:{label:"Animate image",capability:"image-to-video",input:"image",outputs:["mp4","webm","gif"]},
  audio:{label:"Generate audio / music",capability:"text-to-audio",outputs:["wav","flac","mp3","ogg"]},
  speech:{label:"Text to speech",capability:"text-to-speech",outputs:["wav","flac","mp3","ogg"]},
  vision:{label:"Analyze image",capability:"image-understanding",input:"image",outputs:["txt","md","json","pdf","docx"]},
  videoAnalysis:{label:"Analyze video",capability:"video-understanding",input:"video",outputs:["txt","md","json","pdf","docx"]},
  transcription:{label:"Transcribe audio",capability:"speech-to-text",input:"audio",outputs:["txt","md","srt","vtt","json","docx"]},
  agent:{label:"Agent / MCP",capability:"tool-calling",outputs:["txt","md","json","pdf","docx","pptx","xlsx"]}
});
const extensions=Object.freeze({png:"image",jpg:"image",jpeg:"image",webp:"image",gif:"image",mp4:"video",webm:"video",mov:"video",mkv:"video",wav:"audio",flac:"audio",mp3:"audio",ogg:"audio",m4a:"audio",pdf:"document",docx:"document",pptx:"document",xlsx:"document",odt:"document",ods:"document",odp:"document",txt:"text",md:"text",csv:"text",json:"text",html:"document",htm:"document",rtf:"document"});
export function attachmentInfo(file){
  const name=file?.name,size=file?.size;
  if(typeof name!=="string"||!name||name.length>255||/[\\/\u0000-\u001f]/.test(name)||!Number.isSafeInteger(size)||size<=0||size>512*1024*1024)throw Error("Invalid file or preview size limit");
  const ext=name.split(".").pop().toLowerCase(),kind=extensions[ext];
  if(!kind)throw Error("Unsupported attachment format");
  return {name,size,kind,ext};
}
export function planRequest(task,format,prompt,attachments=[]){
  const spec=Object.hasOwn(tasks,task)?tasks[task]:null;
  if(!spec||!spec.outputs.includes(format)||typeof prompt!=="string"||!prompt.trim()||prompt.length>16000||!Array.isArray(attachments)||attachments.length>8)throw Error("Invalid request draft");
  if(spec.input&&!attachments.some(a=>a.kind===spec.input))throw Error("This task requires a "+spec.input+" attachment");
  return {task,format,prompt,requiredCapability:spec.capability,attachments,execution:"unavailable"};
}
export function sourceUrl(raw){
  if(typeof raw!=="string"||raw.length>2048)throw Error("Invalid source URL");
  const u=new URL(raw);
  if(!["https:","http:"].includes(u.protocol)||u.username||u.password)throw Error("Only HTTP(S) URLs without embedded credentials are accepted");
  u.hash="";
  return u.href;
}
export function mcpDraft(name,endpoint){
  if(typeof name!=="string"||!name.trim()||name.length>80||typeof endpoint!=="string"||endpoint.length>2048)throw Error("Invalid MCP configuration");
  const u=new URL(endpoint);
  if(u.protocol!=="https:"||u.username||u.password||u.search||u.hash)throw Error("Use an HTTPS endpoint without credentials, query or fragment");
  return {name:name.trim(),endpoint:u.href,transport:"streamable-http",enabled:false};
}
function tokens(text){return (text.toLowerCase().match(/[\p{L}\p{N}]+/gu)||[]).filter(t=>t.length>1).slice(0,20000);}
export function chunkText(text){
  if(typeof text!=="string"||text.length>262144)throw Error("Text source exceeds preview limit");
  const out=[];
  for(let offset=0;offset<text.length;offset+=900){
    const value=text.slice(offset,offset+1200).trim();
    if(value)out.push({offset,text:value});
  }
  return out;
}
// Local lexical preview, not embeddings or LLM generation. No network.
export function searchText(sources,query,limit=5){
  if(typeof query!=="string"||query.length>1000||!Number.isInteger(limit)||limit<1||limit>20)throw Error("Invalid search");
  const terms=new Set(tokens(query)),results=[];
  if(!terms.size)return results;
  for(const source of sources){
    if(source.kind!=="text")continue;
    for(const chunk of chunkText(source.text)){
      const words=new Set(tokens(chunk.text));
      const score=[...terms].filter(t=>words.has(t)).length;
      if(score)results.push({source:source.name,offset:chunk.offset,text:chunk.text,score});
    }
  }
  return results.sort((a,b)=>b.score-a.score).slice(0,limit);
}
