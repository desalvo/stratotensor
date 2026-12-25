// SPDX-License-Identifier: EUPL-1.2
// Loopback-only test fixture. Pace opaque TCP bytes without terminating TLS.
import {createServer,connect} from "node:net";
import {Transform} from "node:stream";
import {once} from "node:events";
import {performance} from "node:perf_hooks";

export async function constrainedLink(port,run){
  if(!Number.isInteger(port)||port<1||port>65535)throw Error("Invalid lab port");
  const sockets=new Set();
  const stats={bytesUp:0,bytesDown:0,oneWayMs:40,bitsPerSecond:1000000};
  function shape(counter){
    let available=0;
    return new Transform({transform(chunk,encoding,next){
      stats[counter]+=chunk.length;
      const now=performance.now();
      available=Math.max(available,now+stats.oneWayMs)+8000*chunk.length/stats.bitsPerSecond;
      setTimeout(()=>next(null,chunk),Math.ceil(available-now));
    }});
  }
  const proxy=createServer({allowHalfOpen:true},client=>{
    const peer=connect({host:"127.0.0.1",port,allowHalfOpen:true});
    for(const s of [client,peer]){
      sockets.add(s);
      s.setTimeout(8000,()=>s.destroy());
      s.on("error",()=>{client.destroy();peer.destroy();});
      s.on("close",()=>sockets.delete(s));
    }
    client.pipe(shape("bytesUp")).pipe(peer);
    peer.pipe(shape("bytesDown")).pipe(client);
  });
  proxy.listen(0,"127.0.0.1");
  await once(proxy,"listening");
  try{
    const start=performance.now();
    await run(proxy.address().port);
    return {...stats,elapsedMs:Math.round(performance.now()-start)};
  }finally{
    for(const socket of sockets)socket.destroy();
    await new Promise(resolve=>proxy.close(resolve));
  }
}
