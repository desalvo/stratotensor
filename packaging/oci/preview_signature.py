#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Create or verify an offline test-only signature over the local OCI preview evidence."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_preview as audit

PROFILE = "stratotensor-oci-preview-test-v1"
PUBLIC = "public.der"
DOCUMENT = "statement.json"
SIGNATURE = "statement.sig"


def openssl(*args):
    subprocess.run(["openssl", *args], check=True, timeout=30, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def document(root, sha, run, arch, anchor, image_id, fingerprint):
    materials = root / "materials"
    audit.audit(materials, "oci", sha, run, arch, anchor, image_id)
    config = audit.read_json(materials / "image-config.json")
    hashes = audit.manifest(materials, "oci", anchor)
    return dict(profile=PROFILE, algorithm="Ed25519", repository=audit.REPO,
                source=sha, run=run, architecture=arch, imageId=image_id,
                rootfsDiffIds=config["rootfs"]["diff_ids"], materials=hashes,
                manifestSha256=anchor, publicKeySha256=fingerprint)


def encoded(statement):
    return (json.dumps(statement, indent=2, sort_keys=True)+"\n").encode()


def verify(root, sha, run, arch, anchor, image_id, fingerprint):
    # The key fingerprint, manifest digest and image ID must come from the build record.
    folder = root / "test-signature"
    audit.require(not root.is_symlink() and not folder.is_symlink() and
                  {p.name for p in root.iterdir()} == {"materials", "test-signature"} and
                  {p.name for p in folder.iterdir()} == {PUBLIC, DOCUMENT, SIGNATURE},
                  "unexpected evidence layout")
    for name in (PUBLIC, DOCUMENT, SIGNATURE):
        path = folder / name
        audit.require(not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= 65536,
                      "invalid signature material")
    audit.require(re.fullmatch(audit.HEX, fingerprint) and audit.digest(folder / PUBLIC) == fingerprint,
                  "unexpected test signing key")
    expected = document(root, sha, run, arch, anchor, image_id, fingerprint)
    audit.require((folder / DOCUMENT).read_bytes() == encoded(expected), "signed statement mismatch")
    openssl("pkeyutl", "-verify", "-pubin", "-keyform", "DER", "-inkey", folder / PUBLIC,
            "-rawin", "-in", folder / DOCUMENT, "-sigfile", folder / SIGNATURE)
    return dict(profile=PROFILE, testSignatureVerified=True, releaseSigned=False, source=sha,
                run=run, architecture=arch, imageId=image_id, layers=len(expected["rootfsDiffIds"]),
                publicKeySha256=fingerprint, manifestSha256=anchor)


def exercise(root, sha, run, arch, anchor, image_id, local_layers):
    # No key argument. Generate a fresh identity for this job only, outside the upload tree.
    with tempfile.TemporaryDirectory() as work:
        scratch = Path(work)
        audit.require(not scratch.resolve().is_relative_to(root.resolve()), "unsafe temporary directory")
        key = scratch / "ephemeral.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        openssl("pkey", "-in", key, "-pubout", "-outform", "DER", "-out", scratch / PUBLIC)
        fingerprint = audit.digest(scratch / PUBLIC)
        statement = document(root, sha, run, arch, anchor, image_id, fingerprint)
        audit.require(statement["rootfsDiffIds"] == local_layers, "local Docker layer identity mismatch")
        (scratch / DOCUMENT).write_bytes(encoded(statement))
        openssl("pkeyutl", "-sign", "-inkey", key, "-rawin", "-in", scratch / DOCUMENT,
                "-out", scratch / SIGNATURE)
        folder = root / "test-signature"
        folder.mkdir(mode=0o700)
        for name in (PUBLIC, DOCUMENT, SIGNATURE):
            (folder / name).write_bytes((scratch / name).read_bytes())
    # Verify from the same public material retained in the artifact after key disposal.
    return verify(root, sha, run, arch, anchor, image_id, fingerprint)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("sha")
    parser.add_argument("run")
    parser.add_argument("arch", choices=("amd64", "arm64"))
    parser.add_argument("anchor", help="expected SHA-256 of materials/SHA256SUMS")
    parser.add_argument("image_id", help="independently obtained local image config ID")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--exercise", type=Path, help="sign with a disposable key using Docker RootFS.Layers JSON")
    mode.add_argument("--verify", help="verify against the expected SHA-256 of the test public key")
    args = parser.parse_args()
    identity = (args.root, args.sha, args.run, args.arch, args.anchor, args.image_id)
    try:
        if args.exercise:
            result = exercise(*identity, audit.read_json(args.exercise))
        else:
            result = verify(*identity, args.verify)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
