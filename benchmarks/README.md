# Comparative benchmark protocol
The CI workflow .github/workflows/performance.yml runs on main pushes and pull requests using hosted CPU runners. It executes protocol tests against loopback mock servers and the native StratoTensor kernel benchmark. Mock measurements are not competitor benchmarks.

## Hosted CPU baselines
A separate real baseline job runs for main commits containing `[full-ci]` or manual selection `hosted-cpu`. It downloads the pinned Apache-2.0 SmolLM2-135M-Instruct Q4_K_M GGUF (verified SHA-256), downloads and verifies the standalone Ollama v0.40.21 Linux archive (large download), and builds llama.cpp at commit 123d31f7860916dead7eb13753be014a36ee9e43 from source. Both use the same local GGUF, loopback services, two requested CPU threads and a 4096-token context. Their results and logs are uploaded, not the engines or model binaries. The exact upstream sources and digests are recorded in hosted_cpu.sh. Standalone external comparators are not dependencies of the distributed StratoTensor product; the hosted job must still be reviewed for platform and third-party license terms. The tokenizer fingerprint is the identical GGUF file hash, not a separately extracted tokenizer hash. This is a preliminary CPU baseline on a shared VM, not a qualified performance claim. vLLM CPU packaging is not included in this job yet. See [resident decoding](../docs/verified-decoding.md) for the paired native experiment. Run python3 benchmarks/quotes.py separately to measure literal retrieval latency.

The manually dispatched physical job uses one pre-provisioned host for all engines. Do not attach a persistent or privileged production runner to this public repository. A main-only job condition is not a security boundary against a modified workflow in an untrusted PR. Use ephemeral, isolated runners with no secrets, no production network/storage access, and enforce trusted workflow/ref restrictions outside the workflow (or move physical execution to a restricted private controller repository). Require approval on the hardware-benchmark environment and do not register a runner until isolation is established. Use unprivileged services on loopback only.

## Provisioning
Install exact reviewed versions of Ollama, llama.cpp server and vLLM supported on the selected hardware. StratoTensor will join once it has a compatible completion server. Check dependencies and model licenses before downloading or redistributing. No external binaries or model weights are bundled; the physical job does not install them automatically. The separate hosted CPU baseline job provisions its pinned comparators as described above. Set each server to the same context, device policy, model revision, tokenizer, comparable quantization and sampling options. Record all launch options, backend, driver, runtime, thermal state, power and memory limits. Verify artifacts locally (SHA-256); for multi-file checkpoints use a documented canonical hash of the manifest. GGUF and safetensors can have different hashes and are not assumed numerically equivalent. Use a single host, avoid GPU/UMA contention from simultaneously resident competitor models, and establish separate lifecycle control before formal qualification. Set environment variable/repository variable STRATO_BENCH_CONFIG to the absolute path of the local manifest. Do not put credentials in the manifest or launch_config because the report publishes it.

Manifest example (placeholder hashes must be replaced with actual verified hashes; duplicate the object for each available engine):
```json
{
  "hardware": "AMD Ryzen AI Max+ 395; 128 GB; exact driver and power settings",
  "cache_policy": "warm repeated prompt; record each server's cache settings",
  "engines": [{
    "name": "ollama",
    "port": 11434,
    "model": "local-reviewed-model",
    "version": "exact installed version",
    "model_revision": "exact upstream revision",
    "weights_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
    "tokenizer_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
    "quantization": "exact quantization",
    "backend": "HIP",
    "device": "gfx1151",
    "launch_config": "exact options without secrets",
    "license": "verified SPDX identifier",
    "context": 4096
  }]
}
```
Names: ollama (native /api/generate, raw prompt), llama.cpp (native /completion), vllm and stratotensor (OpenAI-compatible /v1/completions). Usual ports are 11434, 8080, 8000 and a distinct configured StratoTensor port. No implicit network access or remote endpoints. Run locally:
```sh
python3 -m unittest discover -s benchmarks -p 'test_*.py' -v
python3 benchmarks/compare.py --config /absolute/path/config.json --prompts benchmarks/prompts.json --output benchmark-results/comparison.json
```

## Metrics and limitations
Raw prompt, greedy sampling request, fixed output cap, warm-up, repeated serial samples, TTFT at first visible content, end-to-end latency, p50/p95/p99, server-reported prompt/output token counts, approximate streaming decode rate and raw engine timings when supplied. Tokens may be buffered or include hidden tokens; client TTFT is not pure prefill. The stream estimate is not engine decode throughput. Prompt counts can differ due to caching or tokenization. Early stop, divergent output hashes and cache policy must be checked. Completed empty responses retain null TTFT, missing token counts remain null, summaries expose available sample counts, and Ollama newly evaluated prompt counts are distinguished from total prompt counts. An interrupted stream still fails. Hosted full CI also inspects the verified GGUF directory with the native Rust tool; this is not inference or weight validation. All reports remain exploratory and ranking-ineligible: the harness does not attest server configuration, model equivalence or output quality. Missing engines are explicit. No fake baseline values. Five samples are preliminary. Before RC, add long-context, cold/warm cache, concurrency, RAG quality, training, energy/peak memory and lifecycle-controlled tests plus confidence intervals, equivalence and provenance gates. Real StratoTensor comparisons are blocked until complete model inference exists.

The first request for each engine and prompt is stored separately. Its cache state is unknown. Use `--repetitions 100` for 100 subsequent requests per pair. p95 and p99 use nearest rank. At five samples both equal the maximum. Inspect TTFT and decode sample counts, declared metadata differences, output hashes, token counts and stop reasons before interpreting latency. Identical output hashes alone cannot establish quality.

Italiano · La prima richiesta resta separata e non certifica una partenza a freddo. Con cinque ripetizioni p95 e p99 coincidono col massimo. Controllare campioni validi, identità dei pesi, tokenizzazione, dispositivo, conteggi, motivo di arresto e impronte delle risposte prima di confrontare le latenze.

## Managed RAG

Run `python3 -B tests/test_rag.py` from the project root for the small [bilingual retrieval fixture](../docs/rag.md). In full CPU CI, managed_rag.py runs the native resident service on the verified GGUF with a temporary account. It checks opt-in, exact source hashes, hybrid retrieval, replacement and the Studio prompt builder. The managed-rag.json report compares the same question without excerpts and with two synthetic retention policies. The counter checks one expected number and a literal citation marker separately. Inspect the text for errors or contradictions. These three generations cannot establish answer quality or throughput.

### Comparing cache reuse across prompt groups

For the optional paired CPU experiment, run `bash benchmarks/hosted_cpu.sh --paired /path/to/previous/strato-decode --forks`. See [the worker protocol](../docs/verified-decoding.md). Enable external caching only when the preceding prompt in the same group has a reusable prefix. Reject cache counts exceeding that bound. The bound constrains the number of skipped positions. It cannot certify which data structure supplied those positions. Compare raw IDs and reuse counters before reporting ratios.

In [early.39 run 50288895911](https://github.com/desalvo/stratotensor/actions/runs/50288895911), the external disjoint control reused 144 positions in three of four repetitions despite distinct first IDs. Exclude its aggregate from comparisons. The document and nested cases had equal reuse counts across engines, respectively 1005 and 449 positions per repetition. The document case agreed on seven of eight responses. StratoTensor reported 36 for the south station where the source and llama.cpp said 28. Do not rank outputs of different quality as interchangeable.

### Comparing early.40

[Run 50293320655](https://github.com/desalvo/stratotensor/actions/runs/50293320655) used the earlier b55bd84 baseline (early.38). Do not attribute that comparison to early.39. The next comparison pins dd1240679d013b6429695fde0b6240b6c66e1e80 (early.39) and records both Git revisions alongside executable digests. Check base_commit and head_commit before interpreting previous-* fields. The --forks field trial measures two distinct contracts. Read the six numeric checks and the two free answers separately. The six returned fields are not generated tokens. Inspect free answers in full_text even when the expected keywords occur.

## Portable digit16 comparison

The ARM64 portable job runs `portable_cpu.py` against the decoder from
`5b03ef6` on the same host. Both processes keep the same pinned SmolLM2
model resident, use a 512-token context and two threads, and explicitly
select the portable scalar kernel. Each case warms both decoders and
alternates four measured pairs. The report retains individual wall times
for the pipe request, including prefill and generation, excluding model
loading, prompt tokenization and text decoding. Any input or output ID
difference invalidates the run. Ratios divide the baseline median by the
candidate median. Do not compare ratios across hosts or infer GPU speed.

The separate answer check permutes 20 records and changes the expected
count. It grants credit only for the correct number (optional final period)
and an EOS within 48 generated tokens. These two examples are diagnostics.
Parity can pass even when both answers are wrong.

## Qwen4 in a running Studio

Use an interactive terminal on the server or an existing trusted local port forward to Studio. Use a regular local account with benchmark access. No administrator privileges are required. The model and matching plugins must already be installed. The comparison loads each available profile in turn and can evict a resident worker. Run it outside active chat sessions.

```bash
python3 -IB benchmarks/studio_moe.py --user USER --target hip:gfx1151:0 --threads 8 > qwen4.json
```

Add `--otp` for MFA, `--port` for a different local port or `--suite` for the seven public tasks (up to 112 calls). The default is the mixed MoE task with Q4_K_M. The client talks only to 127.0.0.1, prompts for credentials, polls each benchmark by ID and signs out. It never enables plugins or downloads weights. Disabled RAG/MCP tasks are reported separately.

Each profile discards one warmup, then records three calls. The JSON includes catalog hashes, counters, placement, fixed-task output digests and median full-call throughput. Retrieval time is separate. A ratio above one means more tokens per second than full llama.cpp GPU on that task. A ratio requires matching output digests, stop reasons and token counts across both sets, stable placement within each, at least 64 generated tokens, measured repetition at most 25% and all applicable source checks. Report hardware, driver, RPM version and power conditions alongside the JSON. No automatic hardware qualification follows from a ratio. Exit 0 means at least one matched pair, 2 with JSON means no eligible pairs, and 1 means interrupted execution.

### Prova sul server

Usare un account locale ordinario e il comando sopra dalla copia del repository sul server o tramite un tunnel locale affidabile. Sostituire USER con il nome utente. Aggiungere `--otp` se è attiva la verifica in due passaggi. La password viene richiesta nel terminale. La prova può sostituire il modello residente. Eseguirla senza altre chat attive. Il profilo predefinito usa Qwen4 Q4_K_M e il compito MoE. Con `--suite` si eseguono fino a 112 chiamate senza attivare plugin o scaricare modelli.

Il rapporto confronta ggml diretto, auto-fit e cache esperti con llama.cpp sulla stessa GPU. Esclude il riscaldamento e conserva tre misure per caso. Il rapporto di velocità compare solo per testi, conteggi e terminazioni coincidenti con controlli di qualità superati. L’uscita 2 con JSON indica che nessuna coppia soddisfa i criteri. Annotare anche versione RPM, driver, hardware e condizioni di alimentazione.
