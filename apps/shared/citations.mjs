// SPDX-License-Identifier: EUPL-1.2
// A reference check never certifies that a passage supports a statement.
export const ragPrefix="Answer the question using relevant quoted excerpts below.";
export function suppliedCount(prompt){
 if(typeof prompt!=="string"||!prompt.startsWith(ragPrefix))return 0;
 const boundary="\nExcerpts:\n",at=prompt.lastIndexOf(boundary);
 if(at<0)return 0;
 const lines=prompt.slice(at+boundary.length).split("\n");
 if(lines.length>3)return 0;
 for(const [i,line] of lines.entries()){
  const marker="[S"+(i+1)+"] ";
  if(!line.startsWith(marker))return 0;
  try{if(typeof JSON.parse(line.slice(marker.length))!=="string")return 0;}catch{return 0;}
 }
 return lines.length;
}
export function citationReview(text,count){
 if(!Number.isInteger(count)||count<1||count>3||typeof text!=="string")return null;
 const cited=new Set(),unknown=new Set();
 let more=false;
 for(const [label,n] of text.matchAll(/\[S([0-9]+)\]/g)){
  if(n.length===1&&Number(n)>=1&&Number(n)<=count)cited.add(label);
  else if(unknown.size<5||unknown.has(label))unknown.add(label.length<=12?label:"[S…]");
  else more=true;
 }
 const status=unknown.size?"unknown":cited.size?"in-range":"missing";
 const allowed=Array.from({length:count},(_,i)=>"[S"+(i+1)+"]").join(", ");
 const message=status==="unknown"?"Unknown reference "+[...unknown].join(", ")+(more?" and others":"")+". Supplied "+allowed+". Check the answer before sharing.":
  status==="missing"?"No reference in the reply. Supplied "+allowed+". Check the answer against the excerpts.":
  "Reference numbers match the supplied excerpts. Check that the passages support the answer.";
 return {status,supplied:count,cited:[...cited],unknown:[...unknown],more,message};
}
