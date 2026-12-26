#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Inventory a local Docker preview. Read the config by digest without unpacking layers."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

REPO = "https://github.com/desalvo/stratotensor"


def config_bytes(archive, image):
    if not re.fullmatch("sha256:[0-9a-f]{64}", image):
        raise ValueError("expected image config digest")
    digest = image[7:]
    with tarfile.open(archive, mode="r|") as stream:
        for i, member in enumerate(stream):
            if i > 4096:
                raise ValueError("too many image archive entries")
            if PurePosixPath(member.name).name in {digest, digest + ".json"}:
                if not member.isfile() or not 1 <= member.size <= 8 * 1024**2:
                    raise ValueError("invalid image configuration member")
                raw = stream.extractfile(member).read()
                if hashlib.sha256(raw).hexdigest() != digest:
                    raise ValueError("archive config digest mismatch")
                return raw
    raise ValueError("image config missing from archive")


def package(pid, name, version, digest=None):
    row = dict(SPDXID=pid, name=name, versionInfo=version, licenseDeclared="NOASSERTION",
               downloadLocation="NOASSERTION", filesAnalyzed=False, licenseConcluded="NOASSERTION",
               copyrightText="NOASSERTION")
    if digest:
        row["checksums"] = [dict(algorithm="SHA256", checksumValue=digest)]
    return row


def render(obj):
    return (json.dumps(obj, sort_keys=True, indent=2)+"\n").encode()


def build(folder, archive, image, records, sha, run):
    raw = config_bytes(archive, image)
    cfg = json.loads(raw)
    node, checksum, *rows = records.read_text(encoding="utf-8-sig").splitlines()
    node, checksum = node.strip(), checksum.strip()
    items = []
    for row in rows:
        name, version, cpu, status = row.split("\t")
        if status == "installed":
            items.append((name, version, cpu))
    items.sort()
    inventory = dict(image=image, dpkg=items, node=node.removeprefix("v"), nodeSha256=checksum)
    output = {"image-config.json":raw, "runtime.json":render(inventory)}
    subjects = [{"name":name, "digest":{"sha256":hashlib.sha256(data).hexdigest()}}
                for name, data in sorted(output.items())]
    identity = hashlib.sha256(json.dumps(subjects, sort_keys=True).encode()).hexdigest()
    namespace = f"{REPO}/commit/{sha}/spdx/{identity}"
    packages = [package("SPDXRef-Image", "stratotensor", image, image[7:]),
                package("SPDXRef-Node", "node", inventory["node"], checksum)]
    for i, (name, version, cpu) in enumerate(items):
        packages.append(dict(package("SPDXRef-Deb-"+str(i), name, version), comment=cpu))
    edges = [dict(spdxElementId="SPDXRef-DOCUMENT", relationshipType="DESCRIBES",
                  relatedSpdxElement="SPDXRef-Image")]
    edges.extend(dict(spdxElementId="SPDXRef-Image", relationshipType="CONTAINS",
                      relatedSpdxElement=child["SPDXID"]) for child in packages[1:])
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    output["preview.spdx.json"] = render(dict(spdxVersion="SPDX-2.3", dataLicense="CC0-1.0",
        SPDXID="SPDXRef-DOCUMENT", name="StratoTensor preview oci", documentNamespace=namespace,
        creationInfo=dict(created=created, creators=["Tool: StratoTensor-OCI-inventory-1"]),
        packages=packages, relationships=edges))
    params = dict(format="oci", architecture=cfg["architecture"], imageId=image,
                  rootfsDiffIds=cfg["rootfs"]["diff_ids"])
    output["provenance.intoto.json"] = render({
        "_type":"https://in-toto.io/Statement/v1", "subject":subjects,
        "predicateType":"https://slsa.dev/provenance/v1",
        "predicate":{"buildDefinition":{
            "buildType":REPO+"/blob/"+sha+"/packaging/oci/Dockerfile",
            "externalParameters":params,
            "resolvedDependencies":[{"uri":"git+"+REPO+".git","digest":{"gitCommit":sha}}]},
            "runDetails":{"builder":{"id":REPO+"/blob/"+sha+"/.github/workflows/package-preview.yml"},
                          "metadata":{"invocationId":REPO+"/actions/runs/"+run}}}})
    folder.mkdir(mode=0o700)
    sums = []
    for name, data in sorted(output.items()):
        (folder/name).write_bytes(data)
        sums.append(hashlib.sha256(data).hexdigest()+"  "+name+"\n")
    (folder/"SHA256SUMS").write_text("".join(sums), encoding="ascii")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("archive", type=Path)
    p.add_argument("image")
    p.add_argument("records", type=Path)
    p.add_argument("sha")
    p.add_argument("run")
    build(**vars(p.parse_args()))
