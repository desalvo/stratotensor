// SPDX-License-Identifier: EUPL-1.2
// Deterministic local text exports. No model invocation, network or active content.
export const localFormats=Object.freeze(["txt","md","json","html"]);
const escapeHtml=s=>s.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
export function exportText(title,text,format){
  if(typeof title!=="string"||!title.trim()||title.length>120||typeof text!=="string"||!text.trim()||text.length>262144||!localFormats.includes(format))throw Error("Invalid text artifact");
  const name=title.normalize("NFKC").replace(/[^a-zA-Z0-9_-]+/g,"-").replace(/^-+|-+$/g,"").slice(0,80)||"document";
  let content,mime;
  switch(format){
    case "txt":content=title+"\n\n"+text+"\n";mime="text/plain";break;
    case "md":content="# "+title.replace(/[\r\n]/g," ")+"\n\n"+text+"\n";mime="text/markdown";break;
    case "json":content=JSON.stringify({title,text},null,2)+"\n";mime="application/json";break;
    case "html":content='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>'+escapeHtml(title)+'</title><style>body{font:16px/1.6 system-ui,sans-serif;max-width:48rem;margin:3rem auto;padding:1rem}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}</style></head><body><h1>'+escapeHtml(title)+'</h1><pre>'+escapeHtml(text)+'</pre></body></html>';mime="text/html";break;
  }
  return {filename:name+"."+format,content,mime};
}
