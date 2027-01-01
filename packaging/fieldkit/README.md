# StratoTensor 0.1.0 RC21 · Rocky Linux 10 x86_64 benchmark kit

[Italiano](LEGGIMI.md)

## Installing RC21 after Early publication

On Rocky 10 x86_64, back up Studio first. For a first installation verify the [bootstrap RPM and key](../../rpm/README.md#dnf-firmato--signed-dnf--rocky-linux-10-x86_64). With stratotensor-early enabled, upgrade its configuration separately. Version 1-15 adds the benchmark package to the allowlist. If the repository file was customized, review the .rpmnew file and merge that entry while preserving all signature checks.

For Strix Halo with the ROCm 7.2 package repository configured, run the following in the test environment. DNF updates installed components and adds missing ones. The CPU-only pair is stratotensor-studio-server and stratotensor-rc21. CUDA hosts can use the three matching -cuda Studio plugins with the CUDA 13.1 repositories. The RC21 campaign measures CPU, HIP and local XDNA. It does not benchmark CUDA.

```bash
sudo dnf --refresh --best upgrade stratotensor-release-early
sudo dnf --refresh --best install stratotensor-studio-server stratotensor-rc21 \
  stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip \
  stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade
rpm -q stratotensor-release-early stratotensor-studio-server stratotensor-rc21
cmp /usr/libexec/stratotensor-{studio,rc21}/COMMIT
```

Check for 0.early.N.rc21 on Studio and its plugins and 0.rc21.N on the kit. Both COMMIT files must match the published revision. Plan a service restart after upgrades. Check the active FLM model before measuring.

## RC21 · Sustained tests on Strix Halo

Use the signed kit only after the Studio and kit COMMIT files agree. With Studio idle, keep the same weights, power limits and cooling. The sustained campaign uses eight host threads and 20 measurements per arm. Keep only qwen3-0.6b-FLM loaded in Lemonade. Allow extra time for the 35B comparison and independent verification passes. The timeout applies to each trial.

~~~bash
sudo stratotensor-rc21-bench --sustained > stratotensor-rc21-sustained.json
~~~

- GGML HIP compares cold prefill and scoped reuse at 256, 1,024 and 3,072 history tokens, including edits. The aligned path retains complete interior batches of 512. A 256-token history is a deliberate full recomputation control. The 35B worker requires an exact append and a complete recurrent snapshot within the available host budget, capped at 128 MiB. A failed restore clears state. Separate verification runs compare two cold replies, reuse and a scope change. The first differing decision is zero-based. Logit margins come only from the diagnostic replay. A separate replay uses a public test log of 48 varied observations.
- The 35B comparison alternates GGML and llama.cpp in ABBA order. It loads one model at a time with all 41 layers on HIP, identical input IDs, a 192-token budget and 512-token batches. Compare end-to-end time, exact decisions and p95. The harness times the first GGML token notification and the first llama.cpp SSE event carrying a token ID. It records internal prefill and decode times separately. These events can precede text display. A missing decision disqualifies the comparison.
- Native HIP tests widths 2, 4 and 8 against paired decode. Both profile and prompt order reverse on pass two. Inspect graph captures, capacity misses, direct launches and tail misses in orderEvidence. Width 4 also tests 160 entries versus 128 and a fixed loop for complete tiles. A guarded tail never reads padding. Incomplete graph coverage disqualifies that profile.
- FLM crosses separate and combined roles with and without /no_think. If the backend advertises grammar support, another arm requests a single digit. Check digit counts, class accuracy, invalid formats and request timings. Missing internal timestamps remain null. A tiny local word classifier supplies an independent control on this public fixture only.
- The scheduler compares chat alone, serial work, parallel work and a start after the first GPU token using ten unseen documents with both label mappings. Local intent stays authoritative. A classification conflict falls back to the CPU and disqualifies promotion. Compare correctPerSecond with servedPerSecond. A qualification needs the same known template, valid labels, client counters, overlap, a 5% median gain in both halves and at most 5% p95 regression. No settings are changed. Exit 2 means partial results. Treat exit 1 as a failure.

In the source tree, validate JSON with the separately checked Studio SHA. A failed report must remain available for diagnosis and is rejected as release evidence.

~~~bash
python3 -IB benchmarks/rc21_report.py --source "$(cat /usr/libexec/stratotensor-studio/COMMIT)" stratotensor-rc21-sustained.json
~~~

## RC21 · Prompt processing and NPU work

On gfx1151, `pairedPrefill` compares three fresh workers with paired decode and fused prompt processing. Only the middle worker sets `STRATO_HIP_PAIRED_PREFILL=1`. Its wave shares each input across matching gate and up weights over at most four positions. The down projection keeps eight positions per tile. Check the kernel counters, token IDs against the unfused baseline, unchanged placement and control drift within 10%. Both prompts must reach the first token at least 5% sooner than both controls, reduce wall time and keep decode throughput within 5% of each control or better. The default stays GGML HIP.

With `--diagnose`, read `digitExtraction` separately from the eight JSON trials. Each of two cases compares compact JSON with two ASCII digits in shelf and box order, using ABBA order and the same 16-token limit. The speed comparison needs eight correct replies on reused SSE connections. An invalid control prevents a speed claim even if all four two-digit replies pass. Compact intent classification can stop invalid output early. A valid digit still needs a complete receipt. After two GPU turns finish before any FLM content arrives, the adaptive profile may skip up to four additional helper requests within the shorter observed length. The history expires after 120 seconds. Diagnostic probes remain independent.

## RC21 · Existing controls

In Studio select **GPU answer + CPU message selection (local)** for Qwen3 4B or Qwen4 35B with eight threads and the compatible GGML HIP plugin. This option works without a Lemonade request. The CPU classifies the question and ranks at most five earlier user turns by shared words, reading up to 320 characters each. It returns positions only. The GPU answers the full conversation once. The existing NPU options remain separate.

In the complete run, inspect `pairedFFN` under native HIP. The baseline preserves the unfused RC17 path. Two fused controls surround the candidate. The new gfx1151 decoder loads each activation once for matching gate and up blocks, retaining separate double accumulators. The trial requires observed kernel calls, identical token IDs, stable placement and controls, at least 5% faster decode on both prompts, shorter total wall time and at most 5% first-token cost. Production defaults stay unchanged.

For independent jobs, `queue` compares the same two requests per device in serial order and through one FIFO per resident backend. It records three alternating pairs. A recommendation needs identical outputs, client activity, full overlap, at least 5% gain both including and excluding serial gaps and at most 10% extra GPU request time in every pair. A queue win describes batch completion only.

With `--diagnose`, `extraction` compares short and standard requests for two fixed shelf and box records in ABBA order. Check eight strict JSON results and actual first-content time on warm SSE connections. A malformed, incorrect or cold response prevents a latency claim. `serviceCpuUs` counts host CPU microseconds for the Lemonade cgroup. Missing counters stay null. Shared service CPU, device commands and overlapping requests cannot prove the identity of the GPU or NPU client.

## RC21 · One target generation and a four-turn conversation

Keep only qwen3-0.6b-FLM loaded locally on XDNA2. With Qwen3 4B and Qwen4 35B Q4_K_M installed and eight CPU threads available, run three short diagnostic trials. Installing the RC21 kit replaces the earlier RC11–RC18 test kits.

```bash
sudo stratotensor-rc21-bench --diagnose > stratotensor-rc21.json
```

The first trial compares time to first SSE content with 32, 16, 16 and 32 tokens. Each GPU model builds three real replies and gets the same fourth question in two GPU controls, two incremental probes and two context probes. Two further turns exercise the adaptive policy using only timing and acceptance history. The GPU generates once per trial. The controls supply no draft content. Require identical token IDs, output and stop reason. Compare totalMs with controlMs. The recommendation requires acceptance and over 2% savings against the faster control on both fixed probes, including verification and MoE repair. Inspect adaptive.rows, bypasses and ratio separately. A GPU-only bypass earns no NPU credit.

Read stages for preparation, request send, response headers, first content after headers and tail. These are client intervals. prefillMs is separate and may overlap them. It stays null unless the provider supplies a numeric duration for that completion. Keep transport and connection reuse with each observation.

The RC16 field run accepted one token per early MoE probe and took 24.7% longer than the GPU controls. RC21 starts the GPU immediately. Batch groups four cumulative FLM updates for the MoE model and two for the dense model. These are stream fragments. The GPU retokenizes the text and verifies each proposed token. Prefix uses one short fragment of the current answer. Both trials use ABBA order.

The backend probe uses a fixed synthetic message. It checks the ready NPU binding, local service identity and loopback listener. When verified it compares a buffered proxy request, two direct FLM requests and a final proxy request. Otherwise it reports an unavailable route or measures the proxy alone. Check parity, actual socket reuse and cached prompt tokens. Prefill comes from usage.prefill_duration_ttft in seconds converted to milliseconds, or timings.prompt_ms. Missing values stay null. Never add prefill to elapsed time.

Independent repeats the raw RC16 classifier. Hybrid checks two explicit tasks locally and two indirect requests using FLM with a CPU cross-check, in both execution orders. A pair includes one GPU answer and one prepared next prompt. Compare CPU preparation alone with the hybrid path. A corrected label is counted as a fallback and cannot qualify an NPU speedup. Standard GPU-only chat remains the reference. Client visibility distinguishes restricted access, a device without DRM fields and missing engine accounting. An open device, a running process and device activity alone cannot establish per-client work.

Check alignedAt, sourceAfter, anchorWidth, missedAnchors and halted. The worker first tries the full prefix, then a unique match on the last 3–12 GPU tokens. Each proposed token requires a GPU decision. The helper has at most 48 tokens. An early stop requires confirmation after any transfer. A null acceptanceRate means zero proposals.

Studio classifies intent locally and inserts the current question. The NPU returns one or two distinct earlier positions as digits, or 0 for none, within 12 tokens. Strict legacy JSON arrays remain valid. selectionFormat reports the shape without disclosing raw content. For the observatory case the expected earlier indices are 3 and 4. Index 2 is a cafeteria distractor. Read relevance and selectionIssue separately. A rejected selection cannot measure relevance. No prompts, answers, raw process identifiers or model output appear in the report.

Read activityEvidence and clientCounters alongside deviceWindow. Global GPU busy and XDNA progress are sampled at the endpoints and about every 100 ms. Missing intervals leave correlation unknown. Even with quiet controls, coincidentIntervals cannot prove ownership or simultaneous execution at the cycle level. Read performance separately. Save the JSON on exit 2.

## Repeat the seven accelerator trials

After the DNF upgrade, check the two COMMIT files, schedule a service restart and confirm that qwen3-0.6b-FLM is the only resident XDNA2 model. Use at least eight available CPU threads. Select the RC21 command explicitly.

```bash
sudo stratotensor-rc21-bench --accelerators-only > stratotensor-rc21-accelerators.json
```

With Qwen3 4B and Qwen4 35B Q4_K_M installed this runs seven trials. It omits the long standalone CPU, HIP and mixed CPU/GPU sweeps. The three-way trial still needs a short CPU request. For one model add `--model Qwen4-35B-A3B-Q4_K_M`. Omit `--accelerators-only` for the whole campaign.

Read `metrics.adaptive` in the draft row for the regular comparison, including the reasons for any bypass. The outer `bounded-probe` comparison asks FLM to disable thinking and limits each helper stream to 32 tokens, even if the adaptive baseline skipped the helper. Providers can ignore the template option. Both comparisons check the GPU answer and target IDs. No proposed tokens means the helper contribution is inconclusive. Keep the JSON on exit 2.

When launched via sudo with both service accounts present, a separate reader runs as lemonade. It reports aggregate engine time for lemond.service through a private socket. Inference still runs as stratostudio. A direct unprivileged launch uses only counters visible to the caller. Counter states are active, cycles, idle, missing or changed. GPU client cycles are activity evidence only. Host peaks, card busy readings and accelerator-wide command counts never establish process ownership.

## Standalone CI archive

This unsigned test RPM can coexist with Studio. It contains a command and private workers. It installs no services, drivers, ROCm runtime, model weights or repositories. Verify the archive origin and workflow revision. In an authorized lab, extract into an empty directory and check the files before installing the local RPM.

```bash
sha256sum --strict -c SHA256SUMS
sudo dnf install ./stratotensor-rc21-*.x86_64.rpm
```

## Run the campaign

```bash
sudo stratotensor-rc21-bench > stratotensor-rc21-full.json
```

The calling shell opens the output. Choose a fresh name to keep previous results. Progress goes to stderr. The launcher drops root to stratostudio or to nobody when that account is absent. Workers use private temporary directories. The account needs read access to model weights and permission to use accelerators.

Use an idle Strix Halo host with ROCm 7.2.4, AMD KFD and render nodes, XDNA2 and local Lemonade on 127.0.0.1 port 13305. Leave exactly one FLM model resident on the NPU. Single-response drafting needs qwen3-0.6b-FLM and eight available threads. The command sends only local inference and inspection requests. It does not fetch models, switch the resident NPU model or restart services.

The default Studio state is /var/lib/stratotensor-studio/.stratotensor-trial. Override it with an absolute `--state` path. Repeat `--model Qwen4-35B-A3B-Q4_K_M` to restrict the selection. The optional `--catalog /absolute/path/catalog.json` accepts pinned Local-* GGUF sets including compatible 70B and 120B models if they fit. Put each set in its weights-ID directory under the state folder. The report hashes local names.

Defaults are eight threads, a 40960 MiB GPU ceiling and a 7200 second deadline per trial. Adjust via `--threads`, `--budget-mib` and `--timeout`. CPU quotas, live memory headroom, Studio caps and reserves still apply. Allow at least 5.3 GiB of temporary space for native 4B and room for a snapshot plus working space on larger models. Use `--self-test` for offline synthetic CPU parity only.

## Read the results

| Trial | Evidence |
|---|---|
| cpu-kernel, gpu-kernel | Projection timings and parity on synthetic matrices, separate from token rates |
| cpu, gpu, cpu-gpu | Median decode rate, first-token delay where available, verified placement and matched-output comparisons |
| npu | Resident FLM wall rate and observable device activity |
| gpu-npu, cpu-gpu-npu | Independent serial and concurrent requests. A stagedOverParallel ratio above 1 means running the CPU request concurrently reduced the batch time |
| gpu-npu-draft | One answer. Compare draftWallTps and gpuWallTps, proposed and accepted counts |

Native dense trials cover Qwen3 4B, 8B, 14B and 32B Q4_K_M. Other GGUF sets use llama.cpp. Joint NPU trials require Qwen3-4B-Q4_K_M or Qwen4-35B-A3B-Q4_K_M. Warm-up precedes three measured repetitions, four per arm for drafting. Compare like workloads only. Optional sensor peaks describe the whole host. Missing service counters can leave NPU activity unconfirmed even with useful timings.

The stratotensor.fieldkit.v1 JSON includes commit, limits and results. Each row has kind, model, status, reason, metrics, seconds and hostPeaks. Exit codes are 0 for successful trials, 2 for partial results including skipped or inconclusive trials, 1 for failure and 130 for interruption during a trial. Keep partial reports. The kit never applies a tuning decision automatically.

The two bundled JSON files are hosted CPU checks. Remove only the kit with `sudo dnf --noautoremove remove stratotensor-rc21`.
