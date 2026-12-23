# SPDX-License-Identifier: EUPL-1.2
"""Discover versioned, out-of-process GPU providers under the installation root."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHES = {"hip": ("gfx1151", "gfx1103"), "cuda": ("sm_86", "sm_89", "sm_120")}
TARGETS = {(api, arch) for api in ARCHES for arch in ARCHES[api]} | {("cuda", "sm_121")}


def qwen4_capable(folder):
    """Old direct workers do not report routed experts or guard recurrent state."""
    return _capabilities(folder, "qwen4MoE")


def draft_capable(folder, moe):
    # The worker must confirm these flags again when it opens the model.
    return _capabilities(folder, "textDraft", "draftReplay") if moe else _capabilities(folder, "textDraft")


def _capabilities(folder, *keys):
    if folder is None:
        return False
    marker = folder / "plugin.json"
    try:
        if marker.is_symlink() or not marker.is_file() or marker.stat().st_size > 2048:
            return False
        data = json.loads(marker.read_text())
        return isinstance(data, dict) and all(data.get(k) is True for k in keys)
    except (OSError, ValueError):
        return False


def discover(root=ROOT):
    """Manifests select a known protocol. They cannot supply paths or commands."""
    found = {}
    base = root / "plugins"
    if base.is_symlink():
        return found
    for api in ARCHES:
        for engine in ("native", "llamacpp", "ggml"):
            name = engine + "-" + api
            folder = base / name
            manifest = folder / "plugin.json"
            try:
                if folder.is_symlink() or manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 2048:
                    continue
                meta = json.loads(manifest.read_text())
                if (not isinstance(meta, dict) or meta.get("protocol") != 1 or meta.get("id") != name
                        or not isinstance(meta.get("architectures"), list)):
                    continue
                for arch in ARCHES[api]:
                    if arch not in meta["architectures"]:
                        continue
                    binary_dir = folder / arch if engine == "native" else folder
                    files = {"native": ("bench", "decoder"), "llamacpp": ("llama-server-" + api,),
                             "ggml": ("strato-ggml",)}[engine]
                    if not binary_dir.is_symlink() and all(
                            (binary_dir / f).is_file() and not (binary_dir / f).is_symlink()
                            and os.access(binary_dir / f, os.X_OK) for f in files):
                        found[(engine, api, arch)] = binary_dir
            except (OSError, ValueError):
                continue
    return found
