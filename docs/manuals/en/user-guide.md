# StratoTensor Studio — User guide
**0.1.0 · Development edition**

## 1. Introduction
StratoTensor is an EUPL-1.2 research platform for inference, RAG, optimization and training. Studio is a web preview for desktop and mobile browsers. Native mobile apps are planned.

## 2. Open Studio
With stratotensor-studio-server early.12 or later, open http://127.0.0.1:8765/ or the HTTPS site provided by your administrator. Sign in to open Overview. SmolLM2-135M Q4_K_M is ready after first startup. The Rocky 10 x86_64 package also includes the Qwen CPU runtime.

Static layout preview without inference
From the repository, with Python 3 installed:
```sh
python3 -m http.server 8765 --bind 127.0.0.1 --directory apps
```
Open http://127.0.0.1:8765/web/. This static preview has no authentication and must not be exposed publicly. The optional local control service can provide actual device inventory; see the administrator manual.

## 3. Workspace
Overview summarizes model references, training and MCP drafts and connection status. Open the sidebar to switch views and use Settings to choose a theme. A dash or an offline indicator means telemetry is unavailable.

## 4. Models
In Models → Server models the administrator chooses Qwen model & size and Quantization. Check the license, disk space and RAM. Download to server transfers large models in the background. Select the same variant again to resume. Qwen4 35B-A3B requires three files. After verification choose New chat or Benchmark. Download to device saves a browser copy. Delete from server removes shared weights. For Qwen3 4B Q4_K_M, Device also offers native CPU and qualified hybrid GPUs. Digit16 uses 3.02 GiB extra.

Choose a model in Chat. On enabled models use + to attach one PNG, JPEG, WebP, WAV or MP3 up to 3 MiB for this turn. Review the destination, history, memory and excerpts before confirming delivery to a local provider. Choose device and CPU threads in Chat options.

In Chat enable tok/s for prompt and response speeds. ≈ includes the first decision and n/a means timing unavailable. In Benchmarks select model, device and threads. Run mixed suite measures three calls after warmup, up to 192 tokens per reply. Only legacy counting uses 32. RAG and MCP require their plugins and use test sources. For MoE select Qwen4-35B-A3B with llama.cpp.

## 5. Chat and knowledge
Multimodal drafts stay in the browser. In Knowledge, only single-operator mode needs a separate credential. Enter an ID and label, load a UTF-8 .txt file or paste text, review it and choose Add or replace source (up to 256 KiB).

For an approved public page, enter an ID, label and HTTP(S) URL and choose Fetch and index page. Refresh page fetches the final URL again after confirmation. Reload source list only updates the local list. In Knowledge and Chat, use Search in to restrict retrieval to one source. Switching sources in Chat clears pending excerpts.

For XLSX and ODS, choose a file under Spreadsheet source. Enter the exact sheet name or leave it blank for all sheets. Preview cells sends the entire file to the local service, including hidden data. Review the values before choosing Index reviewed cells. In Chat, each excerpt identifies the sheet and cells. Results marked [cached] may be stale.

Review the URL, digests and Unicode offsets. An operator can also import reviewed local PDF, DOCX, PPTX, ODT and ODP files. The static browser session keeps links and binary documents as references only. Keep sensitive data off untrusted systems.

Server reads the default with each message (initially 512 tokens). Choose 128, 512 or 1,024 to override it. Remaining context can shorten replies. Only single-operator mode requires a separate credential. In Chat options select up to three RAG excerpts per turn (6,000 bytes). Check citations. Stop discards partial replies. New chat clears current history. Disconnect removes the credential. The persistent index is unencrypted.

## Your account and documents
On the sign-in page select IT or EN and enter your username and password. Choose Add MFA code if needed or Sign in with SSO for external providers. Privacy and acceptable use are available before sign-in. Select your name beside the avatar to open Account and disable Gravatar. When enabled the server sends the email hash to Gravatar. Local and LDAP users can open Security, enter their password and choose Start setup. Add the private key to an authenticator app and confirm with the six-digit code. Sign out when finished.

You can refresh or return to the same tab for 24 hours after signing in. Use the same address each time. To reopen Studio after closing the browser, choose “Stay signed in for 7 days” at sign-in on a personal device only. Recovery requires cookies and site data. Sign out ends the session.

In Knowledge use Delete on a document you uploaded. Administrators can choose Share on their own documents. Private limits visibility to the owner, All includes everyone and Selected lets you choose users and groups. Confirm with Save visibility.

In Chat options open My RAG documents, check your sources and choose Save selection. New uploads start disabled even for the uploader. Reload documents refreshes the list. Search and select excerpts for each message. Revocation removes the document from your selection. Earlier messages may still contain its contents. Choose New chat to clear history.

## 6. Training and optimization
Once an administrator enables Training in Plugins, open Training, choose Use example and press Start CPU training. Jobs shows the training loss and a curve for the last fifth of the text, reserved for validation. When the run finishes, type “alpha ” with the trailing space in Sample prefix and press Generate sample. To use your own material, load UTF-8 text between 96 characters and 32 KiB.

Stop job keeps the last saved step. Resume continues from that point. To compare methods, create a new job using one of your completed checkpoints. Continue updates all weights. LoRA trains small adapters with either the original or a quantized base. Download checkpoint saves a private JSON file. Delete job removes the server copy and its dataset. Derived models and earlier backups can retain information.

This small CPU model learns short sequences independently of Chat. Large model configurations are local drafts. Optimization estimates packed weight size excluding the KV cache and working memory.

To read a number without generation, enable the relevant RAG sources in Chat options and save the selection. Under Read a number directly from active documents, enter the surrounding words as written, for example Station 11 has {value} sensors. Read the matched phrase and location. Refine the phrase if there are multiple matches.

## 7. Artifacts and agents
With Documents enabled, choose Export reply under an answer or open Artifacts and select Export chat. Enter a title and format, then choose Create document. Choose PDF for printing, DOCX or ODT for text, PPTX or ODP for slides, XLSX or ODS for spreadsheets. Pipe tables or tab-separated rows in a reply become text cells. Formulas remain literal text. Choose TXT or Markdown for a transcript, HTML for offline reading, JSON for ordered messages and CSV for tables. CSV adds an apostrophe to protect formula-like cells.

Choose Download to get the file or Save to Library to keep a copy. Share file creates a separate link. A chat link does not grant access to exported documents. Each export restarts the retention period for the conversation’s temporary files. Export individual replies for conversations larger than 48 KiB.

Local text export supports TXT, Markdown, HTML and JSON. Agents & MCP stores endpoint drafts.

## 8. Cluster and plugins
Planning sections in Cluster, Plugins and Updates store local preferences. They do not join a cluster, install packages or apply updates. Use the administrator guide for experimental signed worker commands. The Hardware page displays detected versus executable devices only when the local control service is connected.

## 9. Privacy and troubleshooting
Browser preferences and draft metadata are stored locally without encryption; clear them using Settings. Search requests to Hugging Face are user-initiated network requests. If inventory is unavailable, verify the control service and loopback port. If model search fails, check network access and browser restrictions. Report the exact commit, OS and error without including keys or private data.


## 10. Reading the dashboard screenshots
The illustrated edition shows the running static Studio at 1440 × 1000 and 540 × 1100 pixels. The narrow view uses the menu button to reveal navigation. Offline indicators and zero draft counts are the actual empty-session state; they are not benchmark results.

## 11. Personal files and sharing

Library starts with a 5 GB allowance. Choose Upload files for private storage. Use in chat opens a text preview. Review the content, trim it and choose Attach. Only the next turn receives that selection. The current model accepts text only. Knowledge becomes available when an administrator enables RAG or MCP.

Artifacts lists conversations and temporary reply files. Save to Library keeps an independent copy after automatic cleanup. Temporary downloads expire after 7 days of inactivity by default or when server usage reaches the 20 GB limit. Removing a temporary file leaves the chat text available.

Share creates a link to one file or to all existing turns of a conversation. Later turns remain private. Choose authenticated or public access and set the lifetime. Anyone who can reach the service and has a public link can open it. Revoke invalidates the link. Inspect answers for sensitive material before sharing.

## 12. Working with a table

Ask the model for a table with Site and Storage columns. Request a vertical bar at each end of every row and between columns. The reply should look like this.

```text
| Site   | Storage |
| ------ | ------- |
| Rome   | 5 GB    |
| Turin  | 8 GB    |
```

Choose Export reply under the answer, enter Site quotas as the title and select XLSX or ODS. Choose Create document and Save to Library. Open Library, select Use in chat beside the file and review the cells. B3 should show 8 GB. Choose Attach and ask which site has more space.

To keep the question and the next answer too, open Artifacts and choose Export chat beside the conversation. Select PDF and download it. If the server lacks Poppler, PDF creation and download still work. Choose DOCX or ODT to reuse the text immediately in chat.

## 13. Searching across languages

With RAG enabled, save sources under Chat options → My RAG documents. Under Retrieval method, choose Keywords for literal terms and codes, Semantic for concepts or Hybrid to combine both rankings.

Try a text file containing “The Aster archive keeps backups for 17 days.” Activate it and search for “salvataggi giorni” in Hybrid. The built-in English/Italian glossary connects both terms. The server may instead use a specialized local vocabulary.

Inspect the text and source. The cosine score measures vector similarity. A high score cannot guarantee a correct answer. Select Include this excerpt and ask how many days the backups are retained. Check whether the answer says 17 days and whether [S1] refers to the right passage.

Studio flags missing references and numbers outside the supplied range. If there is only one excerpt, [S2] has no corresponding source. Check the content even when the numbers match. New saved and shared conversations also display the checks. Downloads preserve the original answer without the warnings.

If the vocabulary misses your terms, try Keywords. Use Search in to narrow the selection. Changing the method or editing the query clears pending excerpts.

## 14. Personal memory

Go to Chat options → Personal memory → Manage memory (initially Off). Use saved notes only applies existing notes. Adaptive can also remember a short statement such as “I prefer brief replies” after a completed text turn. Try New chat. The reply shows how many notes the model received.

Use Matching topic for project details and General preference for recurring choices. Edit or forget a note from the list. Pause for this chat skips recall and learning on later turns. New conversation resets that pause. Forget all and turn off clears the notes. Chat history and older backups remain separate. Keep secrets out of messages. Review replies for personal details before sharing them.

## Chat from an external client

Send POST /api/chat to Studio with Authorization: Bearer followed by your session token, and Content-Type: application/json. For a single reply use the following body.

```json
{"model":"stratotensor","stream":false,
 "messages":[{"role":"user","content":"Hello"}]}
```

Omit stream for one JSON line per increment. Append message.content until done=true. Resend the history with alternating user and assistant turns. An error or disconnection before the final confirmation indicates an incomplete answer.
