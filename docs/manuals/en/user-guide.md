# StratoTensor Studio — User guide
**0.1.0 · Development edition**

## 1. Introduction
StratoTensor is an EUPL-1.2 research platform for hardware-aware AI inference, retrieval, model optimization and training. Its modular design targets desktop, server and mobile workflows. The current Studio is a responsive development preview; native mobile clients and full model execution from the GUI are not yet available.

## 2. Open Studio
From the repository, with Python 3 installed:
```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Open http://127.0.0.1:8765/web/. This static preview has no authentication and must not be exposed publicly. The optional local control service can provide actual device inventory; see the administrator manual.

## 3. Workspace
Overview summarizes local model references, training drafts, MCP drafts and connection state. Use the collapsible navigation to open Chat, Models, Knowledge, Training, Jobs, Hardware, Cluster, Agents & MCP, Artifacts, Optimization, Plugins, Updates and Settings. Choose light or dark appearance. A dash or offline state means no telemetry is available; it is not a measured zero.

## 4. Models
Open Models, choose a source and search. Hugging Face public search and revision-pinned file download links are available. ModelScope and Ollama open external catalogs. Local file inspection creates a metadata reference, not an installed model. Review the model card, license, architecture, expected memory and revision before downloading. Private repositories and verified resumable installation are planned.

## 5. Chat and knowledge
Choose the task, output format, model reference and attachments, then validate the request draft. Image/video/audio tasks require suitable model capabilities. Multimodal drafts are not sent. An optional separate local text conversation uses an operator-configured CPU model through the control bridge. Knowledge supports session-only text search and an opt-in persistent lexical index. Connect with its separate credential, enter an ID and label, then review and submit UTF-8 text (up to 256 KiB). Search, refresh or delete sources. Plain text files are first-class sources. When the administrator enables the web allowlist, enter a public HTTP(S) page URL, ID and label in the persistent index and choose Fetch and index page. Search and inspect the resulting excerpts. Browser session URL references alone are not fetched. Web sources show the final URL and both digests. PDF/Office browser session references are not parsed. An administrator can import reviewed local PDF, DOCX, PPTX, ODT and ODP into the persistent index; inspected excerpts show the original-file digest as well as the extracted-text digest and Unicode offsets. No OCR or binary browser upload. Never upload sensitive material to an untrusted deployment.

## 6. Training and optimization
Training creates local configuration drafts for LoRA, QLoRA, full fine-tuning and foundation pretraining. From-scratch drafts specify architecture, parameter count and token budget; no pretrained base is required. Optimization estimates packed weight size at different bit widths. The estimate excludes KV cache and working memory; fewer bits do not necessarily increase speed. No training or full-checkpoint conversion runs from Studio yet.

## 7. Artifacts and agents
Artifacts exports manually entered text as TXT, Markdown, HTML or JSON. PDF, Office and generated media require future rendering or model plugins. Agents & MCP stores disabled endpoint drafts; the separate local MCP preview exposes bounded text-search and text-export tools.

## 8. Cluster and plugins
Cluster, Plugins and Updates currently store local planning preferences. They do not join a cluster, install packages or apply updates. Use the administrator guide for experimental signed worker commands. The Hardware page displays detected versus executable devices only when the local control service is connected.

## 9. Privacy and troubleshooting
Browser preferences and draft metadata are stored locally without encryption; clear them using Settings. Search requests to Hugging Face are user-initiated network requests. If inventory is unavailable, verify the control service and loopback port. If model search fails, check network access and browser restrictions. Report the exact commit, OS and error without including keys or private data.


## 10. Reading the dashboard screenshots
The illustrated edition shows the running static Studio at 1440 × 1000 and 540 × 1100 pixels. The narrow view uses the menu button to reveal navigation. Offline indicators and zero draft counts are the actual empty-session state; they are not benchmark results.

The experimental local decoder uses a reviewed GGUF. With the control bridge enabled, open Chat, enter the separate Studio credential, set the token budget and send text. Context is bounded; history remains in the tab and is sent to the model for each request. New conversation clears history; Disconnect also clears credentials. Stop generation cancels at a token boundary: wait for confirmation. Incomplete replies are discarded. The pinned real-model CPU comparison verified eight streamed IDs, text, stop and reuse. The HIP source candidate requires physical qualification; Studio reports the backend if confirmed by the service. For local RAG, retrieve focused terms in Chat, inspect the SHA-256 and offsets, and select up to three excerpts (6,000 bytes). Send explicitly; cards show supplied sources, not verified answer citations. Selection clears after success. No automatic reuse. The persistent index is unencrypted; see the administrator guide.
