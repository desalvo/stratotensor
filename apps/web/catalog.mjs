// SPDX-License-Identifier: EUPL-1.2
export const sources = Object.freeze({
  hf: {name:"Hugging Face Hub", mode:"api"},
  modelscope:{name:"ModelScope", mode:"external", url:"https://modelscope.cn/models"},
  ollama:{name:"Ollama Library", mode:"external", url:"https://ollama.com/search"},
  local:{name:"Local catalog", mode:"local"},
  registry:{name:"Private / OCI registry", mode:"planned"}
});
export function hfSearchUrl(query, format, sort) {
  if(typeof query!=="string" || query.length>120 || !["","gguf","safetensors"].includes(format) ||
     !["downloads","likes","lastModified"].includes(sort)) throw new Error("Invalid search options");
  const url=new URL("https://huggingface.co/api/models");
  url.searchParams.set("limit","30");
  url.searchParams.set("sort",sort);
  url.searchParams.set("direction","-1");
  url.searchParams.set("full","true");
  if(query.trim()) url.searchParams.set("search",query.trim());
  if(format) url.searchParams.set("filter",format);
  return url;
}
export function repoId(id) {
  if(typeof id!=="string" || id.length>192 || !/^[A-Za-z0-9][A-Za-z0-9_.-]*(\/[A-Za-z0-9][A-Za-z0-9_.-]*)?$/.test(id) || id.includes("..")) throw new Error("Invalid repository");
  return id.split("/").map(encodeURIComponent).join("/");
}
export function hfRepoUrl(id) { return new URL("https://huggingface.co/"+repoId(id)); }
export function hfFilesUrl(id) { return new URL("https://huggingface.co/api/models/"+repoId(id)); }
export function hfDownloadUrl(id, revision, filename) {
  if(typeof revision!=="string" || !/^[0-9a-f]{40}$/i.test(revision)) throw new Error("Unpinned revision");
  if(typeof filename!=="string" || filename.length>512 || !/\.(gguf|safetensors)$/i.test(filename)) throw new Error("Unsupported file");
  const segments=filename.split("/");
  if(segments.some(s=>!s || s==="." || s===".." || /[\\\u0000-\u001f]/.test(s))) throw new Error("Invalid file path");
  return new URL("https://huggingface.co/"+repoId(id)+"/resolve/"+revision+"/"+segments.map(encodeURIComponent).join("/")+"?download=true");
}
export function normalizeModel(x) {
  if(!x || typeof x!=="object") return null;
  try { repoId(x.id); } catch {return null;}
  const tags=Array.isArray(x.tags)?x.tags:[];
  return {id:x.id,task:typeof x.pipeline_tag==="string"?x.pipeline_tag:"Unspecified",
    license:tags.find(t=>typeof t==="string"&&t.startsWith("license:"))?.slice(8) || "Unknown",
    downloads:Number.isSafeInteger(x.downloads)&&x.downloads>=0?x.downloads:null,
    gated:Boolean(x.gated),formats:["gguf","safetensors"].filter(f=>tags.includes(f))};
}
