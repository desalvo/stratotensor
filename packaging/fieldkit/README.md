# StratoTensor 0.1.0 RC16 · Rocky Linux 10 x86_64 benchmark kit

[Italiano](LEGGIMI.md)

## Signed RC16 on the Early channel

On Rocky 10 x86_64, back up Studio first. For a first installation verify the [bootstrap RPM and key](../../rpm/README.md#dnf-firmato--signed-dnf--rocky-linux-10-x86_64). With stratotensor-early enabled, upgrade its configuration separately. Version 1-10 adds the benchmark package to the allowlist. If the repository file was customized, review the .rpmnew file and merge that entry while preserving all signature checks.

For Strix Halo with the ROCm 7.2 package repository configured, run the following in the test environment. DNF updates installed components and adds missing ones. The CPU-only pair is stratotensor-studio-server and stratotensor-rc16. CUDA hosts can use the three matching -cuda Studio plugins with the CUDA 13.1 repositories. The RC16 campaign measures CPU, HIP and local XDNA. It does not benchmark CUDA.

```bash
sudo dnf --refresh --best upgrade stratotensor-release-early
sudo dnf --refresh --best install stratotensor-studio-server stratotensor-rc16 \
  stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip \
  stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade
rpm -q stratotensor-release-early stratotensor-studio-server stratotensor-rc16
cmp /usr/libexec/stratotensor-{studio,rc16}/COMMIT
```

Check for 0.early.N.rc16 on Studio and its plugins and 0.rc16.N on the kit. Both COMMIT files must match the published revision. Plan a service restart after upgrades. Check the active FLM model before measuring.

## RC16 · One target generation and a four-turn conversation

Keep only qwen3-0.6b-FLM loaded locally on XDNA2. With Qwen3 4B and Qwen4 35B Q4_K_M installed and eight CPU threads available, run three short diagnostic trials. Installing the RC16 kit replaces the earlier RC11–RC15 test kits.

```bash
sudo stratotensor-rc16-bench --diagnose > stratotensor-rc16.json
```

The first trial compares time to first SSE content with 32, 16, 16 and 32 tokens. Each GPU model builds three real replies and gets the same fourth question in two GPU controls, two incremental probes and two context probes. Two further turns exercise the adaptive policy using only timing and acceptance history. The GPU generates once per trial. The controls supply no draft content. Require identical token IDs, output and stop reason. Compare totalMs with controlMs. The recommendation requires acceptance and over 2% savings against the faster control on both fixed probes, including verification and MoE repair. Inspect adaptive.rows, bypasses and ratio separately. A GPU-only bypass earns no NPU credit.

Read stages for preparation, request send, response headers, first content after headers and tail. These are client intervals. prefillMs is separate and may overlap them. It stays null unless the provider supplies a numeric duration for that completion. Keep transport and connection reuse with each observation.

The additional schedules run in ABBA order. Advance gives the helper up to 1.5 s to start and charges all lead time to totalMs. Prefix uses one short prefix from the running GPU generation on the private pipe. Every candidate still goes through GPU token verification. Neither experiment changes the live admission policy.

In independent the GPU answers the original request while FLM classifies a different benchmark question and the CPU prepares its next prompt from an allowlist. Each of the two questions runs both serially and concurrently. A pair means one answer and one preparation. Rates require four correct classifications and identical GPU decisions. A speedup additionally requires observed request overlap. Inspect client counters separately. This test cannot establish single-answer acceleration.

Check alignedAt, sourceAfter, anchorWidth, missedAnchors and halted. The worker first tries the full prefix, then a unique match on the last 3–12 GPU tokens. Each proposed token requires a GPU decision. The helper has at most 48 tokens. An early stop requires confirmation after any transfer. A null acceptanceRate means zero proposals.

Studio classifies intent locally and inserts the current question. The NPU returns one or two distinct earlier positions as digits, or 0 for none, within 12 tokens. Strict legacy JSON arrays remain valid. selectionFormat reports the shape without disclosing raw content. For the observatory case the expected earlier indices are 3 and 4. Index 2 is a cafeteria distractor. Read relevance and selectionIssue separately. A rejected selection cannot measure relevance. No prompts, answers, raw process identifiers or model output appear in the report.

Read activityEvidence and clientCounters alongside deviceWindow. Global GPU busy and XDNA progress are sampled at the endpoints and about every 100 ms. Missing intervals leave correlation unknown. Even with quiet controls, coincidentIntervals cannot prove ownership or simultaneous execution at the cycle level. Read performance separately. Save the JSON on exit 2.

## Repeat the seven accelerator trials

After the DNF upgrade, check the two COMMIT files, schedule a service restart and confirm that qwen3-0.6b-FLM is the only resident XDNA2 model. Use at least eight available CPU threads. Select the RC16 command explicitly.

```bash
sudo stratotensor-rc16-bench --accelerators-only > stratotensor-rc16.json
```

With Qwen3 4B and Qwen4 35B Q4_K_M installed this runs seven trials. It omits the long standalone CPU, HIP and mixed CPU/GPU sweeps. The three-way trial still needs a short CPU request. For one model add `--model Qwen4-35B-A3B-Q4_K_M`. Omit `--accelerators-only` for the whole campaign.

Read `metrics.adaptive` in the draft row for the regular comparison, including the reasons for any bypass. The outer `bounded-probe` comparison asks FLM to disable thinking and limits each helper stream to 32 tokens, even if the adaptive baseline skipped the helper. Providers can ignore the template option. Both comparisons check the GPU answer and target IDs. No proposed tokens means the helper contribution is inconclusive. Keep the JSON on exit 2.

When launched via sudo with both service accounts present, a separate reader runs as lemonade. It reports aggregate engine time for lemond.service through a private socket. Inference still runs as stratostudio. A direct unprivileged launch uses only counters visible to the caller. Counter states are active, cycles, idle, missing or changed. GPU client cycles are activity evidence only. Host peaks, card busy readings and accelerator-wide command counts never establish process ownership.

## Standalone CI archive

This unsigned test RPM can coexist with Studio. It contains a command and private workers. It installs no services, drivers, ROCm runtime, model weights or repositories. Verify the archive origin and workflow revision. In an authorized lab, extract into an empty directory and check the files before installing the local RPM.

```bash
sha256sum --strict -c SHA256SUMS
sudo dnf install ./stratotensor-rc16-*.x86_64.rpm
```

## Run the campaign

```bash
sudo stratotensor-rc16-bench > stratotensor-rc16.json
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

The two bundled JSON files are hosted CPU checks. Remove only the kit with `sudo dnf --noautoremove remove stratotensor-rc16`.
