# SPDX-License-Identifier: EUPL-1.2
"""Bounded, resumable downloads of catalogued GGUF sets into private service state."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import stat
from pathlib import Path
import shutil
import subprocess
import threading

from qwen_catalog import LARGE, LOCAL, open_gguf
from reference_service import BadRequest, Unavailable, cpu_limit


QWEN_MOE = frozenset(name for name in LARGE if name.startswith("Qwen4-35B-A3B-"))


def size(name):
    return sum(part[2] for part in LARGE[name][1])


def location(state, name):
    return state / ("weights-" + name)


def shard_snapshot(state, name):
    """Capture a bounded file identity list without following shard symlinks."""
    folder = location(state, name)
    if not stat.S_ISDIR(folder.lstat().st_mode):
        raise FileNotFoundError("missing GGUF directory")
    result = []
    for filename, _, _ in LARGE[name][1]:
        info = (folder / filename).lstat()
        if not stat.S_ISREG(info.st_mode):
            raise FileNotFoundError("missing GGUF part")
        result.append((info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_size))
    return result


def installed_bytes(state, name):
    return sum(row[-1] for row in shard_snapshot(state, name))


def ready(state, name):
    try:
        installed_bytes(state,name)
        return True
    except OSError:
        return False


def valid(path, digest):
    if path.is_symlink() or not path.is_file():
        return False
    with open_gguf(path) as stream:
        return (stat.S_ISREG(os.fstat(stream.fileno()).st_mode)
                and hashlib.file_digest(stream, "sha256").hexdigest() == digest)


def verified_path(state, name):
    folder = location(state, name)
    parts = LARGE[name][1]
    stop = threading.Event()

    def check(part):
        filename, digest, _ = part
        if stop.is_set() or not valid(folder / filename, digest):
            stop.set()
            return False
        return True

    # A long set can change while another shard is still hashing. Compare
    # identities across the complete operation, including same-size swaps.
    try:
        before = shard_snapshot(state, name)
        workers = min(3, len(parts), cpu_limit()) if len(parts) > 1 else 1
        if workers == 1:
            accepted = bool(parts) and all(map(check, parts))
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                accepted = all(pool.map(check, parts))
        if not accepted or shard_snapshot(state, name) != before:
            raise Unavailable("invalid GGUF set")
    except OSError as exc:
        raise Unavailable("invalid GGUF set") from exc
    return folder / parts[0][0]


class Downloads:
    def __init__(self, state):
        self.state = state
        self.job = {}
        self.thread = None

    def status(self):
        job = self.job.copy()
        if job.get("status") == "running":
            try:
                job["received"] = sum(p.stat().st_size for p in self.stage.iterdir() if p.is_file())
            except OSError:
                pass
        return job

    def start(self, name):
        if not isinstance(name, str) or name in LOCAL or name not in LARGE:
            raise BadRequest("model has no managed download")
        # Called under the server generation lock. One background writer per service.
        if self.thread and self.thread.is_alive():
            if name == self.job["model"]:
                return
            raise BadRequest("another download is active")
        if ready(self.state, name):
            return
        self.stage = self.state / (".partial-" + name)
        self.stage.mkdir(mode=0o700, exist_ok=True)
        if self.stage.is_symlink():
            raise BadRequest("unsafe download directory")
        self.job = dict(model=name, status="running", total=size(name))
        self.thread = threading.Thread(target=self.transfer, args=(name,), daemon=True)
        self.thread.start()

    def transfer(self, name):
        repo, parts = LARGE[name]
        error = "Download interrupted. Retry to resume."
        try:
            partial = sum((self.stage / f).stat().st_size for f, _, _ in parts if (self.stage / f).is_file())
            if shutil.disk_usage(self.state).free + partial < size(name) * 1.03 + 256 * 1024**2:
                self.job = dict(model=name, status="failed", message="Not enough free disk space.")
                return
            for index, (filename, digest, estimate) in enumerate(parts, 1):
                path = self.stage / filename
                if path.is_symlink() or path.exists() and not path.is_file():
                    raise OSError("symbolic link")
                self.job.update(part=index, parts=len(parts), phase="checking")
                if path.exists() and path.stat().st_size >= estimate * 0.97 and valid(path, digest):
                    continue
                self.job.update(phase="downloading")
                url = f"https://huggingface.co/{repo}/resolve/main/{filename}"
                args = ["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--connect-timeout", "20", "--max-time", "21600", "--speed-time", "120",
                        "--speed-limit", "1024", "--max-filesize", str(int(estimate * 1.05)),
                        "--output", str(path), url]
                resumed = path.exists() and path.stat().st_size
                result = subprocess.run(args[:2] + (["--continue-at", "-"] if resumed else []) + args[2:],
                                        timeout=21630)
                # A server may ignore a Range request, or the partial bytes may
                # belong to a different revision. Retry from zero once in either
                # case. Keep a valid interrupted transfer for the next invocation.
                if resumed and (result.returncode in (22, 33, 36, 63) or
                                result.returncode == 0 and not valid(path, digest)):
                    path.unlink(missing_ok=True)
                    subprocess.run(args, check=True, timeout=21630)
                elif resumed and not result.returncode:
                    path.chmod(0o400)
                    continue
                else:
                    result.check_returncode()
                self.job.update(phase="verifying")
                if not valid(path, digest):
                    path.unlink(missing_ok=True)
                    error = "SHA-256 mismatch. File rejected."
                    raise OSError(error)
                path.chmod(0o400)
            self.stage.rename(location(self.state, name))
            self.job = dict(model=name, status="done")
        except (OSError, subprocess.SubprocessError):
            self.job = dict(model=name, status="failed", message=error)
