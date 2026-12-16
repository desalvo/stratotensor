# StratoTensor
**Unified intelligence. Native performance.**

EUPL-1.2 open-source research engine for hardware-aware inference, RAG and training. Primary target: AMD Strix Halo (Ryzen AI Max+ 395 / gfx1151). Raspberry Pi 5 / CM5 and future generations are explicit ARM64 edge targets.

## Status
0.1.0 development: scalar CPU reference block INT4 matvec, exact normalized cosine index, CPU and Linux sysfs GPU/accelerator discovery, measured-cost scheduler with shared memory reservations, causal grouped-query attention, RMSNorm and bounded single-session KV decode. Detected GPU/NPU devices are not executable backends yet. No complete LLM, GPU acceleration, training or comparative speedup yet.

## Build
```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
./build/stratotensor info
./build/stratotensor bench
./build/strato-devices
```
For multi-config Windows generators use build/Release/stratotensor.exe. Requires CMake 3.20+ and a C++20 compiler; no external runtime dependencies.

[Italian documentation](docs/it/README.md) | [Architecture](docs/architecture.md) | [Roadmap](ROADMAP.md) | [Security](SECURITY.md) | [Licenses](compliance/licenses.md) | [SSDLC](compliance/ssdlc.md)

License: [EUPL-1.2](LICENSE). Hardware SDKs, models and third-party components retain their own licenses.
