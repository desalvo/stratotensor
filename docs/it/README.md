# StratoTensor
Motore open source EUPL-1.2 per inferenza, RAG e training, prioritariamente Strix Halo. Raspberry Pi 5 e CM5 sono target ARM64 espliciti. Il bootstrap contiene un riferimento CPU scalare INT4, matvec, retrieval coseno e test; non implementa ancora LLM completi, GPU o training.
Compilazione: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build --config Release`, `ctest --test-dir build -C Release --output-on-failure`.
