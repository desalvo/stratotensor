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

## Local audio clips and captions

Sign in to managed Studio and open **Library → Audio clips & captions**. Choose a local WAV to work without an upload. For an existing private WAV choose **Edit clip**. The browser checks each authenticated Library range and the complete SHA-256 digest before parsing. This path requires a secure browser context. Original files stay unchanged.

1. Choose a little-endian RIFF/WAVE PCM file, 16 bits per sample, one or two channels, 8–96 kHz, at most 32 MiB and ten minutes. Compressed, floating point, extensible, truncated and inconsistent headers are unsupported. The waveform shows absolute peak per bin. Read peak and RMS in dBFS and the count of full-scale samples separately per channel. A full-scale sample alone does not establish clipping.
2. Enter whole milliseconds on the source timeline. The end is exclusive and each boundary rounds to the nearest sample frame. The final millisecond is capped at the original frame count. Download WAV to keep the interleaved samples exactly, without metadata, or PNG for the 960 × 540 waveform and any opening caption.
3. Enter one cue per line, for example `0 1500 Welcome`. Alternatively import plain UTF-8 SRT or WebVTT up to 64 KiB with two-digit hours, millisecond precision and one text line per cue. The editor accepts up to 300 ordered, non-overlapping cues, 100 characters each and 32,768 characters overall. It rejects styling, active markup, cue settings and malformed timing. Review all included captions. Cues crossing a boundary retain their full text. Their times are trimmed and rebased to zero for SRT, WebVTT and the recording.
4. Playback uses Web Audio. With browser support for canvas capture and VP8/Opus, record 1–60 seconds as WebM in real time. Only the generated waveform and selected audio enter the recorder. No microphone is needed. Stop, close or hide the tab to cancel. A recording over 32 MiB fails. Encoding, timing and codec support depend on the browser. Use WAV for sample-accurate work. After a successful recording, use the inline player to review the downloaded WebM without uploading it. Playback pauses when the tab is hidden. Close the preview or edit the timing or captions to release the local video. The downloaded copy remains on your device.
5. To prepare a message, attach the selected WebVTT (up to 12,000 bytes), or select a configured audio-capable model in Chat first and attach WAV (up to 3 MiB). Check the model, attachments and question before sending. Attaching alone never starts inference. The provider handles any transcription. Local analysis does not involve a generative model.

### Add a cover to a waveform

Choose **Local PNG cover** in the clip editor. Use a single static 8-bit RGB or RGBA PNG up to 4 MiB, 4 million pixels and 4096 pixels per side. The browser crops a centered square, composites it over black at 224 × 224 pixels, measures mean Rec. 709 luma and maps it to a navy and mint palette. Check the preview and luma before saving the 960 × 540 PNG or recording WebM. The original image stays on the device. WAV, captions and chat attachments omit the cover. **Remove cover** restores the full waveform. A rejected replacement also clears the cover. This deterministic rendering uses the browser's image decoder and canvas.

## Ritagli audio e sottotitoli

Accedere a Studio e aprire **Library → Audio clips & captions** per lavorare su un WAV locale senza caricarlo. Per un file privato già presente scegliere **Edit clip**. Il browser controlla i blocchi e l’impronta SHA-256 prima della lettura. Per questo percorso serve un contesto sicuro. Gli originali rimangono invariati.

1. Usare WAV PCM a 16 bit, mono o stereo, da 8 a 96 kHz, fino a 32 MiB e dieci minuti. Sono esclusi formati compressi, in virgola mobile o estesi e intestazioni incoerenti. Il grafico mostra il picco assoluto di ogni intervallo. Picco e RMS sono espressi in dBFS per canale. I campioni a fondo scala da soli non dimostrano distorsione.
2. Impostare inizio e fine in millisecondi interi. La fine è esclusa e i limiti sono arrotondati al campione più vicino entro la registrazione. Il WAV esportato conserva esattamente i campioni selezionati ed elimina i metadati. Il PNG da 960 × 540 mostra la forma d’onda e l’eventuale testo iniziale.
3. Scrivere una riga per sottotitolo, per esempio `0 1500 Benvenuti`, oppure importare SRT o WebVTT UTF-8 fino a 64 KiB con ore a due cifre e millisecondi. Sono ammesse 300 righe ordinate senza sovrapposizioni, fino a 100 caratteri ciascuna e 32.768 in totale. Stili, marcatori e impostazioni dei sottotitoli sono esclusi. Controllare i testi a cavallo dei tagli perché restano interi. I tempi vengono ritagliati e riferiti all’inizio della selezione.
4. Nei browser compatibili usare Web Audio per l’ascolto e registrare in tempo reale da 1 a 60 secondi in WebM VP8/Opus, fino a 32 MiB. La registrazione usa il grafico e l’audio selezionato senza microfono. Per annullare premere Stop, chiudere la finestra o nascondere la scheda. Usare WAV per la precisione al campione. Dopo la registrazione usare il lettore integrato per rivedere il WebM scaricato senza caricarlo sul server. Nascondendo la scheda si sospende la riproduzione. Chiudendo l’anteprima o modificando tempi o sottotitoli si libera il video locale. La copia scaricata resta sul dispositivo.
5. Allegare il WebVTT selezionato alla chat entro 12.000 byte oppure scegliere prima un modello abilitato all’audio e allegare il WAV entro 3 MiB. Verificare modello e contenuto prima dell’invio. Allegare il file non avvia l’inferenza. L’eventuale trascrizione dipende dal modello configurato.

### Aggiungere una copertina alla forma d’onda

Scegliere **Copertina PNG locale** nell’editor. Usare un PNG statico RGB o RGBA a 8 bit fino a 4 MiB, 4 milioni di pixel e 4096 pixel per lato. Il browser ritaglia un quadrato centrale, lo ridimensiona su sfondo nero a 224 × 224 pixel, misura la luma media secondo la Rec. 709 e applica una scala dal blu scuro al verde menta. Verificare anteprima e luma prima di salvare il PNG da 960 × 540 o registrare il WebM. L’immagine originale resta sul dispositivo. WAV, sottotitoli e allegati alla chat escludono la copertina. **Rimuovi copertina** ripristina la forma d’onda a larghezza piena. Anche un file sostitutivo non valido rimuove la copertina. L’elaborazione deterministica usa il decodificatore di immagini e il canvas del browser.

## Local speech recognition trial / Prova locale di riconoscimento vocale

The [Studio browser test](../tests/studio-browser-smoke.mjs) can run an English speech check on a disposable Linux x86-64 host with CPython 3.13. Install Chrome or Chromium and Node.js 22+ first. The account tests reserve 6 GB, so place `TMPDIR` on a volume with at least 7 GB free. From the repository root run the same checks as [Bootstrap CI](../.github/workflows/ci.yml).

```sh
lab=$(mktemp -d)
python3.13 -m venv "$lab/speech"
"$lab/speech/bin/python" -m pip install --only-binary=:all: --no-deps --require-hashes -r tests/media-requirements.txt
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --prefix "$lab" --no-audit --no-fund playwright@1.51.1
STRATO_PLAYWRIGHT_MODULE="$lab/node_modules/playwright/index.mjs" \
  STRATO_CHROME="$(command -v google-chrome || command -v chromium)" \
  STRATO_TEST_SPEECH="$lab/speech/bin/python" node tests/studio-browser-smoke.mjs
```

The [test helper](../tests/media_speech.py) verifies the SHA-256 of the [PocketSphinx 5.1.1](https://pypi.org/project/pocketsphinx/5.1.1/) source archive and reads only its public speech sample. The browser uploads this sample into a temporary user's private Library, selects 250–2650 ms and first declines the send. After confirmation a single request passes through Studio's authenticated bridge and the production audio attachment converter. The helper checks the exact PCM digest, runs the US English decoder on CPU and returns its transcript to Chat. The test compares all four displayed words. The HTTP service and token counters are synthetic. This test measures one utterance and leaves microphone capture, physical playback, provider transport and wider recognition accuracy open. Without `STRATO_TEST_SPEECH`, the browser exercises only the synthetic audio path.

Per la prova occorrono Linux x86-64, Python 3.13, Node.js 22 o successivo e Chrome o Chromium. I comandi installano Playwright e PocketSphinx in un ambiente temporaneo. Scegliere per `TMPDIR` un volume con almeno 7 GB liberi per le quote dei due utenti di prova. Lo script controlla l’impronta dell’archivio e legge il solo campione vocale pubblico. Studio lo importa nella Libreria privata di un account di prova e seleziona 2,4 secondi. Il primo rifiuto impedisce l’invio. Dopo la conferma il test controlla che arrivi una sola richiesta, verifica i 38.400 campioni e confronta le quattro parole mostrate nella chat con il testo atteso. Il riconoscimento usa il modello inglese locale su CPU. Il servizio HTTP e i contatori dei token sono simulati. Restano da provare microfono, riproduzione fisica, connessione a un fornitore e accuratezza su un insieme ampio. Senza `STRATO_TEST_SPEECH` la prova audio usa soltanto il servizio simulato.

The wheel and source archive retain their upstream license notices. The CI runner fetches both for this test. StratoTensor packages include neither the model nor the recording.

Il pacchetto Python e l’archivio dei sorgenti mantengono le licenze originali. La CI li scarica per la sola prova. Il modello e la registrazione restano esclusi dai pacchetti StratoTensor.
