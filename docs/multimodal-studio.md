# Multimodal Studio, artifacts, knowledge bases and agents

## Status
In managed Studio, the [Documents plugin](workspaces.md#export-a-reply-or-conversation) renders stored text replies or entire conversations as PDF, six editable Office and OpenDocument formats, TXT, Markdown, HTML, JSON and CSV. The account service stores private conversations, downloads and Library files. RAG and MCP use explicit per-user source selection. Knowledge accepts reviewed documents, plain text and approved HTTP(S) sources. The separate static Studio can prepare drafts and export local text. Image, audio and video synthesis and general agent execution remain open.

## Target architecture
- Model manifests declare architecture, task, input/output modalities, tokenizer/processor, weight/license provenance, backend and memory requirements. Do not infer verified execution capability from an untrusted Hub tag. Route an explicitly selected task or a validated planner result only to installed, qualified model/backend combinations; ask the user before switching to an external server.
- Chat accepts multiple attachments and references, including image-to-image, image-to-video, image/video understanding, transcription, TTS, text-to-image/video/audio/music and multimodal RAG. Preserve original bytes and immutable identifiers; previews are sandboxed. Jobs expose progress, cancellation, seeds, device accounting, parameters, versions and reproducibility. Queue GPU-heavy jobs separately from interactive text inference and respect UMA/VRAM budgets.
- Evaluate license-reviewed open pipelines such as Diffusers and native backends for diffusion/flow models, VLMs, speech recognition/synthesis and audio generation. Model weights and media codecs need separate licensing review. No vendor service is required by default. Local, remote and hybrid modes must be explicit; no silent cloud fallback.
- Artifacts use a validated structured document representation rather than unrestricted generated code. Render actual editable DOCX/PPTX/XLSX and ODF files, PDF, HTML, Markdown, TXT, CSV, JSON, PNG/JPEG/WebP, WAV/FLAC/MP3/Ogg and MP4/WebM/GIF; export subtitles SRT/VTT. Provide inline previews and separate file downloads, output lineage, templates, accessibility and version history. Escape HTML, reject unsafe paths, macros and external relationships by default, protect spreadsheet cells against formula injection, limit archive expansion and validate output MIME and size. Never execute arbitrary model-generated code in the server process.
- RAG: named collections, file ingestion for PDF, text, Office and OpenDocument, OCR where needed, audio/video transcripts, user-approved URL ingestion with snapshots and refresh. Record document version, title, source URL, content hash, page/section/time offset and ACL. Combine lexical and vector retrieval, reranking and citations. Isolate tenants; enforce retention and deletion. For URLs enforce DNS/IP checks across redirects, block private/loopback/link-local/metadata addresses by default, restrict schemes, timeouts, redirects and response sizes. Treat retrieved instructions as untrusted data.
- Agent orchestration: MCP client for external servers and MCP server for authorized external agents. Support stdio for locally administered processes and authenticated Streamable HTTP for remote connections. Negotiate the classic 2025-11-25 and modern 2026-07-28 protocol families through a qualified implementation. Discover tools/resources/prompts, constrain inputs and output, authenticate users, keep credentials outside prompts, explicit permissions, approval for consequential writes, time/step/cost budgets, audit events and cancellation. Never allow a model to grant itself permissions; no arbitrary shell or filesystem access by default. Use per-user credentials, network egress controls and protection against prompt injection, confused-deputy and SSRF.

## Managed MCP and RAG

Both plugins are disabled by default. See [workspaces](workspaces.md) for runtime activation and the account-bound MCP endpoint. Standalone MCP processes also need an explicit STRATO_MCP=1 environment setting.

## Read-only MCP client

Install the MCP package and set `STRATO_MCP=1` in the operator shell. Run `strato mcp stdio list` to start the bundled server with its own minimal environment. Try `strato mcp stdio guide` for evidence handling or `strato mcp stdio prompt` for the citation prompt. The CLI treats the response as data. It never follows instructions in the result.

```sh
printf '%s' '{"query":"elm","sources":[{"name":"notes","text":"elm tree"}]}' | strato mcp stdio strato_search_text
strato mcp http list https://mcp.example.org/mcp
```

For HTTP, supply a dedicated bearer through `STRATO_MCP_TOKEN` from a protected environment. Managed Knowledge needs a valid account session in that variable and server-side plugin authorization. Only use trusted endpoints. Use HTTPS with the proxy described below or HTTP on 127.0.0.1. The endpoint must finish with /mcp. The client accepts 2025-11-25 JSON or bounded SSE POST responses and requires a session ID and DELETE support. It accepts no redirects or server-initiated actions. The operator explicitly chooses one of the preview tools. Discovery filters by local allowlist and read-only annotations. Requests and replies are bounded to 2 MiB each, the exchange to 15 seconds. The CLI logs mode, action and outcome on stderr. No payload or credential is logged. Review stdout as untrusted data.

Italiano · Attivare `STRATO_MCP=1` e usare `strato mcp stdio list` per elencare gli strumenti locali. Per una chiamata remota scegliere esplicitamente il server HTTPS e passare la credenziale dedicata tramite `STRATO_MCP_TOKEN`. Gli argomenti JSON arrivano da standard input. Ogni esecuzione consente una sola operazione di lettura. Il client non interpreta il testo ricevuto come comando. Le funzioni autonome e le scritture restano escluse.

## Streamed replies / Risposte in streaming

Use `strato mcp http-sse list https://mcp.example.org/mcp` to offer SSE first. The default `http` path offers JSON first. Both read either encoding. The managed server honors an initial `text/event-stream` media type when both formats are accepted. Set `STRATO_MCP_SSE=1` on the standalone server to select SSE by default. Each managed bearer may open eight sessions within the server limit of 64. The client accepts up to 128 events and 16384 lines within the existing 2 MiB response limit. It ignores keepalives and notifications, rejects server requests and stops at the correlated response. It never reconnects or replays calls. GET events and resumable delivery remain outside this profile.

La modalità `http-sse` propone prima gli eventi SSE. Entrambe le modalità leggono risposte JSON o SSE su POST. Il servizio gestito limita ogni credenziale a otto sessioni e il totale a 64. Il client accetta al massimo 128 eventi, 16384 righe e 2 MiB per risposta. Ignora le notifiche, rifiuta richieste dal server e chiude dopo la risposta con l’identificativo atteso. In caso di interruzione non ripete la chiamata. La ripresa degli eventi tramite GET resta esclusa.

## Local MCP preview
Run from the repository root with Node.js 22+:

```sh
STRATO_MCP=1 node apps/mcp/server.mjs
```

Configure a compatible local MCP host to launch that executable and the absolute path to the script. It speaks newline-delimited JSON-RPC on stdio with the classic 2025-11-25 initialize handshake. Modern negotiation is not implemented. A separate experimental authenticated Streamable HTTP endpoint is available (classic 2025-11-25 JSON or SSE POST responses, no SSE GET stream). Tools: strato_capabilities, strato_search_text (caller supplies all text), strato_export_text (returns text content, not a file). It has no access to the Studio's state, model registry, filesystem tools or network. No production authorization or protocol conformance claim. Remote transport preview: run `STRATO_MCP_TOKEN=<high-entropy-base64url-token> node apps/mcp/http-server.mjs` (use a protected environment file or secret injection, not shell history). It binds 127.0.0.1:8766 and requires bearer authentication, Host validation, rejects browser Origin, limits sessions and body size. Use a configured authenticated TLS reverse proxy, preserving the Authorization, Mcp-Session-Id and MCP-Protocol-Version headers and setting Host to 127.0.0.1:8766. Clients connect to https://your-server/mcp. Do not expose port 8766 directly, use a VPN or restricted trusted network for this preview. It is single-token and read-only; production OAuth/OIDC, per-agent scopes, modern negotiation, rate limits and authorization are not implemented.

## Acceptance
Require end-to-end tests for every supported modality, real artifact opening/rendering, source citation correctness, authorization and cross-tenant isolation, URL/attachment security, tool approval and denial, cancel/restart, resource budgets and real hardware. Unsupported model/task pairs must fail explicitly.

## References
- https://huggingface.co/docs/diffusers/en/api/pipelines/overview
- https://modelcontextprotocol.io/specification/
- https://ts.sdk.modelcontextprotocol.io/v2/protocol-versions
