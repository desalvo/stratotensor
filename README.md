<p align="center"><img src="apps/web/assets/mark.svg" width="104" height="104" alt="StratoTensor"></p>

# StratoTensor

**English** · [Italiano](docs/it/README.md) · [User guide](docs/manuals/pdf/StratoTensor-0.1.0-user-guide.en.pdf) · [Administrator guide](docs/manuals/pdf/StratoTensor-0.1.0-admin-guide.en.pdf) · [Brochure](docs/manuals/pdf/StratoTensor-0.1.0-brochure.en.pdf) · [Architecture handbook](docs/manuals/pdf/StratoTensor-0.1.0-architecture.en.pdf)

StratoTensor runs a language model on your own computer or server. You can ask a question in the browser, check the passages used to answer it and keep your working documents and conversations under your own account. The same server can be operated from a terminal. The project is distributed under the [EUPL 1.2](LICENSE).

The **0.1.0 preview** is designed for local evaluation. The portable edition keeps one chat model in memory and serves one generation at a time. In a separate [CPU experiment](docs/cpu-training.md), you can teach a small Transformer to predict the next character or byte of your own text. Watch its error on held-out text, try a completion and compare retraining all weights with adapting a frozen checkpoint. The experiment leaves the chat model unchanged.

When a number matters, you can check the original document directly. In Chat, enter a literal phrase such as `Station 11 has {value} sensors`. With RAG enabled, Studio returns the number and its location only if the active documents contain exactly one match. This operation uses no model tokens.

An external client can [chat through POST /api/chat](docs/ollama.md) using the Ollama text format, with a single response or streamed output.

## Try a conversation

Extract the [portable kit](packaging/trial/README.md) for your operating system into a new directory. From its `StratoTensor` folder, with Python 3.11+, Node.js 20+ and curl installed, run the following commands as a regular user.

```sh
./Start.command --download --ask "What is the capital of Italy?"
./Start.command --self-test
./Start.command
```

The first command downloads and verifies a pinned SmolLM2-135M-Instruct Q4_K_M model. The second runs a test with disposable data. The last starts Studio at [127.0.0.1:8765](http://127.0.0.1:8765/web/). Set the initial `admin` password, sign in and open **Chat**. On a remote Linux host use an SSH tunnel as described in the [server guide](packaging/trial/README.md#linux-server--automatic-selection). Keep the service on loopback. Before upgrading an existing store, make an [encrypted backup](docs/recovery.md).

## How a question becomes an answer

Suppose you want to check how long your lab keeps backups. Enable RAG under **Plugins**, import the retention policy in **Knowledge**, then activate it in **Chat**. Search for “retention”, inspect the passage and include it with your question. The [retrieval service](docs/rag.md) searches the documents available to your account. You decide which excerpts enter the prompt. A reference such as [S1] identifies a supplied passage. Check its wording against the answer, particularly for dates and quantities.

The server checks your session and builds the conversation for the local model. Rust tools read the supported GGUF tensors and tokenize the input. The resident C++ decoder processes the prompt, keeps attention keys and values in memory and generates the reply one token at a time. Studio displays the text as it arrives. Completed turns are saved to your account. [Workspaces](docs/workspaces.md) explains how to export a conversation or share a read-only copy.

**Personal memory** starts off. Under **Chat → Personal memory → Manage memory**, choose saved notes only or opt into adaptive mode. Try “I prefer brief answers”, wait for a completed reply and start a new conversation. Studio can now supply that preference to the model. You can edit or forget a note, pause memory for one chat, or clear everything. [Memory and privacy](docs/personal-memory.md) explains what is learned, how notes are selected and why a model might repeat details in a shared answer.

## Performance in context

Short answers and long prompts stress different parts of the runtime. In a [paired CPU comparison](.handoff/early.40.md) on an Intel Xeon 6975P-C, StratoTensor decoded faster on short inputs. With 192 input tokens, llama.cpp delivered the first token sooner.

| Median on the same host | StratoTensor early.40 | llama.cpp |
|---|---:|---:|
| Short-answer decode, tokens/s ↑ | 205.12 | 136.87 |
| Time to first token after 192 input tokens, ms ↓ | 296.09 | 262.80 |
| Group of eight questions about one document, ms ↓ | 710.21 | 818.27 |

Both used SmolLM2-135M-Instruct Q4_K_M, two CPU threads and a 256-token context. Measurements exclude model loading, retrieval and tokenization. StratoTensor used a pipe and llama.cpp used loopback HTTP. Four of six short outputs matched exactly. For those four, the median paired decode ratio was **1.47×**. All eight document outputs matched. These results cover a specific model and machine. There is no comparable result here for Ollama or vLLM.

A [separate ARM64 experiment](.handoff/portable.md) compared two StratoTensor builds on one runner with the same model, two threads, the scalar digit16 plan and a 512-token context. Each median covers prompt processing and eight generated tokens across four alternating warm pairs, excluding model load and tokenization.

| Input | Previous build `5b03ef6` | Optimized build `dd325b1` |
|---|---:|---:|
| 5 tokens | 1,236.88 ms | 411.55 ms |
| 16 tokens, multilingual | 2,295.24 ms | 576.42 ms |
| 161 tokens, station list | 16,383.16 ms | 3,209.23 ms |

The output token IDs matched on all three inputs. **Both builds answered zero of two separate numerical questions correctly.** The [measurement protocol](benchmarks/README.md) separates speed, output parity and answer quality. These historical timings exclude the personal memory lookup.

### What personalization changes

In [four paired requests](.handoff/personalization.md), SmolLM2 mentioned the correct fictional name four times with personal memory enabled and never with it paused. It added extra words every time, so none of the replies met the exact format. The median increase was 134 ms per request, including changes in input length, generation and storage. This small sample does not predict general chat latency.

### Training a short sequence

A [small CPU experiment](.handoff/cpu-training.md) trained a 1,464-parameter character model on `abac ` and then switched to `acab `. After the same 60 adaptation steps, full training reduced held-out loss from 3.105 to 0.067. LoRA updated 130 parameters and reached 0.311. With a frozen 4-bit base it reached 0.479 from 3.156. Lower loss means better next-character predictions on this sample. The adapters changed fewer weights, while full training made the most accurate predictions. These figures describe a repeated pattern in a 16-token context. They cannot predict performance on a conversational model.

## Hardware and operating systems

| Environment | What you can run |
|---|---|
| Linux x86-64 and ARM64 | Portable CPU inference and Studio tested on Ubuntu 24.04. A Rocky Linux 10.3 container also passed the CPU trial. DEB and RPM packages are available as previews. |
| macOS 15 on Apple Silicon | Portable CPU chat and retrieval have been exercised on an ARM64 runner. Metal acceleration remains unqualified. |
| Windows x64 | The native core and Rust model parser are tested in CI. The portable Studio kit targets Linux and macOS. |
| AMD Ryzen AI Max+ 395 with Radeon 8060S | The EL10 ggml HIP plugin ran Qwen3-4B on gfx1151. The optional Lemonade plugin connects to FastFlowLM on XDNA2. In [one paired trial](docs/benchmarks-gfx1151.md#strix-halo-paired-requests) two independent requests finished in 2.854 s in parallel versus 4.511 s in series. Individual calls slowed down. Per-engine time was unavailable. |
| AMD Ryzen 9 7940HS with Radeon 780M | Linux detects gfx1103 and can test experimental HIP projections. The Strix Halo measurements apply only to the 395. |
| NVIDIA DGX Spark | The Linux ARM64 launcher recognizes GB10 and can test CUDA projections. Physical execution still needs verification. |
| Raspberry Pi 5 / CM5 and Proxmox LXC | ARM64 CPU and Linux containers are starting points. Board-specific performance and accelerator passthrough in unprivileged containers still need measurements. |

On Linux, `./server.sh detect` reports visible devices. Automatic selection checks the available toolchain, numerical agreement and real generation times. A GPU must save more than 5% across the probe medians to be selected automatically. The CPU remains available if a candidate fails. See [accelerator setup](packaging/trial/README.md#proxmox-and-accelerator-monitoring).

## Build the native core

With CMake 3.20+, a C compiler and a C++20 compiler, run the following from the source checkout.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
```

The [architecture](docs/architecture.md) describes the runtime. The [native service](docs/native-server.md), [account setup](docs/accounts.md) and [distribution guide](docs/distribution.md) cover server installations. Review the [security guidance](docs/SECURITY.md) and [component licenses](compliance/licenses.md) before deployment. Model weights and external SDKs have their own licenses.
