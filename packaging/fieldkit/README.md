# StratoTensor 0.1.0 RC12 · Rocky Linux 10 x86_64 benchmark kit

[Italiano](LEGGIMI.md)

## Signed RC12 on the Early channel

On Rocky 10 x86_64, back up Studio first. For a first installation verify the [bootstrap RPM and key](../../rpm/README.md#dnf-firmato--signed-dnf--rocky-linux-10-x86_64). With stratotensor-early enabled, upgrade its configuration separately. Version 1-6 adds the benchmark package to the allowlist. If the repository file was customized, review the .rpmnew file and merge that entry while preserving all signature checks.

For Strix Halo with the ROCm 7.2 package repository configured, run the following in the test environment. DNF updates installed components and adds missing ones. The CPU-only pair is stratotensor-studio-server and stratotensor-rc12. CUDA hosts can use the three matching -cuda Studio plugins with the CUDA 13.1 repositories. The RC12 campaign measures CPU, HIP and local XDNA. It does not benchmark CUDA.

```bash
sudo dnf --refresh --best upgrade stratotensor-release-early
sudo dnf --refresh --best install stratotensor-studio-server stratotensor-rc12 \
  stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip \
  stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade
rpm -q stratotensor-release-early stratotensor-studio-server stratotensor-rc12
cmp /usr/libexec/stratotensor-{studio,rc12}/COMMIT
```

Check for 0.early.N.rc12 on Studio and its plugins and 0.rc12.N on the kit. Both COMMIT files must match the published revision. Plan a service restart after upgrades. Check the active FLM model before measuring.

## RC12 · Targeted follow-up to build 87

After the DNF upgrade, check the two COMMIT files, schedule a service restart and confirm that qwen3-0.6b-FLM is the only resident XDNA2 model. Use at least eight available CPU threads. The versioned RC11 kit can remain installed. Select the RC12 command explicitly.

```bash
sudo stratotensor-rc12-bench --accelerators-only > stratotensor-rc12.json
```

With Qwen3 4B and Qwen4 35B Q4_K_M installed this runs seven trials. It omits the long standalone CPU, HIP and mixed CPU/GPU sweeps. The three-way trial still needs a short CPU request. For one model add `--model Qwen4-35B-A3B-Q4_K_M`. Omit `--accelerators-only` for the whole campaign.

Read `metrics.adaptive` in the draft row for the regular comparison, including the reasons for any bypass. The outer `bounded-probe` comparison asks FLM to disable thinking and limits each helper stream to 32 tokens, even if the adaptive baseline skipped the helper. Providers can ignore the template option. Both comparisons check the GPU answer and target IDs. No proposed tokens means the helper contribution is inconclusive. Keep the JSON on exit 2.

When launched via sudo with both service accounts present, a separate reader runs as lemonade. It reports aggregate engine time for lemond.service through a private socket. Inference still runs as stratostudio. A direct unprivileged launch uses only counters visible to the caller. Counter states are active, cycles, idle, missing or changed. GPU client cycles are activity evidence only. Host peaks, card busy readings and accelerator-wide command counts never establish process ownership.

## Standalone CI archive

This unsigned test RPM can coexist with Studio. It contains a command and private workers. It installs no services, drivers, ROCm runtime, model weights or repositories. Verify the archive origin and workflow revision. In an authorized lab, extract into an empty directory and check the files before installing the local RPM.

```bash
sha256sum --strict -c SHA256SUMS
sudo dnf install ./stratotensor-rc12-*.x86_64.rpm
```

## Run the campaign

```bash
sudo stratotensor-rc12-bench > stratotensor-rc12.json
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

The two bundled JSON files are hosted CPU checks. Remove only the kit with `sudo dnf --noautoremove remove stratotensor-rc12`.
