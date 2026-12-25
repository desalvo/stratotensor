// SPDX-License-Identifier: EUPL-1.2
if(process.env.STRATO_MCP!=="1")throw Error("MCP disabled. Set STRATO_MCP=1 to opt in.");
import {createMcpHttp} from "./http.mjs";
const port=Number(process.env.STRATO_MCP_PORT||8766);
if(!Number.isInteger(port)||port<1024||port>65535)throw Error("Invalid port");
const server=createMcpHttp(process.env.STRATO_MCP_TOKEN,port,null,{sse:process.env.STRATO_MCP_SSE==="1"});
server.listen(port,"127.0.0.1",()=>console.error("Read-only MCP preview listening on loopback; configure TLS proxy for remote access"));
