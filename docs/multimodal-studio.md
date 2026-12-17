# Multimodal Studio, artifacts, knowledge bases and agents

## Status
This is a development preview, not a multimodal inference engine. The Studio can validate request drafts and required modalities, retain attachment metadata in the current session, search user-provided text in memory, retain unprocessed document/URL references, export manually supplied text as TXT/Markdown/HTML/JSON, and save disabled MCP endpoint drafts. An optional authenticated local CPU text conversation connects through the control bridge with bounded token snapshots and cooperative stop (under qualification); multimedia drafts, media synthesis, PDF/Office parsing, URL fetching and agent execution remain separate and non-executing. See [resident service](reference-service.md). The local MCP preview is a separate read-only process.

## Target architecture
- Model manifests declare architecture, task, input/output modalities, tokenizer/processor, weight/license provenance, backend and memory requirements. Do not infer verified execution capability from an untrusted Hub tag. Route an explicitly selected task or a validated planner result only to installed, qualified model/backend combinations; ask the user before switching to an external server.
- Chat accepts multiple attachments and references, including image-to-image, image-to-video, image/video understanding, transcription, TTS, text-to-image/video/audio/music and multimodal RAG. Preserve original bytes and immutable identifiers; previews are sandboxed. Jobs expose progress, cancellation, seeds, device accounting, parameters, versions and reproducibility. Queue GPU-heavy jobs separately from interactive text inference and respect UMA/VRAM budgets.
- Evaluate license-reviewed open pipelines such as Diffusers and native backends for diffusion/flow models, VLMs, speech recognition/synthesis and audio generation. Model weights and media codecs need separate licensing review. No vendor service is required by default. Local, remote and hybrid modes must be explicit; no silent cloud fallback.
- Artifacts use a validated structured document representation rather than unrestricted generated code. Render actual editable DOCX/PPTX/XLSX and ODF files, PDF, HTML, Markdown, TXT, CSV, JSON, PNG/JPEG/WebP, WAV/FLAC/MP3/Ogg and MP4/WebM/GIF; export subtitles SRT/VTT. Provide inline previews and separate file downloads, output lineage, templates, accessibility and version history. Escape HTML, reject unsafe paths, macros and external relationships by default, protect spreadsheet cells against formula injection, limit archive expansion and validate output MIME and size. Never execute arbitrary model-generated code in the server process.
- RAG: named collections, file ingestion for PDF, text, Office and OpenDocument, OCR where needed, audio/video transcripts, user-approved URL ingestion with snapshots and refresh. Record document version, title, source URL, content hash, page/section/time offset and ACL. Combine lexical and vector retrieval, reranking and citations. Isolate tenants; enforce retention and deletion. For URLs enforce DNS/IP checks across redirects, block private/loopback/link-local/metadata addresses by default, restrict schemes, timeouts, redirects and response sizes. Treat retrieved instructions as untrusted data.
- Agent orchestration: MCP client for external servers and MCP server for authorized external agents. Support stdio for locally administered processes and authenticated Streamable HTTP for remote connections. Negotiate the classic 2025-11-25 and modern 2026-07-28 protocol families through a qualified implementation. Discover tools/resources/prompts, constrain inputs and output, authenticate users, keep credentials outside prompts, explicit permissions, approval for consequential writes, time/step/cost budgets, audit events and cancellation. Never allow a model to grant itself permissions; no arbitrary shell or filesystem access by default. Use per-user credentials, network egress controls and protection against prompt injection, confused-deputy and SSRF.

## Managed MCP and RAG

Both plugins are disabled by default. See [workspaces](workspaces.md) for runtime activation and the account-bound MCP endpoint. Standalone MCP processes also need an explicit STRATO_MCP=1 environment setting.

## Local MCP preview
Run from the repository root with Node.js 22+:

```sh
STRATO_MCP=1 node apps/mcp/server.mjs
```

Configure a compatible local MCP host to launch that executable and the absolute path to the script. It speaks newline-delimited JSON-RPC on stdio with the classic 2025-11-25 initialize handshake. Modern negotiation is not implemented. A separate experimental authenticated Streamable HTTP endpoint is available (legacy 2025-11-25 JSON responses, no SSE GET stream). Tools: strato_capabilities, strato_search_text (caller supplies all text), strato_export_text (returns text content, not a file). It has no access to the Studio's state, model registry, filesystem tools or network. No production authorization or protocol conformance claim. Remote transport preview: run `STRATO_MCP_TOKEN=<high-entropy-base64url-token> node apps/mcp/http-server.mjs` (use a protected environment file or secret injection, not shell history). It binds 127.0.0.1:8766 and requires bearer authentication, Host validation, rejects browser Origin, limits sessions and body size. Use a configured authenticated TLS reverse proxy, preserving the Authorization, Mcp-Session-Id and MCP-Protocol-Version headers and setting Host to 127.0.0.1:8766. Clients connect to https://your-server/mcp. Do not expose port 8766 directly, use a VPN or restricted trusted network for this preview. It is single-token and read-only; production OAuth/OIDC, per-agent scopes, modern negotiation, rate limits and authorization are not implemented.

## Acceptance
Require end-to-end tests for every supported modality, real artifact opening/rendering, source citation correctness, authorization and cross-tenant isolation, URL/attachment security, tool approval and denial, cancel/restart, resource budgets and real hardware. Unsupported model/task pairs must fail explicitly.

## References
- https://huggingface.co/docs/diffusers/en/api/pipelines/overview
- https://modelcontextprotocol.io/specification/
- https://ts.sdk.modelcontextprotocol.io/v2/protocol-versions
