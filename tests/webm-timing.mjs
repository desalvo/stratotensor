// SPDX-License-Identifier: EUPL-1.2
import assert from "node:assert/strict";

// Deterministic 80 ms windowed noise burst, centered on the second boundary.
// The existing full-scale samples at the cut boundaries stay untouched.
export function markPulse(pcm){
  assert.equal(pcm.length,32000);
  let seed=73;
  for(let i=0;i<640;i++){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    const window=Math.sin(Math.PI*i/639)**2;
    pcm.writeInt16LE(Math.round((seed/2**31-1)*18000*window),2*(7680+i));
  }
}

export async function verifyRecording(player,recording){
  // Decode the exported audio independently and measure the actual inline player.
  const result=await player.evaluate(async (video,encoded)=>{
    const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0));
    const audio=await new OfflineAudioContext(1,1,48000).decodeAudioData(bytes.slice().buffer);
    const samples=audio.getChannelData(0);
    let energy=0,weighted=0,inside=0;
    for(let i=0;i<samples.length;i++){
      const t=i/audio.sampleRate;
      if(t<.12||t>audio.duration-.12)continue; // Ignore the two edge impulses.
      const power=samples[i]**2;
      energy+=power;weighted+=t*power;
      if(Math.abs(t-.5)<.15)inside+=power;
    }

    const canvas=document.createElement("canvas");
    canvas.width=960;canvas.height=1;
    const ctx=canvas.getContext("2d",{willReadFrequently:true});
    const muted=video.muted;video.muted=true;
    const positions=[],centers=[];
    let timer,callback;
    function frame(_,info){
      // Read a scanline through the white playhead below the mono waveform.
      ctx.drawImage(video,0,350,960,1,0,0,960,1);
      const row=ctx.getImageData(0,0,960,1).data;
      for(let x=40;x<920;x++){
        const j=x*4;
        if(Math.min(row[j],row[j+1],row[j+2])>170){
          const position=(x-32)/896;
          positions.push(position);
          centers.push(info.mediaTime+.5-position);
          break;
        }
      }
      callback=video.requestVideoFrameCallback(frame);
    }
    try{
      await new Promise((resolve,reject)=>{
        timer=setTimeout(()=>reject(Error("WebM playback timed out")),12000);
        video.addEventListener("error",()=>reject(Error("WebM playback failed: "+video.error?.message)),{once:true});
        video.onended=()=>resolve();
        callback=video.requestVideoFrameCallback(frame);
        video.play().catch(reject);
      });
      centers.sort((a,b)=>a-b);
      return {width:video.videoWidth,height:video.videoHeight,videoSeconds:video.currentTime,
        frames:positions.length,travel:positions.at(-1)-positions[0],videoCenter:centers[Math.floor(centers.length/2)],
        audioSeconds:audio.duration,audioCenter:weighted/energy,rms:Math.sqrt(energy/samples.length),fraction:inside/energy};
    }finally{
      clearTimeout(timer);video.cancelVideoFrameCallback(callback);
      video.onended=null;video.pause();video.muted=muted;
    }
  },recording.toString("base64"));
  console.log("WebM decoded timing",JSON.stringify(result));
  assert.deepEqual([result.width,result.height],[960,540]);
  assert.ok(result.frames>=3&&result.travel>.3,"No moving playhead in decoded video");
  assert.ok(Math.abs(result.videoSeconds-1)<.25&&Math.abs(result.audioSeconds-1)<.2,"Wrong clip duration");
  assert.ok(result.rms>.015&&result.fraction>.8&&Math.abs(result.audioCenter-.5)<.12,"Missing or misplaced audio pulse");
  assert.ok(Math.abs(result.videoCenter-result.audioCenter)<.18,"Playhead and audio pulse differ by at least 180 ms");
}
