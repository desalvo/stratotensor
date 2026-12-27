# SPDX-License-Identifier: EUPL-1.2
"""Read-only hardware pressure signals. No scanning other users' processes."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

MIB = 1024**2
MOE_RESERVE_MIB = 4096


def setting(key, default, low, high):
    raw = os.environ.get(key, str(default))
    if not re.fullmatch(r"[0-9]{1,7}", raw) or not low <= int(raw) <= high:
        raise ValueError(f"{key} must be {low}..{high} MiB")
    return int(raw)


MAX_MIB = 1048576


def unified(arch):
    # Supported APUs and GB10 share system memory. Unknown devices retain
    # the conservative host check, including older probe binaries.
    return arch not in ("sm_86", "sm_89", "sm_120")


def policy(state=None):
    operator = setting("STRATO_GPU_MAX_MIB", 0, 0, MAX_MIB)
    requested = 0
    if state is not None:
        try:
            raw = (state/"gpu-limit-mib").read_text(encoding="ascii").strip()
        except FileNotFoundError:
            pass
        else:
            if not re.fullmatch(r"[0-9]{1,7}", raw) or int(raw) > MAX_MIB:
                raise ValueError("invalid stored GPU limit")
            requested = int(raw)
    cap = min(operator,requested) if operator and requested else operator or requested
    return dict(reserveMiB=setting("STRATO_GPU_RESERVE_MIB", 256, 0, MAX_MIB),
                capMiB=cap, requestedMiB=requested, operatorMiB=operator)


def worker_policy(state=None, moe=False):
    config = policy(state)
    if moe:
        config["reserveMiB"] += MOE_RESERVE_MIB  # extra workspace allowance, not a KV estimate
    return config


def _gguf_base(state, moe, layout):
    sparse = moe or bool(layout and layout["experts"])
    config = worker_policy(state, sparse).copy()
    if layout and not sparse:
        config["reserveMiB"] += 1024  # dense worker scratch allowance
    return config


def gguf_policy(state, moe, layout):
    config = _gguf_base(state, moe, layout)
    if layout:
        config["reserveMiB"] += layout["kvMiB"]
    return config


def choose_gguf_policy(state, moe, layout, payload, host, *, free=None, total=None, shared=True, fit=None):
    """Select an opt-in context before hashing. Never switch device, cache type or offload mode."""
    if not layout or "contextChoices" not in layout:
        return gguf_policy(state, moe, layout)
    # All choices use one probe, one cap snapshot and the same weight payload.
    # Work in descending order. If even the floor fails, leave the final
    # rejection and diagnostics to the same checks as a fixed-size request.
    base = _gguf_base(state, moe, layout)
    choices = layout.pop("contextChoices")
    selected = choices[-1]
    partial = None
    for option in choices:
        reserve = base["reserveMiB"] + option["kvMiB"]
        if free is None or fit is not None:
            if host is None or payload + reserve * MIB > host:
                continue
        if free is None:
            selected = option
            break
        try:
            limit = budget(free, total, host, dict(base, reserveMiB=reserve), shared=shared)
        except ReserveExhausted:
            continue
        if fit is not None:
            limit = min(limit, fit.get("limit", limit))
            if limit > 0 and partial is None:
                partial = option
        if payload <= limit * MIB:
            selected = option
            break
    else:
        # Prefer full residency when feasible. Otherwise retain the longest
        # eligible context for the explicitly requested hybrid fitter.
        if partial is not None:
            selected = partial
    layout.update(selected)
    base["reserveMiB"] += selected["kvMiB"]
    return base


def number(path):
    try:
        raw = path.read_text().strip()
        return int(raw) if raw.isdigit() else None
    except (OSError, ValueError):
        return None


def available(proc=Path("/proc"), root=Path("/sys/fs/cgroup")):
    root = root.resolve()
    bounds = []
    try:
        raw = (proc / "meminfo").read_text()
        match = re.search(r"^MemAvailable:\s+(\d+) kB", raw, re.M)
        if match:
            bounds.append(int(match[1])*1024)
    except OSError:
        pass
    try:
        group = next(s[3:] for s in (proc/"self/cgroup").read_text().splitlines() if s.startswith("0::"))
        folder = (root/group.lstrip("/")).resolve()
        if not folder.is_relative_to(root) or not folder.is_dir():
            folder = root
    except (OSError, StopIteration):
        folder = root
    while True:
        # Do not plan through a visible throttle boundary. A finite limit
        # without an accompanying usage reading cannot establish headroom.
        limits = [n for n in (number(folder/"memory.max"), number(folder/"memory.high")) if n is not None]
        if limits:
            used = number(folder/"memory.current")
            bounds.append(0 if used is None else max(0, min(limits)-used))
        if folder == root:
            break
        folder = folder.parent
    return min(bounds) if bounds else None


class ReserveExhausted(ValueError):
    """Valid memory report, but the reserve leaves no usable MiB."""
    def __init__(self, room, config):
        super().__init__(f"GPU reserve exhausted ({room//MIB} MiB available)")
        self.config = config


def admission(payload, config, pool, limit, *, cache=False):
    """Describe the failing admission check, never the device or file path."""
    if not {"capMiB", "reserveMiB"} <= config.keys():
        return None
    return dict(pool=pool, weightsMiB=(payload + MIB - 1)//MIB,
                reserveMiB=config["reserveMiB"], budgetMiB=limit,
                capMiB=config["capMiB"] if pool != "host" else 0,
                cacheMinMiB=256 if cache else 0)


def budget(free, total, host, config, *, shared=True):
    if type(free) is not int or type(total) is not int or not 0 <= free <= total or total <= 0:
        raise ValueError("invalid GPU memory report")
    # UMA and device availability can cover the same bytes. Never add them.
    room = min(free, host) if shared and host is not None else free
    cap = min(config["capMiB"] or MAX_MIB, room//MIB - config["reserveMiB"])
    if cap < 1:
        raise ReserveExhausted(room, config)
    return cap


def probe(binary, ordinal, *, state=None, arch=None, moe=False):
    raw = subprocess.check_output([binary, str(ordinal), "--memory"], timeout=12, text=True)
    data = json.loads(raw)
    if not isinstance(data, dict) or type(data.get("device")) is not int or data["device"] != ordinal:
        raise ValueError("GPU memory probe mismatch")
    config = worker_policy(state, moe)
    host = available()
    free, total = data.get("free"), data.get("total")
    shared = unified(arch)
    limit = budget(free, total, host, config, shared=shared)
    return dict(**config, freeBytes=free, totalBytes=total, usedBeforeLoadBytes=total-free,
                hostAvailableBytes=host, budgetMiB=limit, unified=shared)


def clients(pids, proc):
    # Count shared DRM clients once. Never expose a PID or inspect unrelated tasks.
    values = {}
    for pid in pids:
        try:
            for entry in (proc/str(pid)/"fdinfo").iterdir():
                try:
                    with entry.open() as stream:
                        fields = dict(s.split(":", 1) for s in stream.read(16384).splitlines()
                                      if s.startswith("drm-") and ":" in s)
                except OSError:
                    continue
                pci = fields.get("drm-pdev", "").strip()
                cid = fields.get("drm-client-id", "").strip()
                if not pci or not cid.isdigit() or fields.get("drm-driver", "").strip() != "amdgpu":
                    continue
                for pool in ("vram", "gtt"):
                    raw = fields.get("drm-memory-"+pool, "").strip()
                    m = re.fullmatch(r"(\d+) (KiB|MiB|B)", raw)
                    if m:
                        key = (pci, cid, pool)
                        size = int(m[1])*{"B":1, "KiB":1024, "MiB":MIB}[m[2]]
                        values[key] = max(values.get(key, 0), size)
        except OSError:
            return None
    return values


def cards(pids=(), drm=Path("/sys/class/drm"), proc=Path("/proc")):
    own = clients(pids, proc)
    rows = []
    for path in sorted(drm.glob("renderD[0-9]*"))[:16]:
        dev = path/"device"
        if not (dev/"mem_info_vram_used").exists() and not (dev/"gpu_busy_percent").exists():
            continue
        pci = dev.resolve().name
        row = dict(node=path.name, busy=number(dev/"gpu_busy_percent"))
        for pool in ("vram", "gtt"):
            used = number(dev/f"mem_info_{pool}_used")
            row[pool+"Used"] = used
            row[pool+"Total"] = number(dev/f"mem_info_{pool}_total")
            local = [size for (bus, _, kind), size in (own or {}).items() if bus == pci and kind == pool]
            # Includes kernel, display and non-worker allocations. Missing != zero.
            row[pool+"OutsideWorkers"] = (max(0, used-sum(local))
                if used is not None and (local or not pids) else None)
        rows.append(row)
    return rows


class Adaptive:
    """Reconsider the startup GPU winner between default-model requests."""
    def __init__(self):
        self.until = 0

    def prefer_cpu(self, rows, host, reserve, now=None):
        now = time.monotonic() if now is None else now
        busy = rows[0]["busy"] if len(rows) == 1 else None
        if (host is not None and host <= reserve*MIB) or (busy is not None and 90 <= busy <= 100):
            self.until = now + 15
        elif now >= self.until and busy is not None and 70 <= busy <= 100 and self.until:
            self.until = now + 5
        elif now >= self.until:
            self.until = 0
        return now < self.until
