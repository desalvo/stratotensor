# StratoTensor Studio · portable trial and LXC server

Use the archive for your platform. Check SHA256SUMS with `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux. Extract to a fresh folder and open a terminal in StratoTensor as an ordinary user. These experimental binaries are unsigned and not notarized. Keep system protections enabled. If execution is blocked, rebuild the COMMIT revision with the trial.yml workflow.

Install Python 3.11+, curl for downloads and, for Studio and its self-test, Node.js 20+ and a Python build with scrypt. Rocky 10 users can run `sudo dnf install python3 nodejs curl`. On Apple Silicon with Homebrew use `brew install python node`.

```sh
./Start.command --download --ask "What is the capital of Italy?"
./Start.command --self-test
./Start.command
```

The first command downloads the pinned SmolLM2-135M-Instruct Q4_K_M GGUF from Hugging Face. The runtime verifies SHA-256 on every load. Offline, supply the identical file with `--model /path/to/file.gguf` on each invocation. Expect limited accuracy. Use short English prompts within the 2,048-token context including output. The separate ARM64 decoder comparison uses 512 tokens.

The self-test checks anonymous denial, login, exact and absent quotes and generation with disposable credentials and data. For normal use set a local **admin** password of 12 or more characters. Open http://127.0.0.1:8765/web/ and start a chat. To retrieve text, enable the RAG plugin and add and activate a plain text source. Press Ctrl+C to stop. Protect ~/.stratotensor-trial as private plaintext data. This cache and account store survive removal of the extracted kit.

On a remote host use `./Start.command --no-browser` and forward only through SSH with `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@host`. Open the same URL locally. Use `--port 8877` and match both tunnel ports if busy. CPU digit16 starts with up to two threads. Use `--help` to see which `--threads` counts fit the process and container limits. An administrator can enable the small CPU training module in Plugins. In Training, choose Use example and Start CPU training. Open Jobs for results and checkpoint downloads. The chat model stays unchanged. Large-model training, cluster operation and automatic updates are outside this trial.

## Linux server · automatic selection

The universal tarball holds both Linux x86_64 and aarch64 executables. Use a regular account with a persistent home. Run `./server.sh detect` for discovery, `./server.sh test` for a disposable self-test and `./server.sh run` to start the foreground server. Use `./server.sh install` for a systemd user unit with /usr/bin/python3 and Node 20+ on the manager PATH. Enable unattended startup only if desired using `sudo loginctl enable-linger "$USER"`. Inspect `systemctl --user status stratotensor-trial` and `journalctl --user -u stratotensor-trial`. Stop with `systemctl --user disable --now stratotensor-trial`. Files in ~/.local/opt/stratotensor-trial and ~/.config/systemd/user/stratotensor-trial.service are never automatically overwritten. Stop before switching modes.

Auto probes Strix Halo gfx1151 and Phoenix gfx1103 (Ryzen 9 7940HS with Radeon 780M) on x86_64 and GB10 compute capability 12.1 on ARM64 DGX Spark. AMD requires /dev/kfd, a render node, rocminfo and compatible ROCm SDK under /opt/rocm or ROCM_PATH. NVIDIA requires nvidia-smi and CUDA Toolkit 13 with nvcc under /usr/local/cuda or CUDA_HOME. Install g++ with C++20 support for either. Make custom paths available to systemd too. SDKs are external. Neither architecture identification nor GPU visibility proves stack support.

For matching devices the launcher locally compiles and caches the GPU projector and decoder per commit and architecture. It checks eleven projection formats, then compares every input and output token ID with the CPU on short English text, accented multilingual text and a longer ChatML question about 14 records. Each case runs once for warmup and three more times. Auto requires a reduction of more than 5% in the sum of the three median elapsed times, including tokenization. These fixed cases check repeatability and parity. They do not measure general answer quality. A failed GPU probe is reported. CPU remains available in auto mode. Explicit `./server.sh test hip` or `./server.sh test cuda` requires a passing GPU even when slower. Settings → Server · GPU memory uses free VRAM or unified memory with host and container limits. Zero selects automatic sizing. STRATO_GPU_RESERVE_MIB defaults to 256 MiB and a positive STRATO_GPU_MAX_MIB sets an operator ceiling. Hybrid projection counts include only synchronized and numerically checked results. No physical GPU qualification yet.

### Reading the test report

Run `./server.sh test > trial.json` before starting the service. In `backend_probe`, compare `cpu.median_ms` and the per-device medians. A candidate may pass all checks and still be slower. For a rejection, `stage` identifies build, projections or generation. Check the terminal diagnostics for the cause. The probe counts completed GPU projections including warmup. The top-level `gpu_projections` counts only the final Studio answer. The CPU panel also runs during a CPU-only self-test. Ordinary CPU startup skips it. The fixed prompts use no account data. Check hardware details before sharing the file.

The `native` section records the CPU architecture and SHA-256 digests of the four bundled executables. If a previously qualified GPU fails to load at startup, Auto records it in `backend_probe.failed_load` and sets `selected` to `cpu`. An explicit GPU choice still fails.

The `direct_lookup` section checks Station 11 in four separate documents of 20 stations each. In each pair Station 11 appears first at position 11 and then at position 2. Activating one document at a time must return 28 and 43 in `results`, then 43 and 28 in `crossover`, with the exact source digest and Unicode offsets. Activating both documents in either pair must return an ambiguous result. Deactivating them must return no match. These reads generate zero tokens. The separate ARM64 comparison scores free answers with the same two counts in both list orders. A correct answer requires only the number, optionally a final period, and end of sequence within 48 tokens.

On Linux, `./server.sh detect` reports read/write permission on KFD and any render node, plus compiler availability in `access`. These checks cannot verify that a render node belongs to the right GPU. Inspect the mapping below. No SDK installation or model download occurs during discovery.

## Proxmox and accelerator monitoring

Use an unprivileged systemd container. Check the host driver via lspci and the driver symlinks under /sys/class/drm/renderD*/device and /sys/class/accel/accel*/device. For shared access use the render group in the container, add the authorized service users and note its container GID. Inspect free devN slots with `pct config CTID` and check `pct help set --verbose`. During a planned shutdown add only the required nodes through Resources → Add → Device Passthrough with the container GID and mode 0660. See the [complete pct example](LEGGIMI.md). HIP needs /dev/kfd and the appropriate render node. An optional NPU requires its own /dev/accel/accelN. Confirm id, device access and rocminfo in a fresh session. Keep host drivers and unprivileged isolation intact.

In Hardware the decoder plan identifies the selected backend. A one-second sampler measures worker CPU load per core and sums observed Linux DRM engine times. These can overlap or miss short jobs. A dash means unavailable. Zero indicates no measured increment. Last generation time includes prefill. The UI refreshes every 2.5 seconds. Use `python3 -IB tools/activity.py PID` to watch a separate process you own or `./Start.command --no-browser --observe-pid PID` to show separate totals to authenticated Studio users. XDNA needs compatible drivers, firmware and a separate NPU workload. This decoder does not dispatch NPU kernels. See [DRM counters](https://docs.kernel.org/accel/amdxdna/amdnpu.html) and [AMD Linux prerequisites](https://ryzenai.docs.amd.com/en/latest/linux.html).

CI packs identical inputs twice and verifies the archive before extraction. Normalizing metadata tests repeatable packing. Independent compiler reproducibility requires separate checks.
