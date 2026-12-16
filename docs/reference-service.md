# Resident native inference reference

This explicit experimental service is separate from the existing read-only Node control preview and Studio. It serves one reviewed local GGUF model, CPU only, one request at a time. No production networking, streaming, batching, scheduler integration, browser access, GPU execution, cross-user cache reuse, TLS, multi-user authentication, automatic restart or model management.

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

The token is required and removed from the child process environment. Keep it private; do not expose this port, set up a reverse proxy or forward it to other hosts. Use Ctrl-C or SIGTERM to stop and clean up normal startup/session artifacts; a process killed forcibly may leave its private temporary directory. Default packed scalar CPU, explicit `--kernel avx2` requires CPU support; `--fp32` selects the expanded reference. Startup, tokenizer and worker operations have bounded timeouts. Generation is serialized; slow local clients can still impede service availability. This is not a hardened public server.

## API

All requests need `Authorization: Bearer TOKEN`; the HTTP Host must be the configured loopback address and port (or localhost); requests with Origin are rejected. Only the exact routes below are implemented. The server has no CORS, cookies, filesystem access selectors or user-configurable model/backend paths.

| Method/route | Purpose |
|---|---|
| GET /health | Readiness of the current native worker |
| POST /v1/generate | JSON object with either prompt (string) or messages (explicit ChatML list), and max_new_tokens (integer 1–256) |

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

The native worker reuses weights, resets logical KV state on every request and reports zero per-request weight-load time; total startup also includes GGUF validation, export and load. It does not erase the physical KV buffers after every request. On protocol/timeout failures it terminates and the API returns unavailable until operator restart. No performance guarantee. Local synthetic tests compare repeated and different token prompts to the one-shot decoder and validate HTTP schema, framing, credential requirements, snapshot hash, and worker timeout. Full hosted CI compares real pinned model output over this API against the previously qualified one-shot raw and ChatML outputs; those new tests must complete before real-model service parity is claimed.
