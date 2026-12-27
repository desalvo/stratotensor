# SPDX-License-Identifier: EUPL-1.2
"""Vendor pins and optional operator-managed GGUF sets for llama.cpp."""
import json
import os
from pathlib import Path
import re
import stat
import struct

# Hugging Face repository, GGUF files, SHA-256 and approximate bytes per file.
LARGE = {
    "Qwen3-1.7B-Q8_0": ("Qwen/Qwen3-1.7B-GGUF", [
        ("Qwen3-1.7B-Q8_0.gguf",
         "061b54daade076b5d3362dac252678d17da8c68f07560be70818cace6590cb1a", 1830000000),
    ]),
    "Qwen3-4B-Q4_K_M": ("Qwen/Qwen3-4B-GGUF", [
        ("Qwen3-4B-Q4_K_M.gguf",
         "7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5", 2500000000),
    ]),
    "Qwen3-4B-Q8_0": ("Qwen/Qwen3-4B-GGUF", [
        ("Qwen3-4B-Q8_0.gguf",
         "8c2f07f26af9747e41988551106f149b03eb9b5cb6df636027b6bf6278473300", 4280000000),
    ]),
    "Qwen3-8B-Q4_K_M": ("Qwen/Qwen3-8B-GGUF", [
        ("Qwen3-8B-Q4_K_M.gguf",
         "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785", 5030000000),
    ]),
    "Qwen3-8B-Q8_0": ("Qwen/Qwen3-8B-GGUF", [
        ("Qwen3-8B-Q8_0.gguf",
         "408b955510e196121c1c375201744783b5c9a43c7956d73fc78df54c66e883d6", 8710000000),
    ]),
    "Qwen3-14B-Q4_K_M": ("Qwen/Qwen3-14B-GGUF", [
        ("Qwen3-14B-Q4_K_M.gguf",
         "500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0", 9000000000),
    ]),
    "Qwen3-14B-Q8_0": ("Qwen/Qwen3-14B-GGUF", [
        ("Qwen3-14B-Q8_0.gguf",
         "a0dfe649137410b7d82f06a209240508e218f32f5b6fd81b69d6932160cfcd9d", 15700000000),
    ]),
    "Qwen3-32B-Q4_K_M": ("Qwen/Qwen3-32B-GGUF", [
        ("Qwen3-32B-Q4_K_M.gguf",
         "efd971561896866f0e910cce52761ca77b1b138090c7f15fe284676d57d1f689", 19800000000),
    ]),
    "Qwen3-32B-Q8_0": ("Qwen/Qwen3-32B-GGUF", [
        ("Qwen3-32B-Q8_0.gguf",
         "2c50eb8aad05047dbf24fa014eb621adf552e14176cabe0c5db4ef38c91e2169", 34800000000),
    ]),
    "Qwen4-35B-A3B-Q2_K": ("ggml-org/Qwen4-35B-A3B-GGUF", [
        ("Qwen4-35B-A3B-Q2_K-00001-of-00003.gguf",
         "6461af7b5ba3b888925e85cfbd15834705e30e69234c528963170b1ee051efd1", 10900000),
        ("Qwen4-35B-A3B-Q2_K-00002-of-00003.gguf",
         "71b83f6501e5356adffa7ae5c4dbb485018e2c47b9c1784b44d903cc31af174f", 23500000000),
        ("Qwen4-35B-A3B-Q2_K-00003-of-00003.gguf",
         "92caba995e51efe9f9ccca4752f14d4cf753d893e7ed57d5d171483f66a86f8f", 4390000000),
    ]),
    "Qwen4-35B-A3B-Q4_K_M": ("ggml-org/Qwen4-35B-A3B-GGUF", [
        ("Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf",
         "3541f3a49fa532033534566924d059f408365636fb0bb7e43743e3a1868e972c", 10900000),
        ("Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf",
         "5adee87dac6970b651dae0221d822f8ffbe99f3dbd49b9f654c750ae091a0634", 28000000000),
        ("Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf",
         "70d8ede707bb6c36bdd91c3d728b76378e61a991177cdcc7b65bee70dde5f5e7", 4900000000),
    ]),
    "Qwen4-35B-A3B-Q8_0": ("ggml-org/Qwen4-35B-A3B-GGUF", [
        ("Qwen4-35B-A3B-Q8_0-00001-of-00003.gguf",
         "b03df4acf9c15005f646f0fe5800e08f6612d8e91542037c5efec740752afe97", 10900000),
        ("Qwen4-35B-A3B-Q8_0-00002-of-00003.gguf",
         "3c4409015f3c39342f41797094ba5d0789c4001c8cf5ad0162292f9737146ff7", 42600000000),
        ("Qwen4-35B-A3B-Q8_0-00003-of-00003.gguf",
         "1711040e2f336c3772a028c25efd184327278ee07461ae4f2e913da883f15a8d", 6370000000),
    ]),
}


def _check(ok):
    if not ok:
        raise ValueError("invalid or unsupported local GGUF set")


def _unique(items):
    result = dict(items)
    _check(len(result) == len(items))
    return result


def local_catalog(path):
    """Load exact, preprovisioned pins. No URLs or caller-controlled directory names."""
    path = Path(path)
    _check(path.is_absolute())
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(fd)
        _check(stat.S_ISREG(info.st_mode) and info.st_uid in (0, os.geteuid())
               and not info.st_mode & 0o022 and info.st_size <= 256 * 1024)
        raw = stream.read(256 * 1024 + 1)
        _check(len(raw) == info.st_size)
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    _check(isinstance(data, dict) and 1 <= len(data) <= 16)
    result = {}
    for name, entries in data.items():
        _check(re.fullmatch(r"Local-[A-Za-z0-9][A-Za-z0-9._-]{0,62}", name)
               and isinstance(entries, list) and 1 <= len(entries) <= 64)
        parts = []
        for i, part in enumerate(entries, 1):
            _check(isinstance(part, dict) and set(part) == {"file", "bytes", "sha256"})
            file, digest, size = part["file"], part["sha256"], part["bytes"]
            _check(isinstance(file, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,191}\.gguf", file)
                   and isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
                   and type(size) is int and 24 <= size <= 256 * 1024**3)
            if len(entries) > 1:
                suffix = f"-{i:05}-of-{len(entries):05}.gguf"
                _check(file.endswith(suffix) and len(file) > len(suffix))
                if i > 1:
                    _check(file[:-len(suffix)] == parts[0][0][:-len(suffix)])
            parts.append((file, digest, size))
        _check(sum(p[2] for p in parts) <= 256 * 1024**3)
        result[name] = ("", parts)
    return result


# Names are disjoint from all downloadable, direct, native and draft profiles.
LOCAL = local_catalog(os.environ["STRATO_LOCAL_GGUF_CATALOG"]) if "STRATO_LOCAL_GGUF_CATALOG" in os.environ else {}
_check(LOCAL.keys().isdisjoint(LARGE))
LARGE.update(LOCAL)


def open_gguf(path):
    """Keep probes and hash workers from blocking on a substituted FIFO."""
    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
    return open(path, "rb", opener=opener)


ATTENTION_ARCHES = ("llama", "qwen2", "qwen3", "qwen3moe", "gpt-oss")
HEAD_ARRAYS = {arch + ".attention." + field for arch in ATTENTION_ARCHES
               for field in ("head_count", "head_count_kv")}


def _gguf_metadata(stream, size):
    """Read bounded GGUF v3 geometry. Skip tokenizer data without materializing the arrays."""
    limit = min(size, 64 * 1024**2)
    widths = {0:1, 1:1, 2:2, 3:2, 4:4, 5:4, 6:4, 7:1, 10:8, 11:8, 12:8}
    def read(n):
        _check(stream.tell() + n <= limit)
        raw = stream.read(n)
        _check(len(raw) == n)
        return raw
    def number(n):
        return int.from_bytes(read(n), "little")
    def skip(n):
        _check(stream.tell() + n <= limit)
        stream.seek(n, 1)

    magic, version, tensors, count = struct.unpack("<4sIQQ", read(24))
    _check(magic == b"GGUF" and version == 3 and tensors <= 1000000 and count <= 16384)
    fields = {}
    for _ in range(count):
        length = number(8)
        _check(1 <= length <= 256)
        key = read(length).decode("utf-8")
        _check(key not in fields and "\0" not in key)
        kind = number(4)
        fields[key] = None
        if kind in (0, 2, 4, 5, 10):
            fields[key] = int.from_bytes(read(widths[kind]), "little", signed=kind == 5)
        elif kind == 8:
            n = number(8)
            if key == "general.architecture":
                _check(0 < n <= 64)
                fields[key] = read(n).decode("ascii")
            else:
                skip(n)
        elif kind == 9:
            sub, n = number(4), number(8)
            _check(n <= 2_000_000 and (sub in widths or sub == 8))
            if key in HEAD_ARRAYS:
                _check(sub in (0, 2, 4, 5, 10) and 1 <= n <= 512)
                fields[key] = tuple(int.from_bytes(read(widths[sub]), "little", signed=sub == 5)
                                    for _ in range(n))
            elif sub == 8:
                for _ in range(n):
                    skip(number(8))
            else:
                skip(n * widths[sub])
        else:
            _check(kind in widths)
            skip(widths[kind])
    _check(stream.tell() + 32 * tensors <= size)
    return fields, tensors


CONTEXTS = (1024, 2048, 4096, 8192, 16384, 32768)
CACHES = ("f16", "q8_0")


def gguf_plan(paths, *, context=4096, cache="f16"):
    """Dimension a single KV cache for attention with fixed key and value widths.

    Weights use the complete file footprint including all mixed-quantization
    tensors. The pinned llama.cpp backend still validates the tensor directory.
    """
    plan = gguf_profiles(paths, minimum=context, maximum=context, cache=cache)
    plan.update(plan.pop("contextChoices")[0])
    del plan["contextMin"], plan["contextMax"]
    return plan


def gguf_profiles(paths, *, minimum, maximum, cache):
    """Read the whole set once. Size each supported window without rounding intermediate sizes."""
    _check(type(minimum) is int and type(maximum) is int and minimum in CONTEXTS
           and maximum in CONTEXTS and minimum <= maximum and cache in CACHES)
    _check(1 <= len(paths) <= 64)
    total = tensors = 0
    declared = None
    for i, path in enumerate(paths):
        with open_gguf(path) as stream:
            info = os.fstat(stream.fileno())
            _check(stat.S_ISREG(info.st_mode))
            fields, n = _gguf_metadata(stream, info.st_size)
        if i == 0:
            meta = fields
            arch = meta.get("general.architecture")
            _check(arch in ATTENTION_ARCHES)
            geometry = {arch + "." + key for key in (
                "block_count", "context_length", "embedding_length", "attention.head_count",
                "attention.head_count_kv", "attention.key_length", "attention.value_length",
                "expert_count", "expert_used_count")}
            geometry.add("general.architecture")
            declared = fields.get("split.tensors.count", n)
        else:
            # Secondary shards may omit the geometry but cannot contradict it.
            _check(all(key in meta and fields[key] == meta[key] for key in geometry.intersection(fields)))
        if len(paths) > 1:
            _check(fields.get("split.no") == i and fields.get("split.count") == len(paths)
                   and fields.get("split.tensors.count") == declared)
        else:
            _check(fields.get("split.no", 0) == 0 and fields.get("split.count", 1) == 1)
        tensors += n
        total += info.st_size
    _check(0 < tensors == declared <= 1_000_000 and total <= 256 * 1024**3)
    def positive(key, maximum, default=None):
        value = meta.get(arch + "." + key, default)
        _check(type(value) is int and 0 < value <= maximum)
        return value
    layers = positive("block_count", 512)
    def per_layer(key, default=None):
        counts = meta.get(arch + ".attention." + key, default)
        if type(counts) is int:
            counts = (counts,) * layers
        _check(isinstance(counts, tuple) and len(counts) == layers
               and all(0 < n <= 1024 for n in counts))
        return counts
    heads = per_layer("head_count")
    kv_heads = per_layer("head_count_kv", heads)
    width = positive("embedding_length", 262144)
    model_maximum = positive("context_length", 2**31)
    _check(all(h % kv == 0 for h, kv in zip(heads, kv_heads)) and model_maximum >= minimum)
    default = width // heads[0] if len(set(heads)) == 1 and width % heads[0] == 0 else None
    key = positive("attention.key_length", 4096, default)
    value = positive("attention.value_length", 4096, default)
    experts = meta.get(arch + ".expert_count", 0)
    _check(type(experts) is int and 0 <= experts <= 65536)
    active = positive("expert_used_count", experts) if experts else 0
    _check(arch not in ("qwen3moe", "gpt-oss") or experts > 0)
    # All contexts are multiples of the backend's 256-position padding.
    # Require complete Q8_0 blocks within each head. Each has 32 signed
    # bytes and one 16-bit scale, for both keys and values.
    stride = sum(kv_heads) * (key + value)
    if cache == "q8_0":
        _check(key % 32 == value % 32 == 0)
    choices = []
    for context in reversed(CONTEXTS):
        if not minimum <= context <= min(maximum, model_maximum):
            continue
        elements = context * stride
        kv_bytes = elements * 2 if cache == "f16" else elements // 32 * 34
        item = dict(context=context, kvMiB=(kv_bytes + 1048575) // 1048576)
        if cache != "f16":
            item.update(cache=cache, f16MiB=(elements * 2 + 1048575) // 1048576)
        choices.append(item)
    return dict(architecture=arch, parts=len(paths), weightsBytes=total, layers=layers,
                experts=experts, activeExperts=active, contextMin=minimum, contextMax=maximum,
                contextChoices=choices)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Inspect local GGUF metadata offline without loading weights.")
    parser.add_argument("--context", type=int, choices=CONTEXTS, default=4096)
    parser.add_argument("--min-context", type=int, choices=CONTEXTS,
                        help="report all supported profiles through --context in one metadata pass")
    parser.add_argument("--cache", choices=CACHES, default="f16")
    parser.add_argument("parts", nargs="+", type=Path, help="all parts, in numerical order")
    args = parser.parse_args()
    try:
        if args.min_context is None:
            plan = gguf_plan(args.parts, context=args.context, cache=args.cache)
        else:
            plan = gguf_profiles(args.parts, minimum=args.min_context, maximum=args.context, cache=args.cache)
        print(json.dumps(dict(plan, metadataOnly=True), sort_keys=True))
    except (ValueError, OSError):
        parser.error("unsupported or unreadable GGUF metadata")
