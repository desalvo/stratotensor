# SPDX-License-Identifier: EUPL-1.2
"""Merge the two verified Linux trials. Refuse mixed commits or differing shared files."""
import hashlib
import io
from pathlib import Path, PurePosixPath
import sys
import tarfile


def merge(source, target):
    common = None
    executables = {}
    for arch in ("x86_64", "aarch64"):
        shared = {}
        binaries = set()
        path = source / f"StratoTensor-auto-linux-{arch}.tar.gz"
        with tarfile.open(path, "r:gz") as tar:
            for member in tar:
                if member.isdir():
                    continue
                name = PurePosixPath(member.name)
                if (not member.isfile() or ".." in name.parts or name.parts[0] != "StratoTensor"
                        or member.size > 32000000):
                    raise ValueError("unexpected archive entry")
                data = tar.extractfile(member).read()
                if name.parts[1] == "bin":
                    if len(name.parts) != 4 or name.parts[2] != arch or not data.startswith(b"\x7fELF"):
                        raise ValueError("unexpected binary")
                    if int.from_bytes(data[18:20], "little") != {"x86_64":62,"aarch64":183}[arch]:
                        raise ValueError("ELF machine mismatch")
                    binaries.add(name.name)
                    executables[name] = data
                else:
                    shared[name] = data
        if binaries != {"strato-decode", "strato-devices", "strato-tokenize", "strato-export-decoder"}:
            raise ValueError("incomplete trial")
        if common is not None and common != shared:
            raise ValueError("different source files or commit")
        common = shared
    with tarfile.open(target, "w:gz") as tar:
        for path, data in sorted((common | executables).items()):
            info = tarfile.TarInfo(str(path))
            info.size = len(data)
            info.mode = 0o755 if path in executables or path.name in ("Start.command", "server.sh") else 0o644
            tar.addfile(info, io.BytesIO(data))
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target.name, sep="  ")


if __name__ == "__main__":
    merge(Path(sys.argv[1]), Path(sys.argv[2]))
