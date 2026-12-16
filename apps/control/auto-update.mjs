// SPDX-License-Identifier: EUPL-1.2
// One-shot updater for explicitly configured optional plugins. Use an OS timer.
import {readFile,stat} from "node:fs/promises";
import {spawnSync} from "node:child_process";
import {fileURLToPath,pathToFileURL} from "node:url";
import {isAbsolute} from "node:path";
import {channels,githubAsset} from "./plugins.mjs";
const cli=fileURLToPath(new URL("./cli.mjs",import.meta.url));
export function validatePolicy(config){
  if(!config||config.schema!==1||!Array.isArray(config.plugins)||config.plugins.length>64)throw Error("Invalid update policy");
  const seen=new Set();
  return config.plugins.map(p=>{
    if(!p||typeof p.id!=="string"||!/^[a-z][a-z0-9-]{0,62}$/.test(p.id)||!channels.includes(p.channel)||
       typeof p.publicKey!=="string"||!isAbsolute(p.publicKey)||typeof p.autoApply!=="boolean")throw Error("Invalid component policy");
    githubAsset(p.url);
    const key=p.id+"."+p.channel;if(seen.has(key))throw Error("Duplicate component policy");seen.add(key);
    return {id:p.id,channel:p.channel,url:p.url,publicKey:p.publicKey,autoApply:p.autoApply};
  });
}
export async function main(configPath){
  const s=await stat(configPath);if(!s.isFile()||s.size>65536)throw Error("Invalid update policy file");
  const entries=validatePolicy(JSON.parse(await readFile(configPath,"utf8")));
  let failed=false;
  for(const p of entries){
    const command=p.autoApply?"update":"check";
    const run=spawnSync(process.execPath,[cli,"plugin",command,p.id,p.channel,p.url,p.publicKey],
      {encoding:"utf8",timeout:60000,maxBuffer:1024*1024,windowsHide:true});
    if(run.error||run.status!==0){failed=true;console.error(JSON.stringify({id:p.id,channel:p.channel,status:"failed"}));continue;}
    const report=JSON.parse(run.stdout);
    console.log(JSON.stringify({id:p.id,channel:p.channel,status:report.status,version:report.manifest.version,sequence:report.manifest.sequence}));
  }
  return failed?1:0;
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  if(process.argv.length!==3){console.error("Usage: node apps/control/auto-update.mjs /absolute/policy.json");process.exitCode=2;}
  else main(process.argv[2]).then(code=>{process.exitCode=code;}).catch(e=>{console.error(e.message);process.exitCode=1;});
}
