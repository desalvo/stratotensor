# Native hardware evidence / Prove su hardware nativo

## English

Use a trusted complete Git checkout on an isolated host, Python 3.11+, Git and a native C++20 compiler named `c++`. The collector uses a temporary archive of the exact requested HEAD. The running script must match that revision. Run as an unprivileged user in a clean environment with approved compilers. Never run candidate code from an untrusted branch. The collector does not install software or download weights.

Set `CANDIDATE` to the independently verified full 40-character SHA. The default checks Q4 scalar and available SIMD kernels. ARM64 requires NEON. Packed AVX2 covers five formats when supported. Each native benchmark checks numerical agreement internally. The collector also requires an absolute CPU error of at most 0.00001 on the fixed fixtures.

```sh
python3 -IB benchmarks/rc_hardware.py --commit "$CANDIDATE" > cpu.json
```

On Linux use a provisioned SDK and explicit device ordinal and payload budget. Choose `gfx1151` with hipcc, or `sm_86`, `sm_89` or `sm_120` with nvcc. The existing reserve and any lower operator cap still apply. The target must match the runtime architecture. Eleven physical synthetic projection cases test parity, transfer-inclusive timing and budget rejection. The following example additionally requires Cargo with offline dependencies and a reviewed, supported SmolLM GGUF under 1 GiB with an independently verified digest. Omit both model arguments to run projections alone.

```sh
python3 -IB benchmarks/rc_hardware.py --commit "$CANDIDATE" --target gfx1151 \
  --device 0 --budget-mib 512 --model "$LOCAL_GGUF" --sha256 "$EXPECTED_SHA256" > hip.json
```

With a model, two fixed prompts check the packed CPU reference, streamed tokens, cancellation, reuse and, for GPU targets, exact input, output and finish agreement. Device payload, per-request projection counts, first-token and subsequent decode durations come from native workers. These are short resident checks. They do not measure throughput distributions or certify thermal behavior, transparent fallback or deployment. Compare only reports for the same source, model digest, workload and recorded hardware conditions. Use authenticated storage and independently record the host, driver, runtime, power profile and operating conditions. JSON files are unsigned.

Exit 0 applies only to the requested checks. Inspect `scope` and `status` for every component. Missing model or unrequested devices remain skipped. Metal and Vulkan are unsupported by this collector. Exit 2 indicates unsupported target or invalid arguments. Exit 1 signals a failed check, missing tool or mismatched checkout. No report authorizes a release.

## Italiano

Usare un clone Git completo e fidato su una macchina isolata con Python da 3.11, Git e compilatore C++20 `c++`. Impostare `CANDIDATE` con lo SHA completo verificato. Il comando estrae HEAD in una directory temporanea, verifica la corrispondenza dello script e ricompila i programmi. Eseguire senza privilegi in un ambiente pulito. Nessuna installazione o acquisizione di pesi. La prova CPU usa i kernel Q4 attivi, richiede NEON su ARM64 e confronta cinque formati packed dove AVX2 è disponibile. Sui dati CPU fissi l’errore assoluto deve essere al massimo 0,00001 oltre ai controlli relativi in C++.

Su Linux predisporre hipcc per gfx1151 o nvcc per sm_86, sm_89 e sm_120. Specificare dispositivo e limite di memoria. Restano valide le riserve e gli eventuali limiti inferiori dell’operatore. Undici prove sintetiche su GPU fisica verificano proiezioni, tempi con trasferimenti e rifiuto di allocazioni eccessive. Aggiungere i due parametri del modello solo con Cargo predisposto offline e un GGUF SmolLM compatibile sotto 1 GiB con impronta verificata separatamente.

Due richieste fisse confrontano CPU e GPU, token, streaming, annullamento e riuso. I tempi riguardano il primo token e la decodifica successiva. Restano da verificare prestazioni ripetute, condizioni termiche, ripiego automatico e installazione reale. Registrare separatamente macchina, driver, profilo energetico e condizioni operative. Confrontare a parità di revisione, modello e carico. Proteggere i rapporti JSON privi di firma.

Il codice 0 vale solo per le prove richieste. Controllare i campi `scope` e `status`. Dispositivi o modello esclusi restano senza prova. Metal e Vulkan non sono supportati da questo programma. Il codice 2 segnala parametri errati o una destinazione non supportata e 1 una verifica fallita, un programma mancante o un checkout diverso. La qualificazione RC resta separata.
