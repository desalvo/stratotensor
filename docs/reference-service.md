# Resident native inference reference

This explicit experimental service is separate from the optional Node control bridge and Studio. It serves one reviewed local GGUF model, CPU by default, one request at a time. No production networking, batching, scheduler integration, direct browser access, GPU execution, cross-user cache reuse, TLS, multi-user authentication, automatic restart or model management.

## Build and configure

Use a trusted source tree and binaries. Build the Rust model tools and native decoder:

```sh
cargo build --manifest-path rust/strato-model/Cargo.toml --release --locked --offline
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --target strato-decode
```

Set `MODEL_SHA256` to the independently reviewed 64 lowercase hex digit digest of the local supported GGUF. The server verifies the private snapshot's bytes against this digest; a digest alone is not proof of provenance. Allow disk space for the private GGUF copy and temporary decoder export (each limited to about 1 GiB). The native loader limits weight and KV payloads to 1 GiB combined, not total RSS or activation memory.

Generate an independent local secret and start the service (do not log the token):

```sh
export STRATO_REFERENCE_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
python3 tools/reference_service.py model.gguf \
  --sha256 "$MODEL_SHA256" --rust-bin rust/strato-model/target/release \
  --decoder build/strato-decode --context 128 --port 8766
```

The token is required and removed from the child process environment. Keep it private; do not expose this port, set up a reverse proxy or forward it to other hosts. Use Ctrl-C or SIGTERM to stop and clean up normal startup/session artifacts; a process killed forcibly may leave its private temporary directory. Default packed scalar CPU, explicit `--kernel avx2` requires CPU support; `--fp32` selects the expanded reference. Startup, tokenizer and worker operations have bounded timeouts. Standalone generation is serialized. The HTTP server allows four simultaneous handlers, including the stop route. In [managed parallel chat](accelerators.md#parallel-chat) the accept thread waits up to 50 ms for a closing handler to free a slot before rejecting an excess connection. Generation conflicts still return HTTP 429 immediately after admission checks. Slow local clients can still impede service availability. This is not a hardened public server.

## API

All requests need `Authorization: Bearer TOKEN`; the HTTP Host must be the configured loopback address and port (or localhost); requests with Origin are rejected. Only the exact routes below are implemented. The server has no CORS, cookies, filesystem access selectors or user-configurable model/backend paths.

| Method/route | Purpose |
|---|---|
| GET /health | Readiness of the current native worker |
| POST /v1/generate | JSON object with either prompt (string) or messages (explicit ChatML list), and max_new_tokens (integer 1–256) |
| POST /v1/stream | Same request plus request_id (32 lowercase hex digits); NDJSON incremental snapshots |
| POST /v1/cancel | JSON object containing only the matching request_id; returns 202 accepted or 409 not active |

Use the same secret in a trusted local terminal. Example Python standard-library client, avoids placing it in command arguments:

```sh
python3 - <<'PY'
import os, json, urllib.request
req = urllib.request.Request("http://127.0.0.1:8766/v1/generate",
    data=json.dumps({"prompt":"The capital of Italy is","max_new_tokens":8}).encode(),
    headers={"Content-Type":"application/json",
             "Authorization":"Bearer "+os.environ["STRATO_REFERENCE_TOKEN"]})
with urllib.request.urlopen(req,timeout=180) as response:
    print(json.load(response))
PY
```

For ChatML replace prompt with a messages list, beginning with an explicit system turn, alternating user and assistant, ending with user. See [decoder](decoder.md). Body max 128 KiB, raw/rendered prompt max 16 KiB, tokenized prompt plus generation must fit the configured context (max 4096). Duplicate fields, unknown fields, invalid UTF-8, incompatible model markers and invalid requests are rejected. JSON includes generated token IDs, decoded text, finish_reason, per-request prefill/generation seconds and resident flag. UTF-8 output truncated mid-sequence may contain a replacement character. New requests never accumulate conversation history: submit all required messages explicitly.

### Streaming and cancellation (development preview)

The stream begins with a start record containing request_id. Each token record
contains token_id, generated_tokens (monotonic), and text (the **entire decoded
prefix**, not an append-only delta; partial UTF-8 bytes may be corrected by
the next record). A done record includes finish_reason (eos, length, cancelled),
generated_tokens (emitted count), native_generated_tokens (may be one more
when cancelling), prompt_tokens and seconds. Stream seconds measure elapsed
prefill, generation, prefix decoding and flow-control waits, not kernel time.
An error record, malformed/truncated stream, or missing terminal record is not
a successful generation. Body <= 128 KiB, line <= 256 KiB, stream <= 8 MiB,
one outstanding generation. The native worker grants one token credit at a
time; it waits for next or cancel before proceeding. The explicit cancellation
route acknowledges receipt (202), not completion: only a terminal cancelled
record confirms that the native worker reset its logical KV state. Prefill or
an individual token calculation is not preempted; stop occurs at the next
token boundary. A completed generation may beat a concurrent stop request.
A socket closure requests cooperative cancellation on the next output; if
transport/protocol state is uncertain, the control bridge fails closed and
requires operator restart. There is no automatic retry or resume. An
unexpected worker protocol/deadline failure terminates that worker.

The native worker reuses weights, resets logical KV state on every request and reports zero per-request weight-load time; total startup also includes GGUF validation, export and load. It does not erase the physical KV buffers after every request. On protocol/timeout failures it terminates and the API returns unavailable until operator restart. No performance guarantee. Local synthetic tests compare repeated and different token prompts to the one-shot decoder and validate HTTP schema, framing, credential requirements, snapshot hash, and worker timeout. Hosted CI 49926973259 passed real pinned SmolLM2 raw → ChatML → raw parity, all three returned HTTP 200, unauthorized health returned 401, and per-request load time was zero. One-model test, not a production benchmark.


## Optional local Studio and control bridge

After starting the reference service, keep its original credential available in the trusted operator shell (do not enter it into Studio). Generate a **different** credential for Studio, and start the opt-in control bridge:

```sh
export STRATO_STUDIO_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
STRATO_STUDIO=1 STRATO_INFERENCE=1 STRATO_REFERENCE_PORT=8766 \
  node apps/control/server.mjs
```

Open http://127.0.0.1:8765/web/ in a trusted **local** browser. Select Chat → Local text conversation. Supply only STRATO_STUDIO_TOKEN through the protected local terminal workflow of your choice. Connect, enter a plain message and set the new-token budget. Text snapshots appear as tokens arrive. Stop generation requests cancellation; wait for confirmation. A stopped or incomplete reply is removed from the conversation and can be edited/resubmitted; disconnect and reset are disabled while generating. Disconnect clears the credential and text in the tab; New conversation clears text without disconnecting. No browser storage is used for these values. The control bridge receives only fixed health/generate/stream/cancel routes and holds the independent upstream token server-side. It forwards only to a configured loopback TCP port, never follows redirects and allows one in-flight generation and its matching stop request. Status indicates configuration, not verified model readiness. An uncertain generation transport failure requires stopping and restarting both services; an unexpected tab closure may leave native work running until the next token boundary; restart both services before retrying an uncertain request.

Use only supported reviewed SmolLM Instruct GGUF; the model cannot be selected by the browser. The browser sends the entire bounded conversation (32 messages including system, 16 KiB rendered, context enforced upstream), so shorter prompts and generation budgets may be required. The panel renders returned plain text, not executable markup. Draft controls, knowledge sources, media, agents, artifact generation and catalog model references remain separate and do not enter inference. No durable history, RBAC, TLS, distributed scheduling, or GPU backend. Do not bind or expose either service outside loopback, including via proxy/tunnel. The reference and bridge must be administered together; an operator model change requires a new browser session.

The proxy and session unit tests check credential separation, same-origin restrictions, body bounds, concurrency, timeout and no redirect. The full hosted comparison now also checks the fixed control hop against the real model; the actual model control-hop comparison passed run 49929686650. New streaming and cancellation are under qualification. Browser smoke uses a synthetic upstream only.


Headless access uses the same fixed bridge, with no GUI required (STRATO_STUDIO may remain unset). With the Studio credential in the local operator environment:

```sh
node apps/control/cli.mjs server health
printf '%s' '{"prompt":"The capital of Italy is","max_new_tokens":8}' | \
  node apps/control/cli.mjs server generate
```

The client reads bounded JSON from stdin and returns the bounded result; there is no automatic retry or prompt logging.

To stream from a headless client, use a unique request ID (or omit it to let the
CLI generate it). To stop, use the same ID in a second local terminal and the
same Studio credential. Wait for a terminal record on the first terminal.

```sh
REQUEST_ID="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
printf '{"prompt":"The capital of Italy is","max_new_tokens":8,"request_id":"%s"}' "$REQUEST_ID" | \
  node apps/control/cli.mjs server stream
# In another terminal, with the same request ID:
printf '{"request_id":"%s"}' "$REQUEST_ID" | node apps/control/cli.mjs server cancel
```

## Optional HIP source candidate

See [HIP preview](hip-preview.md) for the separate build, explicit device budget, backend attestation and physical qualification. No silent CPU fallback. Standard packages remain CPU-only.

## Native Linux alternative

See [native Linux HTTP service](native-server.md) for the opt-in C++ source candidate using the same API. The Python service remains the reference and the HIP path until qualification.
