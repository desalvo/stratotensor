# StratoTensor
Motore open source EUPL-1.2 per inferenza, RAG e training, prioritariamente Strix Halo. Raspberry Pi 5 e CM5 sono target ARM64 espliciti. Il bootstrap contiene un riferimento CPU scalare INT4, matvec, retrieval coseno e test; include un riferimento CPU residente per un insieme ristretto di modelli GGUF e un bridge locale Studio con streaming e stop cooperativo in qualifica. Non implementa ancora GPU o training.
Compilazione: `cmake -S . -B build -DCMAKE_BUILD_TYPE=Release`, `cmake --build build --config Release`, `ctest --test-dir build -C Release --output-on-failure`.

L’indice lessicale persistente supporta ora l’importazione locale di documenti PDF, DOCX, PPTX, ODT e ODP verificati dall’operatore, con SHA-256 del file originale e del testo estratto. Non supporta OCR o upload binario via browser. Il nuovo componente nativo RPM/DEB di inferenza è in attesa di verifica CI. [Manuali IT/EN](../manuals/README.md).
