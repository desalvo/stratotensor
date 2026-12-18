# SPDX-License-Identifier: EUPL-1.2
"""Install public single-file GGUFs only after LFS and runtime verification."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

from reference_service import BadRequest, Unavailable, MAX_MODEL_BYTES, pack_messages


def installed(state):
    for folder in sorted(state.glob("hf-*")):
        if not re.fullmatch("hf-[a-f0-9]{64}", folder.name):
            continue
        try:
            meta = json.loads((folder / "manifest.json").read_text())
            if (folder / "model.gguf").is_file() and meta["sha256"] == folder.name[3:]:
                yield meta
        except (OSError, ValueError, TypeError, KeyError):
            continue


def install(state, factory, repo, revision, file):
    part = r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}"
    if (not all(isinstance(s, str) for s in (repo, revision, file))
            or not re.fullmatch(part + "/" + part, repo)
            or not re.fullmatch("[a-f0-9]{40}", revision)
            or not file.lower().endswith(".gguf") or len(file.split("/")) > 6
            or not all(re.fullmatch(part, s) for s in file.split("/"))):
        raise BadRequest("invalid Hugging Face reference")
    curl = ["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https"]
    base = "https://huggingface.co/" + repo
    pointer = subprocess.check_output(curl + ["--max-time", "15", "--max-filesize", "1024",
                                             f"{base}/raw/{revision}/{file}"], timeout=20)
    match = re.fullmatch(rb"version https://git-lfs.github.com/spec/v1\noid sha256:([a-f0-9]{64})\nsize ([0-9]{1,12})\n?", pointer)
    if not match or not 1 <= int(match[2]) <= MAX_MODEL_BYTES:
        raise BadRequest("requires a GGUF LFS object up to 1 GiB")
    digest = match[1].decode()
    dest = state / ("hf-" + digest)
    if dest.exists():
        return
    if len(list(installed(state))) >= 16:
        raise BadRequest("model limit reached")
    with tempfile.TemporaryDirectory(dir=state) as tmp:
        folder = Path(tmp) / "stage"
        folder.mkdir(mode=0o700)
        path = folder / "model.gguf"
        subprocess.run(curl + ["--max-time", "150", "--max-filesize", match[2].decode(),
                               "-o", str(path), f"{base}/resolve/{revision}/{file}"], check=True, timeout=160)
        with path.open("rb") as stream:
            if path.stat().st_size != int(match[2]) or hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise Unavailable("digest mismatch")
        path.chmod(0o600)
        try:
            with factory(None, path, digest, 1) as probe:
                probe.generate("chatml", pack_messages([dict(role="system", content="Be brief."),
                                                       dict(role="user", content="Hi")]), 1)
        except (ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            raise BadRequest("unsupported native model") from exc
        meta = dict(id="hf/" + repo + "/" + file + "@" + digest[:16], source=repo,
                    file=file, revision=revision, sha256=digest)
        (folder / "manifest.json").write_text(json.dumps(meta))
        folder.rename(dest)
