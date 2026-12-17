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
Choose the task, output format, model reference and attachments, then validate the request draft. Image/video/audio tasks require suitable model capabilities. Multimodal drafts are not sent. An optional separate local text conversation uses an operator-configured CPU model through the control bridge. Knowledge accepts pasted text and bounded text files for session-only lexical search; PDF/Office and web links are unprocessed references. Select a session knowledge base to inspect matching source excerpts. Reload clears these session sources. Never upload sensitive material to an untrusted deployment.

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

The repository also includes an experimental offline command-line text decoder for a restricted reviewed GGUF model. This is separate from Studio; 14 UTF-8 cases matched llama.cpp; explicit ChatML matched three conversations and a short generation. The resident reference passed a real-model raw/ChatML/raw comparison. With the optional authenticated control bridge enabled, open Chat, connect using the separate Studio credential, set the token budget and send a plain text message. History stays in the tab and is sent in full to the local model for each request. New conversation clears history; Disconnect also clears credentials. Context is limited. Text appears progressively. Stop generation requests cancellation at the next token boundary; wait for confirmation. Incomplete replies are discarded, and the message can be edited and resent. Streaming is under qualification; see the administrator guide.

The pinned real-model CPU comparison verified eight streamed token IDs and text, acknowledged stop and identical subsequent generation. The optional HIP source candidate requires administrator qualification; Studio reports the selected backend when confirmed by the service.
