# StratoTensor — Administrator guide
**0.1.0 · Development edition**

## 1. Deployment boundaries
The preview includes a native CPU reference, a transitional Node.js control CLI and optional read-only local server, plus Studio and MCP. It is not a production multi-tenant server. Do not expose unauthenticated preview endpoints to public networks. Node.js 22+, CMake 3.20+, C++20 and Rust 1.85+ are required for the relevant components.

## 2. Build and packages
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
bash packaging/build-preview.sh DEB
# Or: bash packaging/build-preview.sh RPM
```
Packages split core, server, Studio, MCP and native inference (hosted RPM and DEB smoke tests passed on x86-64 and ARM64). Current RPM builds on Ubuntu are not qualified on Rocky Linux 10. Repository signing tests use disposable keys; production APT/DNF repositories, GHCR publication and Proxmox templates are not live. See [distribution](../../distribution.md).

## 3. Local server and optional GUI
After installing matching preview packages and Node >=22, explicitly enable the supplied service:
```sh
sudo systemctl daemon-reload
sudo systemctl enable --now stratotensor
strato server status
curl http://127.0.0.1:8765/api/v1/devices
```
For Studio, install its matching package, create a root-owned /etc/stratotensor/server.env with STRATO_STUDIO=1 and restart the service. Use loopback access or SSH port forwarding. Do not publish the unauthenticated endpoint. A detected GPU/NPU is not proof of an executable backend.

## 4. Models and numerical reference
In Settings → Server · GPU memory set the maximum MiB per new worker. Zero uses free dedicated VRAM or available unified memory after host and container limits. The reserve and any positive STRATO_GPU_MAX_MIB still apply. Restart to resize the startup worker. See chapter 19 of the architecture handbook for Qwen4 memory, MoE training and retrieval.

Studio keeps SmolLM2 and one extra worker on demand. The RPM includes llama.cpp for Qwen on CPU. In /etc/sysconfig/stratotensor-studio set STRATO_BACKEND=auto for HIP and CUDA on native models. For separate providers set STRATO_LEMONADE_BASE, STRATO_OLLAMA_BASE, STRATO_LLAMACPP_BASE or STRATO_VLLM_BASE to a base such as http://127.0.0.1:8000/v1 and restart stratotensor-studio. Local threads respect affinity and cgroup v2 quotas. Ollama-compatible chat uses the default model. For HIP in LXC run --detect as stratostudio. Check the GID of /dev/kfd and the AMD render node. Qwen3 4B Q4_K_M offers experimental native CPU and hybrid GPU decoding. The RPM checks render membership. STRATO_GPU_RESERVE_MIB leaves room for other loads. STRATO_GPU_MAX_MIB caps each new GPU worker. In Auto the default chat can switch from HIP to CPU under pressure. In Settings → Server · Chat replies save a default of 1 to 1,024 tokens. This survives restarts and applies at the next send in Server mode.

Inspect a locally acquired, immutable GGUF file:
```sh
cargo run --release --manifest-path rust/strato-model/Cargo.toml --locked --offline -- model.gguf --validate-weights
```
Verify model provenance, digest, license and resource limits first. The scalar scanner checks supported decoded weights, not architecture compatibility or task quality. A restricted Llama export-to-decoder bridge is under CI qualification; it accepts token IDs, with a restricted text client (section 9); FP32 and packed matrix storage are experimental. See [decoder](../../decoder.md).

## 5. Plugins and updates
Stable is the intended default; early-release is opt-in. The experimental CLI checks, installs and invokes small trusted signed worker bundles with an administrator-pinned Ed25519 key. See [plugin lifecycle](../../plugins-and-updates.md). Process isolation is not a sandbox. Never run workers as root or install unreviewed code. No official signing roots or automatic application update feed yet.

## 6. Remote MCP
The read-only MCP preview supports stdio and a legacy authenticated loopback HTTP transport. For restricted remote use, terminate TLS at a trusted proxy, preserve authorization/session headers and use a high-entropy secret via protected environment injection. No public deployment, OAuth, individual scopes or model execution yet. See [multimodal and MCP](../../multimodal-studio.md).

## 7. Cluster, backup and recovery
The cluster scheduler is a placement reference, not an operational distributed control plane. Export metadata from an explicitly supplied reviewed JSON state:
```sh
node apps/cluster/export-cli.mjs export state.json key.bin snapshot.json
node apps/cluster/export-cli.mjs inspect snapshot.json key.bin
```
Use a protected 32-byte random key stored separately. This authenticates metadata only; does not collect live state, guarantee consistency, back up model blobs, schedule exports or restore state. Review secret handling. See [cluster design](../../cluster.md).

## 8. Security, operations and qualification
Apply least privilege, restrict access to accelerator devices, review licenses and dependencies, keep signing keys out of logs and source, and preserve a commit-pinned handoff. Full production requirements include OIDC/RBAC, audit, secure lifecycle, verified release channels, cluster quorum and real hardware qualification. Consult [security](../../SECURITY.md) and [RC acceptance criteria](../../rc-criteria.md). Record actual CPU/GPU/NPU, drivers, model hashes and benchmark configuration; do not claim speedups from synthetic results.

## 9. Experimental text generation
The restricted GPT-2/SmolLM byte-level BPE tokenizer and offline text reference command are under qualification. Follow the [decoder procedure](../../decoder.md) to build the binaries and pass a UTF-8 prompt via stdin (16 KiB limit, 1024 bytes per pretoken). Hosted CI 49922090251 matched llama.cpp on all 14 UTF-8 cases; sparse model vocabularies may still reject some characters. An optional local text bridge is under qualification. The FP32 bridge is intentionally limited to small reviewed models; no performance claim.

## 10. Packed reference mode
Add `--packed` to the experimental text reference command to retain supported GGML matrix payloads. Normalization vectors, activations and KV cache remain FP32. The reported weight and KV payload counts exclude allocator overhead, temporary files and activations. This scalar mode is under qualification; it is not a GPU backend or a speed guarantee. See [decoder procedure](../../decoder.md).

The full hosted run on 2026-12-16 exported the pinned 135M model to 538,060,032 bytes of FP32 weight payload and 103,668,480 bytes of packed weight payload (approximately 80.7% smaller). This is not a measurement of process RAM or performance. The corrected full hosted CI 49900826641 succeeded: SmolLM2 produced actual text offline and all six ASCII tokenization cases matched llama.cpp.

The internal token-ID parity report contained identical output IDs in both modes. The one-off load-and-generation wall times were 1.008 s (FP32) and 3.506 s (packed), not isolated decode throughput. The packed reference is currently slower in this observation.

## 11. Running the optimized CPU experiment

The packed AVX2 kernel is an explicit candidate, not an automatic production backend. Build the decoder and check CPU/compiler availability before requesting it:

```sh
cmake --build build --target strato-decode strato-packed-bench
./build/strato-decode --packed-kernels
./build/strato-packed-bench
```

If the capability report contains avx2: true, run an offline text experiment with a reviewed, locally stored GGUF model:

```sh
printf %s 'The capital of Italy is' | python3 tools/reference_text.py \
  model.gguf --rust-bin rust/strato-model/target/release \
  --decoder build/strato-decode --context 64 --new-tokens 8 \
  --packed --packed-kernel avx2
```

The scalar reference remains the default. Q4_0, Q8_0, Q4_K, Q5_K and Q6_K receive direct AVX2 projection kernels; other supported formats use scalar fallback. No production GPU or NPU acceleration is implied.

**Synthetic benchmark evidence.** Hosted run 49919322925 measured 768 × 1536 matrices with five paired trials of eight matrix-vector products. Ratios of scalar to AVX2 median time: Q4_0 7.3×, Q8_0 8.4×, Q4_K 9.0×, Q5_K 8.2× and Q6_K 14.2×, with zero observed maximum absolute output error. These are isolated projection measurements, not model throughput or a comparison with another inference engine.

**Real model.** Hosted comparison 49919322925 passed: eight identical tokens versus llama.cpp; prefill + generation fell from 4.33 s (packed scalar) to 2.81 s (AVX2), versus 2.66 s FP32. One prompt only, not a production benchmark.

**Interpret the JSON report.** load_seconds measures weight read and validation; prefill_and_generate_seconds measures prompt processing plus token generation. They are not independent decode throughput or first-token latency. Record the model hash, CPU, compiler, kernel, context, prompt, and token budget when comparing runs. Keep built-in scalar mode as the numerical reference.


## 12. Offline ChatML conversations

Explicit `--chatml` mode reads a JSON list of messages with role and content fields from stdin. Provide an initial system message, alternate user and assistant, end with user. Use a reviewed SmolLM Instruct GGUF with compatible special markers and EOS.

```sh
printf '%s' '[{"role":"system","content":"You are helpful."},{"role":"user","content":"Hello!"}]' |
  python3 tools/reference_text.py model.gguf \
  --rust-bin rust/strato-model/target/release \
  --decoder build/strato-decode --context 128 \
  --new-tokens 16 --packed --chatml
```

Limits: 32 messages, 16 KiB rendered text and context budget. Reserved markers in content are rejected; model Jinja templates are not executed. JSON output reports IDs, text and timings. Hosted CI 49924705555 matched all three conversations and four generated tokens against llama.cpp. An optional local text bridge is under qualification. See the [decoder procedure](../../decoder.md).

## 13. Resident local service and Studio

The separate inference service preview retains one CPU model in memory, resetting logical KV state between requests. Select a reviewed GGUF and its expected SHA256 digest. Initialize the local credential before starting; do not expose the port to the network.

```sh
export STRATO_REFERENCE_TOKEN="$(python3 -c   'import secrets; print(secrets.token_hex(32))')"
python3 tools/reference_service.py model.gguf   --sha256 "$MODEL_SHA256"   --rust-bin rust/strato-model/target/release   --decoder build/strato-decode --context 128 --port 8766
```

GET /health checks the worker; POST /v1/generate accepts JSON with prompt or messages and max_new_tokens, with Bearer authorization. Do not log the token. Read the [complete procedure and limits](../../reference-service.md). The direct reference serializes generation (no browser access). POST /v1/stream adds a unique request_id; POST /v1/cancel acknowledges stop. Wait for a cancelled terminal record. Stop occurs at a token boundary; prefill is not preempted. Hosted run 49926973259 confirmed raw/ChatML/raw parity and zero per-request weight load on one model, not general speed. The separate Studio bridge is experimental.

Generate a different STRATO_STUDIO_TOKEN in the trusted shell, retain the original server credential, then run:

```sh
STRATO_STUDIO=1 STRATO_INFERENCE=1 STRATO_REFERENCE_PORT=8766 \
  node apps/control/server.mjs
```

In the local browser enter only the Studio credential. Never expose the ports. The bridge rejects foreign origins and concurrent generations. Streaming and cooperative stop are experimental; TLS and multiuser authorization are not implemented. Restart both services after an uncertain generation transport failure. See the complete procedure.

## AMD gfx1151 source preview

A separate Linux HIP build can select packed matrix projections on gfx1151 with an explicit device ordinal and memory budget. Attention and KV remain on CPU; errors stop the worker, with no silent fallback. Standard packages remain CPU-only. Follow the [build and physical qualification procedure](../../hip-preview.md). No GPU performance is qualified yet.

## Native service and persistent index

The Linux C++ candidate uses native Rust tools and the resident decoder without Python: [build and procedure](../../native-server.md). The HIP reference remains separate. Local FTS5 stores text sources with SHA-256 and offsets: [procedure](../../knowledge-index.md). Opt-in Studio RAG: set STRATO_KNOWLEDGE=1, an absolute STRATO_KNOWLEDGE_STORE and a distinct STRATO_KNOWLEDGE_TOKEN. Provision Python 3/FTS5; see the linked procedure. Extracted text only, unencrypted, one operator; selected excerpts are not verified answer citations.

## 14. Local document import and inference package

The operator can import reviewed PDF (Poppler required), DOCX, PPTX, ODT and ODP using tools/knowledge_import.py --store ./knowledge ID LABEL FILE. The 16 MiB file and 256 KiB text limits apply; no OCR or parser sandbox. Schema 2 migrates the existing index; back up first. Original and extracted digests are shown separately; offsets refer to extracted text. The new inference preview package contains the native server and Rust tools, without Python or Node dependencies for inference. See [knowledge](../../knowledge-index.md) and [native service](../../native-server.md) for precise setup and limitations.

## 15. Public HTTP(S) knowledge sources

Text files are indexed directly. Set STRATO_KNOWLEDGE_WEB_HOSTS to explicit comma-separated public DNS hostnames and restart the knowledge-enabled control service. Studio will expose the authenticated page import form; CLI: tools/knowledge_web.py --store ./knowledge --allow-hosts example.org ID LABEL URL. Public IPv4 HTTP(S) on standard ports supports UTF-8/ASCII text or HTML, PDF with Poppler, DOCX, PPTX, ODT and ODP. Only the operator CLI can import XLSX or ODS by URL. Retain the original for review. Limits are 2 MiB response, 256 KiB text, three redirects and 12 seconds. No credentials, scripts, private addresses or autonomous crawling. Schema 3 preserves the final URL and both digests. Use HTTPS and reviewed sources, inspect excerpts. See [configuration and limits](../../knowledge-index.md).

To fetch a page again, use --refresh ID in place of ID LABEL URL. A revision check prevents concurrent overwrites. On HTTP 409, reload the list and review the source. The --source ID search filter limits results and grants no permissions.

## 16. Indexing from the terminal

From the repository root, prepare notes.txt in UTF-8. Use a private store and replace example.org with the approved host in both the URL and the allowlist. Search returns offsets in the extracted text. Chat also requires the inference service.

```sh
export STRATO_RAG=1
python3 tools/knowledge_index.py --store ./knowledge ingest note Notes notes.txt
python3 tools/knowledge_index.py --store ./knowledge search "Rome" --source note
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org \
  page Example https://example.org/
python3 tools/knowledge_web.py --store ./knowledge --allow-hosts example.org \
  --refresh page
```

Keep original files separately. If a refresh fails, confirm that the previous source is present before retrying. The index keeps only the current version. To revisit an original URL that redirected, import it again with the same ID.

## 17. XLSX and ODS spreadsheets

To enable Spreadsheet source, set STRATO_KNOWLEDGE_SHEETS=1 on the Knowledge service and restart it. Studio sends the full file up to 1 MiB to the local server even if only one sheet is selected. The CLI accepts up to 16 MiB. Extracted text is limited to 256 KiB. Review hidden data too. The importer never evaluates formulas. Stored results may be stale. Preview leaves the index unchanged.

```sh
python3 tools/knowledge_import.py --preview --sheet Data example.xlsx
python3 tools/knowledge_import.py --store ./knowledge --sheet Data \
  data "Data 2026" example.xlsx
```

## 18. Users, groups and RAG access
To enable account mode, stop the service and back up the index. As the service OS user, set STRATO_KNOWLEDGE_STORE to a private absolute path and run strato account bootstrap once. Choose a password of at least 12 characters. Existing documents become private to the first administrator and remain inactive. Restore the backup to undo migration.

Unset STRATO_STUDIO_TOKEN and STRATO_KNOWLEDGE_TOKEN. Start the loopback server with STRATO_ACCOUNTS=1 and STRATO_STUDIO=1. In Account choose Add user, verify the identity and select Approve. Disable revokes sessions. Remove user deletes owned documents by default. Optionally select an active recipient before confirming. Transferred documents become private and inactive. Keep a second local administrator for recovery.

The admin role grants management privileges. The initial admin and user groups are editable and independent of roles. Users can belong to several groups. In Knowledge administrators can share their own documents with everyone or selected users and groups. Replacing content clears sharing and activation.

The CLI uses strato account and strato knowledge with JSON on stdin and STRATO_SESSION. For LDAP and multiple SSO providers set STRATO_IDENTITY_PROVIDERS to the absolute path of the private JSON file (0600). LDAP requires ldapwhoami and TLS. Local and LDAP accounts support TOTP MFA. Protect disk and backups because MFA keys and documents are unencrypted. See [configuration, CLI examples and limits](../../accounts.md). For OAuth and OIDC, remove unused providers and enter each registered client ID and secret in the private file. Blank values or the old REPLACE marker stop startup.

The protected admin account cannot be removed, disabled or demoted. To upgrade a schema 4 account store, stop the service and run strato account migrate NAME with an active local administrator. Credentials and documents remain intact, the login becomes admin and all sessions end. Administrators may edit names and email, and reset other local users’ passwords.

Configure STRATO_OPERATOR_NAME and STRATO_OPERATOR_CONTACT and adapt the privacy and acceptable use notices. STRATO_GRAVATAR=0 prevents email hash transmission. Account → Server audit provides filters, JSON export and SHA-256 chain verification. CLI commands are strato account audit and strato account audit-verify. Retention is capped at 50,000 events and defaults to 365 days, configurable with STRATO_AUDIT_DAYS. Keep independent protected exports.

## 19. Encrypted backup and recovery
On Linux run as the OS account that owns the index. Use Node 22+, Python 3.11+ and SQLite with FTS5 and serialization. Set STRATO_KNOWLEDGE_STORE and assign absolute paths to KEY, ARCHIVE and NEW for the key file, archive and new directory. Use private parent directories (0700). Generate the key once and keep it separately.

```sh
strato recovery keygen "$KEY"
strato recovery backup "$KEY" "$ARCHIVE"
strato recovery verify "$KEY" "$ARCHIVE"
strato recovery restore "$KEY" "$ARCHIVE" "$NEW"
STRATO_KNOWLEDGE_STORE="$NEW" strato recovery compare "$KEY" "$ARCHIVE"
```

Backup v2 includes available originals, the index, users, MFA, audit, chats, current sandboxes and personal Libraries. Sessions, sharing links and incomplete uploads are excluded. Check missing_originals for historical sources requiring reimport. Keep the database and STRATO_RECOVERY_TMP on encrypted volumes. Save provider configuration separately.

Restore leaves the running server untouched. Check access and documents and reapply later revocations and deletions before switching. Compare checks audit continuity on schema 5. The optional stratotensor-backup.timer user unit creates and verifies a daily archive. Configure retention and off-site copies. See the [recovery procedure](../../recovery.md).

## 20. Plugins and user storage

Install stratotensor-rag and stratotensor-mcp as needed. Both start disabled. In Plugins → Server plugins an administrator can enable or disable either without a restart. Knowledge management requires at least one active consumer. Managed MCP uses the account session on /mcp. Both tools respect the same personal document selection.

In Account expand a user to edit Personal Library. The initial quota is 5 GB. A lower quota preserves existing files. Check committed storage in Account. If capacity is insufficient, new approvals and quota increases are refused. Quotas are logical. Allow extra space for temporary copies. In Settings configure sandbox cleanup. By default the server removes files after 7 days since the last output or above 20 GB in total, oldest conversation first.

Install the matching stratotensor-documents package and enable Documents in Plugins. This plugin starts disabled and leaves Knowledge access unchanged. Exported documents count towards sandbox limits and are included in backups. Each export restarts the conversation’s file retention interval. Greek and Cyrillic PDF text requires Pycairo and suitable system fonts.

```sh
strato plugin list
strato plugin enable rag
strato plugin enable mcp
strato plugin enable documents
echo '{"name":"alice","gb":10}' | strato library quota
echo '{"days":7,"gb":20}' | strato sandbox configure
```

## 21. Hybrid search and local vectors

When RAG is enabled, users can combine keyword and vector similarity searches. The built-in English/Italian glossary covers a limited set of concepts. Only active and authorized sources participate in chat ranking. Audit records include the method, vocabulary identifier and result count.

For a specialized domain, prepare an approved UTF-8 corpus with one context per line. Run the commands as the service user. Fit learns term associations from the supplied file. Keep private user data out of this shared vocabulary.

```sh
strato rag fit contexts.txt domain.vec
strato rag check domain.vec
echo '{"query":"salvataggi giorni","mode":"hybrid"}' | strato knowledge rag-search
```

To replace the glossary, set STRATO_RAG_VECTORS to the absolute model path and STRATO_RAG_SHA256 to the verified digest. Restart the service. Back up model and configuration separately. If verification fails, vector modes return HTTP 424. Keywords remains available. For HTTP 422 narrow the selection. Limits include 2 MiB of excerpts, 4,096 passages and a compute budget. See the [RAG guide](../../rag.md).

**Counts with evidence.** With RAG and MCP enabled, strato_read_counts accepts up to 16 prefix and suffix pairs. A line must contain the prefix, one space, a nonnegative integer, one space and the suffix. Only unique returns a count with source ID, hashes and offsets. See the [RAG guide](../../rag.md).

## 22. Speed and progressive precision

With matching core and inference packages the native server accepts --plan block, draft or layered and --threads from 1 to 8. The default is serial on one thread. Check AVX2 availability before adding --kernel avx2. To revert, remove these options and restart the server.

Block shares weights across four prompt positions. Draft also verifies continuations drawn from the current request. Layered adds a 4-bit vocabulary index and uses the original weights for every remaining contender. This requires extra memory. Compare timings and tokens with the same model and thread count. Streaming retains one token per credit. These experimental plans are CPU only.

For approximate CPU inference try --plan digit16 or --plan digit8 on quantized models. Both compile an extra copy of the integer weight codes at startup. Digit16 retains a second digit for the rounding residual. Either plan can change the response. Check index_bytes, first-token latency, decode rate and generated IDs against block with the same thread count. Restart with serial to revert.

For verbatim records, enable RAG and activate the intended sources. Send {"queries":["Aster backups","Orion backups"]} to strato knowledge rag-quotes on standard input. Managed MCP offers strato_quote_knowledge with both plugins enabled. Up to 16 lookups share a scan. Only unique lines return text. Verify the source and keep untrusted quotations separate from instructions.

To measure precision on a CPU with a STRDEC2 model, pipe the token IDs of a sample text to strato-decode model.bin --audit-digits. Use 2 to 4096 space-separated IDs within the exported context. The comparison uses two threads and up to 128 MiB extra for reference scores. The changed field counts positions where the most likely token differs from block. The mean_kl field measures average divergence across the vocabulary. Check performance on your own tasks even when both values are low.

With digit plans and the avx2 selector, prefill_width reports the maximum number of prompt positions processed together. A value of 8 requires compatible quantized projections. The digit_vnni field indicates whether the process prepared any matrices for AVX-512 VNNI. Check both fields in the initial worker message before comparing machines.

With SIMD digit plans the cache groups eight adjacent keys within the existing memory budget. Long requests can distribute prompt positions or, during generation, attention heads across threads. No additional settings are required. Keep context size and thread count fixed when measuring latency.

For repetitive text try --plan digit16-draft on the native server. It proposes continuations from the active request and checks them with digit16. When matching passages disagree, it uses only the common part. Check the worker counters proposed and accepted alongside total response time. Speculation can slow down irregular text. Streaming still processes one position per credit. Select digit16 to disable proposals.

**Activation-guided proposals.** With --plan digit16-activation --kernel avx2 --threads 2 the CPU server looks for similar states in the last 256 positions when suffix matching fails. Digit16 verifies every proposal. Check activation_proposed and activation_accepted and compare latency with digit16-draft. The vectors occupy 132 KiB per request. Streaming disables proposals.

**Questions about one document.** The local digit16 or digit16-draft worker accepts up to 16 prompts in worker.branches(prompts, n). Place common text before the questions. Group only data approved for the same caller. The reused field counts shared prompt IDs. The cache resets after each group. See the [protocol](../../verified-decoding.md).

**Verified numeric fields.** From the source tree, use FieldPlan in tools/field_plan.py to read integers from fixed-format documents. Supply an approved template and SHA-256 from a trusted channel. Check permissions before reading. The plan returns source offsets and sends only free prompts to the worker. A mismatched document stops the group.

## Local CPU training

With managed accounts, install stratotensor-training from the same server build or use the updated portable kit. Enable Training in Plugins. The server runs one job at a time. Each user can retain eight jobs with two queued or running. The server holds up to 128. Use a local filesystem with POSIX locking. Disabling the plugin pauses active jobs at the last checkpoint, written every 20 steps. After a restore review Jobs and use Resume. Deleting a job leaves derived models and backups intact.

## Chat from an external client

Send POST /api/chat to Studio with Authorization: Bearer followed by your session token, and Content-Type: application/json. For a single reply use the following body.

```json
{"model":"stratotensor","stream":false,
 "messages":[{"role":"user","content":"Hello"}]}
```

Omit stream for one JSON line per increment. Append message.content until done=true. Resend the history with alternating user and assistant turns. An error or disconnection before the final confirmation indicates an incomplete answer.

Keep the service on loopback. For a remote server use ssh -N -L 8765:127.0.0.1:8765 user@server. Check GET /api/tags with the same token. A 429 response means the worker is busy. Generation is limited to 256 tokens. Managed replies follow Studio storage rules.

## Checking an MoE model

In Models select Qwen4-35B-A3B and check space for all three GGUF parts. Compare the same files on CPU and the llama.cpp HIP or CUDA plugin. GPU loading requires room for all experts, runtime overhead and context. Reducing the output token limit leaves the size of the weights unchanged. In a container also check the memory available to the cgroup.

To test retrieval, create a document containing a unique fact. Enable RAG or MCP, activate that document and select an excerpt in Chat options. Verify the answer and its reference. Revoke access and confirm that a fresh search omits the document. Use a new chat for each comparison because earlier turns may contain text already sent to the model.

## Persistent XDNA2 in a Proxmox container

Check the amdxdna driver and /dev/accel/accel0 on the Proxmox host. In the container check the authorized group with id lemonade and getent group render. Use the container group ID. The tested mapping used slot dev3 and GID 105. Keep unrelated devices intact and avoid duplicate mappings.

Save the previous settings in /etc/pve/lxc/<CTID>.conf and schedule a clean container shutdown before editing. Keep one entry for each setting. The second keeps the initial 8 MiB soft limit and allows processes in this container to raise their limit to 4 GiB. Check the memory available on the host.

```ini
dev3: /dev/accel/accel0,uid=0,gid=105,mode=0660
lxc.prlimit.memlock: 8388608:4294967296
```

Start the container, install the NPU plugin and check that both services are enabled. The new RPM unit requests LimitMEMLOCK=4G for lemond. A systemctl edit --runtime override expires when the container reboots. With an older package, run systemctl edit lemond without --runtime and add LimitMEMLOCK=4G under [Service]. Preserve other directives. When idle, run systemctl daemon-reload and systemctl restart lemond.

```bash
systemctl enable --now lemond.service stratotensor-studio.service
systemctl is-enabled lemond.service stratotensor-studio.service
systemctl is-active lemond.service stratotensor-studio.service
runuser -u lemonade -- python3 -c 'import os; os.close(os.open("/dev/accel/accel0",os.O_RDWR))'
pid=$(systemctl show -p MainPID --value lemond)
grep 'Max locked memory' /proc/"$pid"/limits
```

Repeat the checks after a full container start. The daemon should show 4294967296 in both columns. To roll back, restore just the settings you changed, including any local overrides, and perform a clean container shutdown and start.

In Models → Manage AMD NPU review the FastFlowLM license, install the backend and load a compatible model. Test inference checks placement before and after generation and accepts the exact FLM checkpoint reported by Lemonade. Unload releases memory and keeps the weights. Delete from disk asks for confirmation and removes local weights for all users. This option is available for downloaded, unloaded FLM chat models. Avoid concurrent changes through other daemon clients. A removed model may remain available to download again.

On an idle server run the following checks as root. The first inspects the catalog without generating text. The second runs a warm-up and three calls. Check the output hashes and the activity counters separately. A missing counter leaves attribution unresolved.

```bash
probe=/usr/libexec/stratotensor-studio/tools/xdna_pair.py
python3 -IB "$probe" --preflight
python3 -IB "$probe"
```

Interpret the report in stages. A catalog-ready result confirms model selection. An HTTP success confirms that the daemon answered. A matching device before and after the call describes the placement reported by the provider. For example, a reply naming qwen3:0.6b is valid for qwen3-0.6b-FLM when that exact checkpoint appears on both reads.

If engine times are missing, check the device command counters separately. They cover all hardware contexts on accel0, so keep other workloads idle. A command count has no direct conversion to milliseconds, utilization or tokens. Changes in the set of contexts invalidate a comparison.

In Models → Manage AMD NPU select Open paired report and choose a --pair or --pair-moe JSON file up to 256 KiB. Studio recomputes median times locally in the browser without uploading the file. The first row shows how long both jobs took together. The next rows show each request. Device counts cannot replace missing engine times.

## Checking web sources and GPU assistance

Use public URLs for search sites and Knowledge imports. Studio checks redirect targets as well. Links with user credentials or recognized query fields such as `access_token`, `key` or `code` can be refused even if the host is approved. A sensitive link blocks the other direct links in the same automatic request. Treat Dropbox sharing links as private.

For XDNA2 trials, run `--check-stream` before `--bench-moe`. If a case fails, read `failure.phase`, `mode`, `step` and the optional trial number. A failure at `flm-drain` means Studio was still waiting for the helper after the GPU returned. Discard incomplete runs when comparing timings.

With the GPU idle and MoE weights installed, load only qwen3-0.6b-FLM in Lemonade. Run as root with matching Early.82 packages. Check contextFacts and rankingValid separately from completion. Under runs.snapshot inspect snapshotLimitBytes in each draft row. Under runs.realign compare firstAt and rebasedAt. Use --suite-moe for all seven checks.

```bash
draft=/usr/libexec/stratotensor-studio/tools/xdna_draft.py
runuser -u stratostudio -- python3 -IB "$draft" --check-moe-recovery
```
