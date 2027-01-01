#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Select the single CPU reference RPM from a tested Studio Actions artifact."""
import hashlib
from pathlib import Path
import re
import sys


def verified_name(root, sequence):
    if not re.fullmatch(r"[1-9][0-9]*", sequence):
        raise ValueError("invalid Studio run number")
    servers = list(root.glob("stratotensor-studio-server-*.x86_64.rpm"))
    if len(servers) != 1:
        raise ValueError("expected exactly one Studio server")
    server = servers[0]
    manifest = root / "SHA256SUMS"
    for path in (server, manifest):
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError("invalid Studio artifact file")
    prefix = f"stratotensor-studio-server-0.1.0-0.early.{sequence}"
    if not re.fullmatch(re.escape(prefix) + r"(?:\.rc(?:1[1-9]|2[01]))?\.el10\.x86_64\.rpm", server.name):
        raise ValueError("unexpected Studio sequence or candidate")
    entries = (line.split() for line in manifest.read_text().splitlines())
    matches = [fields for fields in entries if len(fields) >= 2 and fields[1] == server.name]
    digest = hashlib.sha256()
    with server.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if matches != [[digest.hexdigest(), server.name]]:
        raise ValueError("missing, duplicate or incorrect Studio digest")
    return server.name


if __name__ == "__main__":
    try:
        print(verified_name(Path(sys.argv[1]), sys.argv[2]))
    except (OSError, ValueError, IndexError) as error:
        sys.exit(f"Studio reference rejected ({error})")
