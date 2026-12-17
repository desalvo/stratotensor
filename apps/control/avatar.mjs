// SPDX-License-Identifier: EUPL-1.2
import {createHash} from "node:crypto";

// Server-side only. No browser referrer, address or credentials reach the avatar host.
export async function gravatar(user,enabled,request=fetch){
 if(!enabled||!user?.gravatar||!user.email?.trim())return null;
 const hash=createHash("sha256").update(user.email.trim().toLowerCase()).digest("hex");
 try{
  const response=await request("https://gravatar.com/avatar/"+hash+"?s=96&r=g&d=404",{
   redirect:"error",credentials:"omit",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(2200),
   headers:{Accept:"image/jpeg, image/png, image/webp"}
  });
  const type=response.headers.get("content-type")?.split(";")[0];
  if(!response.ok||!["image/jpeg","image/png","image/webp"].includes(type)||
     Number(response.headers.get("content-length"))>131072){await response.body?.cancel();return null;}
  const parts=[];let size=0;
  for await(const part of response.body){
   size+=part.length;if(size>131072)return null;
   parts.push(part);
  }
  const bytes=Buffer.concat(parts);
  const valid=type==="image/jpeg"?bytes.subarray(0,3).toString("hex")==="ffd8ff":
   type==="image/png"?bytes.subarray(0,8).toString("hex")==="89504e470d0a1a0a":
    bytes.subarray(0,4).toString()==="RIFF"&&bytes.subarray(8,12).toString()==="WEBP";
  if(valid)return "data:"+type+";base64,"+bytes.toString("base64");
 }catch{/* Use initials on timeout, missing avatar, network or format errors. */}
 return null;
}
