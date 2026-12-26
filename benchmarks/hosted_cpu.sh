#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
# Isolated hosted Linux x86_64 CPU baseline. External comparators are not distributed.
set -euo pipefail
export LC_ALL=C
root="$(pwd)"
mode=()
if [[ "${3:-}" == "--forks" ]]; then mode=(--forks); fi
work="$(mktemp -d)"
llama_pid=""
ollama_pid=""
cleanup() {
  if [[ -n "$llama_pid" ]]; then kill "$llama_pid" 2>/dev/null || true; wait "$llama_pid" 2>/dev/null || true; fi
  if [[ -n "$ollama_pid" ]]; then kill "$ollama_pid" 2>/dev/null || true; wait "$ollama_pid" 2>/dev/null || true; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
mkdir -p "$root/benchmark-results" "$work/ollama"
model_rev=70aea55455e563ba7fd0deac27af1c27ee4d8e85
model_sha=2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d
llama_rev=123d31f7860916dead7eb13753be014a36ee9e43
ollama_version=v0.40.21
ollama_sha=cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b
# Fixed official sources, pinned revision and published checksums.
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 300 \
  "https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/$model_rev/SmolLM2-135M-Instruct-Q4_K_M.gguf" -o "$work/model.gguf"
printf '%s  %s\n' "$model_sha" "$work/model.gguf" | sha256sum -c -
cargo run --release --manifest-path "$root/rust/strato-model/Cargo.toml" --locked --offline -- "$work/model.gguf" --validate-weights \
  > "$root/benchmark-results/strato-gguf-inspection.txt"
# Reference token-ID inference smoke. Not an engine speed comparison.
cargo build --release --manifest-path "$root/rust/strato-model/Cargo.toml" --locked --offline --bins
cmake -S "$root" -B "$work/strato-build" -DCMAKE_BUILD_TYPE=Release -DSTRATO_ENABLE_NATIVE_SERVER=ON
cmake --build "$work/strato-build" --target strato-decode strato-native-server --parallel 2
if [[ "${1:-}" == "--panels-only" ]]; then
  extra=()
  if [[ -n "${2:-}" ]]; then
    test -x "$2"
    extra=(--previous "$2")
  fi
  python3 "$root/benchmarks/verified_decode.py" "$work/model.gguf" "$model_sha" \
    "$root/rust/strato-model/target/release" "$work/strato-build/strato-decode" \
    --panels-only "${extra[@]}" "${mode[@]}" > "$root/benchmark-results/packed-panels.json"
  python3 "$root/benchmarks/precision.py" "$work/model.gguf" "$model_sha" \
    "$root/rust/strato-model/target/release" "$work/strato-build/strato-decode" \
    > "$root/benchmark-results/precision.json"
  exit 0
fi
context=4096
native=OFF
jobs=2
if [[ "${1:-}" == "--paired" ]]; then
  context=256
  native=ON
  jobs=3
  test -x "$2"
  lscpu > "$root/benchmark-results/host.txt"
else
if [[ -n "${GITHUB_SHA:-}" ]]; then
  python3 -IB "$root/benchmarks/rc_hardware.py" --commit "$GITHUB_SHA" \
    --model "$work/model.gguf" --sha256 "$model_sha" | tee "$root/benchmark-results/rc-cpu-model.json"
fi
python3 "$root/benchmarks/managed_rag.py" "$root/rust/strato-model/target/release" "$work/model.gguf" "$model_sha" "$work/strato-build/strato-decode" "$work/strato-build/strato-native-server" > "$root/benchmark-results/managed-rag.json"
cargo run --release --manifest-path "$root/rust/strato-model/Cargo.toml" --locked --offline --bin strato-export-decoder -- "$work/model.gguf" 64 > "$work/reference.bin"
"$work/strato-build/strato-decode" "$work/reference.bin" 4 1 2 3 > "$root/benchmark-results/strato-reference-tokens.json"
rm "$work/reference.bin"
cargo run --release --manifest-path "$root/rust/strato-model/Cargo.toml" --locked --offline --bin strato-export-decoder -- "$work/model.gguf" 64 --packed > "$work/reference.bin"
"$work/strato-build/strato-decode" "$work/reference.bin" 4 1 2 3 > "$root/benchmark-results/strato-packed-tokens.json"
"$work/strato-build/strato-decode" --packed-kernels > "$root/benchmark-results/strato-packed-capabilities.json"
if python3 -c 'import json,sys;sys.exit(not json.load(sys.stdin)["avx2"])' < "$root/benchmark-results/strato-packed-capabilities.json"; then
  "$work/strato-build/strato-decode" "$work/reference.bin" 4 --packed-kernel=avx2 1 2 3 > "$root/benchmark-results/strato-packed-avx2-tokens.json"
fi
rm "$work/reference.bin"
python3 - "$root/benchmark-results" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
a = json.loads((p / "strato-reference-tokens.json").read_text())
b = json.loads((p / "strato-packed-tokens.json").read_text())
report = {"classification": "internal-reference-parity", "equal_tokens": a["tokens"] == b["tokens"], "fp32": a, "packed": b}
caps = json.loads((p / "strato-packed-capabilities.json").read_text())
if caps["avx2"]:
    avx = json.loads((p / "strato-packed-avx2-tokens.json").read_text())
    report["avx2"] = avx
    report["avx2_equal_tokens"] = avx["tokens"] == b["tokens"]
    assert report["avx2_equal_tokens"], report
    assert avx["weight_payload_bytes"] == b["weight_payload_bytes"], report
else:
    report["avx2"] = "unavailable on runner"
(p / "strato-packed-parity.json").write_text(json.dumps(report, indent=2))
assert report["equal_tokens"], report
assert b["weight_payload_bytes"] < a["weight_payload_bytes"], report
PY
printf %s "The capital of Italy is" | python3 "$root/tools/reference_text.py" "$work/model.gguf" --rust-bin "$root/rust/strato-model/target/release" --decoder "$work/strato-build/strato-decode" --context 64 --new-tokens 8 > "$root/benchmark-results/strato-reference-text.json"
printf %s "The capital of Italy is" | python3 "$root/tools/reference_text.py" "$work/model.gguf" --rust-bin "$root/rust/strato-model/target/release" --decoder "$work/strato-build/strato-decode" --context 64 --new-tokens 8 --packed > "$root/benchmark-results/strato-packed-text.json"
if python3 -c 'import json,sys;sys.exit(not json.load(sys.stdin)["avx2"])' < "$root/benchmark-results/strato-packed-capabilities.json"; then
  printf %s "The capital of Italy is" | python3 "$root/tools/reference_text.py" "$work/model.gguf" --rust-bin "$root/rust/strato-model/target/release" --decoder "$work/strato-build/strato-decode" --context 64 --new-tokens 8 --packed --packed-kernel avx2 > "$root/benchmark-results/strato-packed-avx2-text.json"
fi
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --retry 2 --max-time 600 \
  "https://github.com/ollama/ollama/releases/download/$ollama_version/ollama-linux-amd64.tar.zst" -o "$work/ollama.tar.zst"
printf '%s  %s\n' "$ollama_sha" "$work/ollama.tar.zst" | sha256sum -c -
tar --zstd -xf "$work/ollama.tar.zst" --no-same-owner --no-same-permissions -C "$work/ollama"
rm "$work/ollama.tar.zst"
fi
git init -q "$work/llama"
git -C "$work/llama" remote add origin https://github.com/ggml-org/llama.cpp.git
git -C "$work/llama" fetch --depth 1 origin "$llama_rev"
git -C "$work/llama" checkout --detach FETCH_HEAD
test "$(git -C "$work/llama" rev-parse HEAD)" = "$llama_rev"
cmake -S "$work/llama" -B "$work/llama-build" -DCMAKE_BUILD_TYPE=Release \
  -DGGML_NATIVE="$native" -DGGML_CUDA=OFF -DGGML_VULKAN=OFF -DLLAMA_CURL=OFF \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON
cmake --build "$work/llama-build" --target llama-server --parallel "$jobs"
"$work/llama-build/bin/llama-server" --model "$work/model.gguf" --alias baseline \
  --host 127.0.0.1 --port 8080 --ctx-size "$context" --threads 2 --threads-batch 2 --parallel 1 \
  --n-gpu-layers 0 > "$root/benchmark-results/llama-server.log" 2>&1 &
llama_pid=$!
wait_http() {
  local url="$1" pid="$2"
  for ((i=0;i<120;i++)); do
    kill -0 "$pid" 2>/dev/null || return 1
    if curl --silent --fail --max-time 2 "$url" >/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}
wait_http http://127.0.0.1:8080/health "$llama_pid"
if [[ "${1:-}" == "--paired" ]]; then
  python3 "$root/benchmarks/verified_decode.py" "$work/model.gguf" "$model_sha" \
    "$root/rust/strato-model/target/release" "$work/strato-build/strato-decode" \
    --panels-only --previous "$2" --llama --repeats 6 "${mode[@]}" > "$root/benchmark-results/paired.json"
  python3 "$root/benchmarks/precision.py" "$work/model.gguf" "$model_sha" \
    "$root/rust/strato-model/target/release" "$work/strato-build/strato-decode" \
    > "$root/benchmark-results/precision.json"
  exit 0
fi
export OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MODELS="$work/models" OLLAMA_NO_CLOUD=1
export OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=4096
export CUDA_VISIBLE_DEVICES="" ROCR_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES=""
"$work/ollama/bin/ollama" serve > "$root/benchmark-results/ollama-server.log" 2>&1 &
ollama_pid=$!
python3 "$root/benchmarks/tokenizer_parity.py" "$root/rust/strato-model/target/release/strato-tokenize" "$work/model.gguf" > "$root/benchmark-results/tokenizer-parity.json"
python3 "$root/benchmarks/generation_parity.py" "$root/benchmark-results" > "$root/benchmark-results/generation-parity.json"
python3 "$root/benchmarks/chat_parity.py" "$root/rust/strato-model/target/release" "$work/model.gguf" "$work/strato-build/strato-decode" > "$root/benchmark-results/chat-parity.json"
python3 "$root/benchmarks/verified_decode.py" "$work/model.gguf" "$model_sha" "$root/rust/strato-model/target/release" "$work/strato-build/strato-decode" --llama > "$root/benchmark-results/verified-decode.json"
python3 "$root/benchmarks/resident_smoke.py" "$root/rust/strato-model/target/release" "$work/model.gguf" "$model_sha" "$work/strato-build/strato-decode" "$root/benchmark-results" > "$root/benchmark-results/resident-parity.json"
python3 "$root/benchmarks/resident_smoke.py" "$root/rust/strato-model/target/release" "$work/model.gguf" "$model_sha" "$work/strato-build/strato-decode" "$root/benchmark-results" "$work/strato-build/strato-native-server" > "$root/benchmark-results/native-resident-parity.json"

wait_http http://127.0.0.1:11434/api/version "$ollama_pid"
printf 'FROM %s\nPARAMETER num_ctx 4096\nPARAMETER num_gpu 0\nPARAMETER num_thread 2\n' "$work/model.gguf" > "$work/Modelfile"
"$work/ollama/bin/ollama" create baseline -f "$work/Modelfile"
export model_rev model_sha llama_rev ollama_version
python3 - "$work/config.json" <<'PY'
import json, os, platform, sys
from pathlib import Path
common = {
    "model": "baseline", "model_revision": os.environ["model_rev"],
    "weights_sha256": os.environ["model_sha"], "tokenizer_sha256": os.environ["model_sha"],
    "tokenizer_fingerprint_kind": "same verified GGUF artifact containing tokenizer; not tokenizer-only hash",
    "quantization": "Q4_K_M", "backend": "CPU", "device": platform.machine(),
    "context": 4096, "license": "Apache-2.0"
}
engines = [
    dict(common, name="llama.cpp", port=8080, version=os.environ["llama_rev"],
         launch_config="2 threads; 2 batch threads; 0 GPU layers; parallel 1; GGML_NATIVE=OFF"),
    dict(common, name="ollama", port=11434, version=os.environ["ollama_version"],
         launch_config="Modelfile num_gpu 0; num_thread 2; num_ctx 4096; OLLAMA_NUM_PARALLEL=1")
]
cpu = Path("/proc/cpuinfo").read_text().splitlines()
model = next((x.split(":",1)[1].strip() for x in cpu if x.startswith("model name")), platform.processor())
config = {"hardware": f"GitHub hosted Linux x86_64; {model}; logical CPUs {os.cpu_count()}; shared VM",
          "cache_policy": "warm repeated prompt; default engine prefix cache policies; not controlled",
          "engines": engines}
Path(sys.argv[1]).write_text(json.dumps(config), encoding="utf-8")
PY
python3 "$root/benchmarks/compare.py" --config "$work/config.json" --prompts "$root/benchmarks/prompts.json" \
  --output "$root/benchmark-results/hosted-cpu-baselines.json" --repetitions 5 --max-tokens 64
