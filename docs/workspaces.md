# Server plugins, conversations and personal storage

These controls apply to the authenticated loopback preview. Start with [server accounts](accounts.md) and a private [backup](recovery.md). Run CLI commands with STRATO_SESSION set. User downloads require the owning account or an explicitly shared link. An administrator can set quotas but has no implicit read access to another person's files or conversations through the service. The OS operator and recovery key custodian have privileged access.

## Activate a workload

Install the matching stratotensor-rag or stratotensor-mcp packages. Both plugins start disabled. In Studio open Plugins → Server plugins. As an administrator choose Enable or Disable. The separate planning catalog does not change server state.

```sh
strato plugin list
strato plugin enable rag
strato plugin enable mcp
strato plugin disable rag
strato plugin disable mcp
```

The server persists switches per store. They take effect on the next request without a restart. In-flight work may finish. Other browser tabs refresh on focus or within 30 seconds. Only an installed, enabled consumer opens Knowledge for document management. Switching both off leaves sources intact. Users still have Account, Library and their private conversations. A selected document must also remain visible at query time. New uploads start inactive.

RAG loads the optional retrieval module on demand. Managed MCP mounts the optional HTTP module on /mcp of the same loopback port. Use the existing 2025-11-25 JSON response transport with a current account bearer and an MCP session bound to that credential. The additional read-only tool strato_search_knowledge accepts a query string. It searches only documents explicitly enabled by that account. The same personal selection feeds RAG and MCP. Do not send a general account credential to an untrusted client. Tool-scoped credentials and public network deployment remain future work.

The separate legacy operator service needs STRATO_RAG=1 in addition to STRATO_KNOWLEDGE=1 and its token. Direct single-operator index, file and web import commands also require STRATO_RAG=1. The standalone stdio and HTTP MCP executables require STRATO_MCP=1. Their tools use caller-supplied text only. These flags cannot bypass managed account policy.

Managed chat offers [Keywords, Hybrid and Semantic](rag.md) under Retrieval method. A new search never attaches results automatically. Use the administrator guide for local vector configuration.

## Private history and temporary downloads

With accounts enabled, completed resident generation and streaming responses create text downloads. The server records the question and reply, skips cancelled turns, assigns a random conversation ID on first output, and checks ownership on subsequent writes. Studio reuses the ID until New conversation. CLI clients can set STRATO_CHAT to the returned file.chat ID. A storage_error indicates that a reply was displayed but could not be saved. Artifacts lists previous chats and downloads. Read opens the transcript. Delete on a conversation removes its temporary files and all links. Deleting a download leaves the conversation text available to the owner.

Settings → Server · inference sandboxes is admin-only. Defaults are 7 days since the most recent completed reply or document export and 20 GB total for the server. Choose 1–3650 days and 1–20 GB. Applying a lower threshold immediately purges excess files from the least recently updated conversations. Cleanup runs on startup, every 15 minutes, on access and after generation. Quotas measure payload bytes. SQLite can reuse freed pages. Transcript storage and personal Library space are separate.

```sh
strato sandbox policy
echo '{"days":7,"gb":20}' | strato sandbox configure
strato sandbox purge
strato sandbox chats
strato sandbox list
strato sandbox download FILE_ID /private/new-reply.txt
```

## Export a reply or conversation

The optional **stratotensor-documents** package starts disabled. An administrator can enable Documents in Plugins → Server plugins or run `strato plugin enable documents`. The plugin is independent of Knowledge. Disabling it blocks new exports and leaves existing files under their current retention rules.

1. Choose **Export reply** under a completed response. For older conversations use Artifacts → Read, then choose the reply. **Export chat** includes all saved questions and answers in that conversation at the time of export.
2. Enter a title of 1–80 characters and a format. Select **Create document**.
3. Choose **Download**, **Save to Library** or **Share file**. The private temporary file remains listed in Artifacts. The filename uses a simplified title and a random suffix. An export restarts the sandbox cleanup period for the conversation and counts against its byte limit.
4. To reuse an exported document, open the saved copy in Library and choose **Use in chat**. Check the extracted text. A PDF needs Poppler for this step.

| Format | Contents |
| --- | --- |
| PDF | A4 pages with selectable text and page numbers. Western European text works with the bundled renderer. Additional Latin, Greek, Cyrillic and some symbols require system Pycairo and suitable fonts. Choose an editable format for unsupported scripts. |
| TXT, MD | UTF-8 transcript. Markdown uses indented literal text to keep links and embedded markup inert. |
| HTML | Standalone offline transcript with escaped text and a restrictive content security policy. |
| JSON | Title and ordered messages with relative turn, role and text. A single reply contains only assistant text. |
| CSV | Same grid as XLSX, with quoted fields. An apostrophe protects formula-like prefixes, even after whitespace. Use JSON for the unmodified text. |
| DOCX, ODT | Editable paragraphs and headings. |
| XLSX, ODS | Conversation messages become rows. A single reply containing a pipe table with outer bars or tab-separated rows becomes a grid. Ordinary replies use line numbers. All cells are text, including formulas, codes and dates. |
| PPTX, ODP | Editable text frames. One to four leading hash marks followed by a space introduce a section. Longer sections continue on further slides. |

The server renders stored text locally using fixed templates. It does not execute output, evaluate formulas, import remote images or embed the original attachments. This is a text renderer, with no chart or image generation. Exports accept up to 100 turns, 48 KiB of input text, 1,500 lines and 1 MiB per file. Additional maxima are 40 slides, 48 PDF pages, 1,000 spreadsheet rows, 26 columns and 4,096 populated or empty cells. If a format limit is exceeded the request fails with HTTP 422. No partial file is stored.

With STRATO_SESSION set, use the chat identifier from `strato sandbox chats`. The optional turn number is the seq in history or the turn in a completed inference file. Omitting it exports the entire conversation.

```sh
echo '{"id":"CHAT_ID"}' | strato sandbox history
echo '{"id":"CHAT_ID","turn":1,"title":"Report","format":"docx"}' | strato sandbox export
echo '{"id":"CHAT_ID","title":"Meeting","format":"pdf"}' | strato sandbox export
strato sandbox download OUTPUT_ID /private/meeting.pdf
echo '{"id":"OUTPUT_ID"}' | strato library save
strato plugin disable documents
```

Each response includes a new file identifier, SHA-256, size and first and last turn numbers. A new export never adds a turn. Chat links only include the original reply downloads. Exported documents require a separate file link, even when the chat itself is already shared. Only the owner can request an export.

## Explicit sharing

In Artifacts select Share beside a file or chat. A chat link grants read-only access to all turns present at creation and their still-available reply files. Later replies, document exports, original Library attachments, knowledge documents and other chats stay private. Review answers for confidential content. The model may repeat text from attached material.

Authenticated links require any active signed-in account on this instance. Public links work for anyone with the secret who can reach the server. Neither mode publishes a public website. Use an approved connection to the same loopback service. The default lifetime is 24 hours, adjustable from 1 to 8760 hours. A file expires with its sandbox at the latest. A new link replaces the prior one. Revoke, user suspension, deletion and recovery invalidate access. Previously obtained copies cannot be recalled.

```sh
echo '{"id":"CHAT_ID","access":"authenticated","hours":24}' | strato sandbox share-chat
echo '{"id":"FILE_ID","access":"public","hours":2}' | strato sandbox share
echo '{"id":"CHAT_ID"}' | strato sandbox revoke-chat
echo '{"id":"FILE_ID"}' | strato sandbox revoke
```

The returned secret is a credential. Studio builds /web/#share=SECRET, removes the fragment from the address bar and redeems the secret in a POST body. Server storage retains only its SHA-256 digest. The CLI accepts the secret via protected JSON stdin to strato sandbox redeem. Use the returned after cursor for later turns.

## Personal Library

Every account gets a private logical quota of 5 decimal GB. Each reservation counts immediately against its owner. Abandoned uploads expire after 24 hours. An administrator can change one quota in Account → Users → Personal Library. Reducing a limit below current usage blocks new writes and preserves existing files. Account → Users and groups and `strato account directory` show committed space, stored bytes and remaining capacity. During approval and quota increases the server checks all allocations in one SQLite write transaction. It rejects insufficient capacity with HTTP 507 and rolls the change back. Pending accounts reserve space at approval. Disabled users keep their assignments until removal. A quota reduction below the size of stored or pending uploads continues to count the larger amount. The initial administrator can always bootstrap to configure storage.

The estimate counts free filesystem space plus reusable SQLite pages, with a 5% margin. Existing data, including received upload chunks, is counted only once. The reservation is logical. Other writers can consume disk space later. Monitor for shortfalls, particularly after migration or recovery. Provision a dedicated volume for all quotas, the index, histories and temporary downloads. Keep backup staging separate.

```sh
echo '{"name":"alice","gb":12}' | strato library quota
strato library upload /private/report.pdf
strato library list
strato library download FILE_ID /private/new-copy.pdf
echo '{"id":"OUTPUT_ID"}' | strato library save
echo '{"id":"FILE_ID"}' | strato library delete
strato knowledge original DOCUMENT_ID /private/new-original.pdf
```

Uploads are transferred in 512 KiB parts. The CLI checks SHA-256 and refuses to replace a download. Use the CLI for large files when the browser lacks streaming file saving. In Library choose Use in chat to review extracted text, then Attach. The text model accepts up to 12,000 bytes of selected context within its overall 16 KiB conversation limit. Only the next turn receives the attachment. Preview supports text, Markdown, HTML, JSON, CSV, log, PDF with Poppler, DOCX, PPTX, XLSX, ODT, ODP and ODS up to 16 MiB under the document extraction limits. Review the first 50,000 characters shown and trim them before sending. Only process trusted documents. This preview does not feed arbitrary binaries to a text model.

Saving a reply to the Library makes an independent copy. Temporary cleanup does not remove it. Account removal deletes that person's Library, chats and links. The optional document transfer applies to Knowledge only. Backups preserve originals where available, indexed text, chats, unexpired outputs and completed Library files. They exclude partial uploads and link secrets. Check missing_originals in the receipt for older indexes. Reimport a verified original to fill a gap.

## Audio clips / Ritagli audio

[Open a local or verified private WAV](multimodal-studio.md#local-audio-clips-and-captions) to analyze, trim, caption and download in the browser. Attach the selected audio or caption text only after checking its contents.

[Aprire un WAV locale o privato verificato](multimodal-studio.md#ritagli-audio-e-sottotitoli) per analisi, ritaglio, sottotitoli ed esportazione nel browser. Verificare il contenuto prima di allegare audio o testo alla chat.
