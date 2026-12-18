# Studio · portable CPU and service checks · 18 December 2026

[5b03ef6](https://github.com/desalvo/stratotensor/commit/5b03ef6c5757d0aae11a96ee3de93ecb48c68402) fixed the Darwin limit search, extended automatic backend checks and added service lifecycle coverage. The subsequent [acffb51 merge](https://github.com/desalvo/stratotensor/commit/acffb51f3ff3cbc6ab51046214f17757dd5ca7e4) changed only PDF publications and their metadata. All six PDF checksums matched.

[Portable run](https://github.com/desalvo/stratotensor/actions/runs/50329331794) used pinned SmolLM2-135M-Instruct Q4_K_M. The Linux x86_64 and ARM64 jobs passed. The Rocky 10.3 run used a read-only application tree and UID 10001 in Docker. All three CPU reports show input lengths of 5, 16 and 161 tokens and eight generated tokens for each probe. The longer case took a median 460.539 ms on x86_64, 445.339 ms on Rocky and 11371.971 ms on ARM64 including tokenization. Different machines, no paired speed claim. The Studio answer named Rome. No GPU runtime was available.

The Ubuntu x86_64 user manager installed and restarted a real service using a disposable account. The process changed. Anonymous denial, fresh login, persisted exact quote, missing quote, generation and refusal to overwrite the running installation all passed. This does not test a Proxmox container, reboot, linger or hardware passthrough. Linux CI artifacts 17240608068, 17239839153, 17241846325 and 17241277239 were verified against their digests.

[macOS 15](https://github.com/desalvo/stratotensor/actions/runs/50329331794/job/155252531640) passed the extracted Apple Silicon test including the limiter, anonymous denial, login, exact and absent quotes, generation and activity. The Apple Silicon artifact 17242280727 passed checksum, revision and Mach-O arm64 checks. The CPU scalar 161-token case took 20233.901 ms on this runner. The France and Italy smoke answers contained Paris and Rome on both Linux architectures and macOS. These checks cover two short answers only.

## Portable panel change after 5b03ef6

Decode each four-feature group into signed words once per row, retaining the existing eight-lane storage and the original order of floating point operations. Reuse the expanded codes for every prompt column. No changes to the AVX2, VNNI or device kernels. The original sixteen-lane scalar reader remains an independent numerical check in tests/packed_plan.cpp.

Local GCC 14.2 x86_64 tests compared 515 by 1024 synthetic projections across eight formats, five column counts and both activation precisions. Output bit-pattern hashes matched in all 80 configurations across four alternating runs. Packed plan tests, native worker smoke and 20 benchmark tests passed. No model speed claim from the microbenchmark. The next ARM64 job compares two resident decoders on one host. See benchmarks/README.md for the measurement and strict answer criteria.

## Italiano

Il servizio ha mantenuto account e fonte attiva dopo un riavvio reale su Ubuntu. Anche il test RAG su macOS 15 è riuscito. La prova in un container Proxmox con GPU e NPU fisiche resta aperta. La nuova ottimizzazione riguarda il calcolo portabile su CPU. La verifica delle risposte numeriche è distinta dalla parità fra i due decoder.

Local ASan and UBSan packed-plan checks passed with leak detection disabled. Bootstrap run 50329331990 had ten successful jobs while the separate macOS build was queued at the time of this update. The portable macOS run completed. The next push can supersede the outstanding Bootstrap job under the existing concurrency policy.


## Verified portable CPU revision · 18 December 2026

Runtime [dd325b1](https://github.com/desalvo/stratotensor/commit/dd325b16f7758f89be8f943a725a9f77d5f1bdd7). All six workflows passed. GitHub abandoned the first macOS build in the queue before any steps ran. The same run passed on attempt 2 after retrying the affected job and its dependents, with no source changes. The [dea7f42 PDF merge](https://github.com/desalvo/stratotensor/commit/dea7f42563dfa79d0d8e1e14d25828f75381b2fd) changed only nine files under docs/manuals/pdf. All six PDF hashes were verified. The older 5b03ef6 Bootstrap run was cancelled by concurrency after ten successful jobs while waiting for the separate macOS build.

[Bootstrap CI](https://github.com/desalvo/stratotensor/actions/runs/50331539014) · [Comparative performance](https://github.com/desalvo/stratotensor/actions/runs/50331538946) · [Documentation preview](https://github.com/desalvo/stratotensor/actions/runs/50331539059) · [Native package preview](https://github.com/desalvo/stratotensor/actions/runs/50331538977) · [Portable Studio trial](https://github.com/desalvo/stratotensor/actions/runs/50331539043) · [Repository signing preview](https://github.com/desalvo/stratotensor/actions/runs/50331539055)

Pinned SmolLM2-135M-Instruct Q4_K_M on a single hosted aarch64 CPU runner. Scalar digit16, two threads, 512-token context, identical inputs and output IDs. Four alternating pairs after warmup. Medians include pipe, prefill and eight generated tokens, excluding tokenization and model loading. These results describe three cases on this host. They are not throughput claims for GPUs, x86 SIMD or other models.

| Input | Prompt IDs | 5b03ef6 ms | dd325b1 ms | Time saved |
|---|---:|---:|---:|---:|
| Short | 5 | 1236.88 | 411.55 | 66.7% |
| Unicode | 16 | 2295.24 | 576.42 | 74.9% |
| Station list | 161 | 16383.16 | 3209.23 | 80.4% |

In two separate 222-token cases neither version reached EOS by the 48-token ceiling. Station 11 was assigned 51 instead of 28 and 60 instead of 43. Both versions scored 0/2. Keep the untruncated numeric criterion. Recheck with larger trained models and compare an explicitly authorized deterministic field reader independently. Never count direct reads as generated tokens.

Real-model Studio checks passed on Linux x86_64, ARM64, Rocky 10 and macOS 15. The Ubuntu systemd user restart and refusal to overwrite passed again. The combined Linux kit passed a local synthetic Q4 Studio smoke check. The delivered ARM64 decoder hash equals the candidate hash below. No physical GPU, NPU inference, CT passthrough, or release claim.

IT · Sullo stesso runner ARM64 i tre tempi mediani scendono del 66,7–80,4%. I due decoder generano gli stessi token, ma falliscono entrambi i quesiti numerici sulla stazione 11. Restano aperte la precisione delle risposte e la qualificazione degli acceleratori fisici.

### Retained paired data and artifact digests

```json
{
  "benchmark": {
    "machine": "aarch64",
    "commits": [
      "5b03ef6c5757d0aae11a96ee3de93ecb48c68402",
      "dd325b16f7758f89be8f943a725a9f77d5f1bdd7"
    ],
    "binaries": [
      "81262f56a72ca6260d66a38f75d8b33e63a37c7c9123957f05dbc092b9f00476",
      "1142cc4cf933013599f461a83d496d5bb82ee0f8d8768732858521201736a6a8"
    ],
    "model_sha256": "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d",
    "plan": "digit16",
    "kernel": "scalar",
    "threads": 2,
    "metric": "resident pipe wall time including prefill, excluding tokenizer and load",
    "cases": {
      "short": {
        "input_tokens": 5,
        "output_ids": [
          7268,
          30,
          198,
          198,
          504,
          3575,
          282,
          4649
        ],
        "baseline_ms": [
          1239.2799329999916,
          1236.3835539999995,
          1237.379863000001,
          1236.057223000003
        ],
        "candidate_ms": [
          411.5530690000071,
          411.4388360000021,
          412.33425500000465,
          411.5496379999968
        ],
        "median_ms": [
          1236.8817085000003,
          411.55135350000194
        ],
        "speedup": 3.00541280688558
      },
      "unicode": {
        "input_tokens": 16,
        "output_ids": [
          476,
          504,
          2240,
          282,
          7268,
          314,
          253,
          1379
        ],
        "baseline_ms": [
          2293.872350000001,
          2296.0000460000033,
          2297.222676000004,
          2294.4740009999978
        ],
        "candidate_ms": [
          576.368966000004,
          575.7288279999955,
          576.47260600001,
          576.6258149999999
        ],
        "median_ms": [
          2295.2370235000008,
          576.420786000007
        ],
        "speedup": 3.9818776131018514
      },
      "records": {
        "input_tokens": 161,
        "output_ids": [
          42716,
          216,
          33,
          33,
          553,
          216,
          34,
          38
        ],
        "baseline_ms": [
          16381.86474300001,
          16384.454575999996,
          16380.772306000012,
          16386.627642999996
        ],
        "candidate_ms": [
          3211.5876759999937,
          3216.368735000003,
          3199.942756000013,
          3206.882245999992
        ],
        "median_ms": [
          16383.159659500003,
          3209.234960999993
        ],
        "speedup": 5.105004731219504
      }
    },
    "answers": [
      {
        "expected": 28,
        "text": "Station 11 has 51 sensors.\n\nStation 12 has 52 sensors.\n\nStation 13 has 53 sensors.\n\nStation 14 has 54 sensors.",
        "eos": false,
        "prompt_tokens": 222,
        "generated_tokens": 48,
        "exact": false
      },
      {
        "expected": 43,
        "text": "Station 11 has 60 sensors.\n\nStation 12 has 43 sensors.\n\nStation 13 has 62 sensors.\n\nStation 14 has 63 sensors.",
        "eos": false,
        "prompt_tokens": 222,
        "generated_tokens": 48,
        "exact": false
      }
    ]
  },
  "artifacts": [
    {
      "id": 17242807598,
      "name": "portable-arm64",
      "sha256": "5543c735ac4e911032efde2afcddd71b391ea575c7300e6f0d31f2b0583431d4",
      "run": 50331539043
    },
    {
      "id": 17242731096,
      "name": "systemd-user",
      "sha256": "a08d7f0514768b4cf50010a29398b8423949cbf85ed0acedd85701c55b2270a5",
      "run": 50331539043
    },
    {
      "id": 17242303386,
      "name": "trial-ubuntu-24.04",
      "sha256": "38314e559da07e8ecd400249357c48ecc61a16eef6dc9ad00ec370199247370c",
      "run": 50331539043
    },
    {
      "id": 17242196512,
      "name": "trial-ubuntu-24.04-arm",
      "sha256": "94ab97b5060ec294726ae571a97b2ab293eaf0f91eab4f5359581565fd758771",
      "run": 50331539043
    },
    {
      "id": 17241084786,
      "name": "rocky-10",
      "sha256": "0db2c8422ca2247d1d067e8a25d2b896c63720f94f1eed1b7fe1b9a54423486d",
      "run": 50331539043
    },
    {
      "id": 17240399889,
      "name": "trial-macos-15",
      "sha256": "a0b4918a6d15dcf35cd24728c6809c60b13ba1aabc60d0095c833472e0b7f393",
      "run": 50331539043
    }
  ]
}
```
