# StratoTensor Studio · portable trial and LXC server

Use the archive for your platform. Check SHA256SUMS with `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux. Extract to a fresh folder and open a terminal in StratoTensor as an ordinary user. These experimental binaries are unsigned and not notarized. Keep system protections enabled. If execution is blocked, rebuild the COMMIT revision with the trial.yml workflow.

Install Python 3.11+, curl for downloads and, for Studio and its self-test, Node.js 20+ and a Python build with scrypt. Rocky 10 users can run `sudo dnf install python3 nodejs curl`. On Apple Silicon with Homebrew use `brew install python node`.

```sh
./Start.command --download --ask "What is the capital of Italy?"
./Start.command --self-test
./Start.command
```

The first command downloads the pinned SmolLM2-135M-Instruct Q4_K_M GGUF from Hugging Face. The runtime verifies SHA-256 on every load. Offline, supply the identical file with `--model /path/to/file.gguf` on each invocation. Expect limited accuracy. Use short English prompts within the 512-token context including output.

The self-test checks anonymous denial, login, exact and absent quotes and generation with disposable credentials and data. For normal use set a local **admin** password of 12 or more characters. Open http://127.0.0.1:8765/web/ and start a chat. To retrieve text, enable the RAG plugin and add and activate a plain text source. Press Ctrl+C to stop. Protect ~/.stratotensor-trial as private plaintext data. This cache and account store survive removal of the extracted kit.

On a remote host use `./Start.command --no-browser` and forward only through SSH with `ssh -N -L 127.0.0.1:8765:127.0.0.1:8765 user@host`. Open the same URL locally. Use `--port 8877` and match both tunnel ports if busy. CPU digit16 uses two threads by default and supports `--threads 1` through `--threads 8`. Training, cluster and automatic updates are outside this trial.

## Linux x86_64 LXC server

As an ordinary user with a persistent home, run `./server.sh test cpu` for the isolated check or `./server.sh run cpu` for the foreground server. Use `./server.sh install cpu` for a tested systemd user unit with /usr/bin/python3 and Node on the user manager PATH. Enable lingering with `sudo loginctl enable-linger "$USER"` only if unattended startup is intended. Inspect `systemctl --user status stratotensor-trial` and `journalctl --user -u stratotensor-trial`. Stop with `systemctl --user disable --now stratotensor-trial`. Files in ~/.local/opt/stratotensor-trial and ~/.config/systemd/user/stratotensor-trial.service are never automatically overwritten. Stop before switching modes as both share a port and store.

For experimental Strix Halo hybrid inference the host owns the driver. Grant the unprivileged user access to /dev/kfd and just the relevant DRM render node. Check gfx1151 via rocminfo and HIP ordinal 0. Provide ROCm SDK under /opt/rocm or ROCM_PATH, CMake 3.21+ and C and C++20 compilers. Use `./server.sh test hip`, `./server.sh run hip` or `./server.sh install hip`. Each builds the HIP decoder locally and checks projections. Test and install also verify Studio. Check hip-ggml-hybrid-reference, gfx1151, device weights and workspace in the receipt. GPU matrix projections use a 512 MiB payload budget. Other operations run on the CPU. HIP failure stops execution. Choose CPU explicitly for recovery. Physical performance remains unqualified.

## Proxmox and accelerator monitoring

Use an unprivileged systemd container. Check the host driver via lspci and the driver symlinks under /sys/class/drm/renderD*/device and /sys/class/accel/accel*/device. Create a dedicated group in the container, add the service user and note its container GID. Inspect free devN slots with `pct config CTID` and check `pct help set --verbose`. During a planned shutdown add only the required nodes through Resources → Add → Device Passthrough with the container GID and mode 0660. See the [complete pct example](LEGGIMI.md). HIP needs /dev/kfd and the appropriate render node. An optional NPU requires its own /dev/accel/accelN. Confirm id, device access and rocminfo in a fresh session. Keep host drivers and unprivileged isolation intact.

In Hardware the decoder plan identifies the selected backend. A one-second sampler measures worker CPU load per core and sums observed Linux DRM engine times. These can overlap or miss short jobs. A dash means unavailable. Zero indicates no measured increment. Last generation time includes prefill. The UI refreshes every 2.5 seconds. Use `python3 -IB tools/activity.py PID` to watch a separate process you own or `./Start.command --no-browser --observe-pid PID` to show separate totals to authenticated Studio users. XDNA needs compatible drivers, firmware and a separate NPU workload. This decoder does not dispatch NPU kernels. See [DRM counters](https://docs.kernel.org/accel/amdxdna/amdnpu.html) and [AMD Linux prerequisites](https://ryzenai.docs.amd.com/en/latest/linux.html).
