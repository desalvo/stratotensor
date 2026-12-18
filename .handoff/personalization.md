# Personal context on a trained model · 18 December 2026

[Original selection](https://github.com/desalvo/stratotensor/actions/runs/50348224836) · [Restricted selection](https://github.com/desalvo/stratotensor/actions/runs/50349245587) · [Measurement script](../tests/personalization_panel.py)

Both runs loaded SmolLM2-135M-Instruct Q4_K_M with digest `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` on Ubuntu x86-64. The follow-up reused the verified native decoder from babf769, with the managed application and memory rules from c13e5b5. AVX2, digit16, two threads, 512-token context. One warmed model, one disposable account, four fictional name declarations and fresh messages without chat history. Each correction left one current note. Test order alternated between enabled-first and disabled-first. The same prompt asked for only the user's name.

| Expected | Tokens with memory | Off, ms | On, ms | Paired difference, ms | With memory |
| --- | ---: | ---: | ---: | ---: | --- |
| Mira | 53 | 367.658 | 504.218 | 136.560 | My name is Mira. |
| Ravi | 54 | 428.194 | 597.185 | 168.991 | My name is Ravi. |
| Clara | 53 | 379.716 | 510.521 | 130.805 | My name is Clara. |
| Hugo | 53 | 388.484 | 516.066 | 127.582 | My name is Hugo. |

All controls used 32 input tokens. With memory disabled, every reply invented the same unrelated name. With memory enabled, every reply mentioned the current name but included extra words. Both configurations scored **0/4** for a name alone with end-of-sequence, allowing a final period and ignoring case. The four-pair median increase was **133.683 ms**. Timings cover loopback HTTP, session and database operations, prompt processing and generation. Output lengths differ. This is a small end-to-end sample on a shared runner. It does not isolate retrieval time or establish latency bounds.

The earlier run gave 4/4 versus 0/4 mentions and a 130.367 ms median paired difference. It supplied a name even when the prompt requested only a different word. The model repeated the name. After restricting recognized introductions to direct requests, the same conflict supplied zero notes and the name disappeared. The model still missed the requested word and hit its 12-token limit. There is no output rewriting.

An unrelated geography question used zero notes. A general preference then triggered normal recall. An explicit one-turn bypass supplied none. A 508-token prompt with a four-token output budget fell back to the original input. Clearing memory restored the 32-token baseline. Names in prior turns, manually written free-form notes or documents are outside this filter. A larger bilingual panel and stronger models remain to be tested.

## Paired data for the restricted run

The following data comes from the disposable account. It contains only fictional prompts and generated replies.

```json
{
  "model_sha256": "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d",
  "runtime": {
    "backend": "cpu-ggml-packed-reference",
    "packed_kernel": "avx2",
    "plan": "digit16",
    "threads": 2,
    "context": 512
  },
  "pairs": [
    {
      "expected": "Mira",
      "off": {
        "text": "My name is Emily Wilson.",
        "eos": true,
        "input": 32,
        "generated": 7,
        "used": 0,
        "wall_ms": 367.658,
        "decoder_ms": 90.806,
        "exact": false,
        "mentions": false
      },
      "on": {
        "text": "My name is Mira.",
        "eos": true,
        "input": 53,
        "generated": 6,
        "used": 1,
        "wall_ms": 504.218,
        "decoder_ms": 126.527,
        "exact": false,
        "mentions": true
      }
    },
    {
      "expected": "Ravi",
      "on": {
        "text": "My name is Ravi.",
        "eos": true,
        "input": 54,
        "generated": 7,
        "used": 1,
        "wall_ms": 597.185,
        "decoder_ms": 201.848,
        "exact": false,
        "mentions": true
      },
      "off": {
        "text": "My name is Emily Wilson.",
        "eos": true,
        "input": 32,
        "generated": 7,
        "used": 0,
        "wall_ms": 428.194,
        "decoder_ms": 113.555,
        "exact": false,
        "mentions": false
      }
    },
    {
      "expected": "Clara",
      "off": {
        "text": "My name is Emily Wilson.",
        "eos": true,
        "input": 32,
        "generated": 7,
        "used": 0,
        "wall_ms": 379.716,
        "decoder_ms": 91.539,
        "exact": false,
        "mentions": false
      },
      "on": {
        "text": "My name is Clara.",
        "eos": true,
        "input": 53,
        "generated": 6,
        "used": 1,
        "wall_ms": 510.521,
        "decoder_ms": 127.602,
        "exact": false,
        "mentions": true
      }
    },
    {
      "expected": "Hugo",
      "on": {
        "text": "My name is Hugo.",
        "eos": true,
        "input": 53,
        "generated": 6,
        "used": 1,
        "wall_ms": 516.066,
        "decoder_ms": 128.723,
        "exact": false,
        "mentions": true
      },
      "off": {
        "text": "My name is Emily Wilson.",
        "eos": true,
        "input": 32,
        "generated": 7,
        "used": 0,
        "wall_ms": 388.484,
        "decoder_ms": 92.137,
        "exact": false,
        "mentions": false
      }
    }
  ],
  "median_paired_wall_delta_ms": 133.683,
  "conflict": {
    "text": "I'm sorry for any confusion, but as a helpful assistant",
    "eos": false,
    "input": 34,
    "generated": 12,
    "used": 0,
    "wall_ms": 505.245,
    "decoder_ms": 125.141,
    "exact": false
  },
  "unrelated": {
    "text": "The capital of Italy is Rome.",
    "eos": true,
    "input": 27,
    "generated": 8,
    "used": 0,
    "wall_ms": 466.489,
    "decoder_ms": 88.811
  },
  "bypass": {
    "text": "The tree is a tree.",
    "eos": true,
    "input": 28,
    "generated": 7,
    "used": 0,
    "wall_ms": 466.772,
    "decoder_ms": 83.57
  },
  "full_context": {
    "text": "The tree you are",
    "eos": false,
    "input": 508,
    "generated": 4,
    "used": 0,
    "wall_ms": 1863.11,
    "decoder_ms": 1426.33
  },
  "cleared": {
    "text": "My name is Emily Wilson.",
    "eos": true,
    "input": 32,
    "generated": 7,
    "used": 0,
    "wall_ms": 483.694,
    "decoder_ms": 92.603
  },
  "summary": {
    "off": {
      "exact": 0,
      "mentions": 0
    },
    "on": {
      "exact": 0,
      "mentions": 4
    }
  }
}
```
