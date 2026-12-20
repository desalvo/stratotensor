#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Inventory locally built preview packages. Never install packages or execute scriptlets."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime, timezone

REPO = "https://github.com/desalvo/stratotensor"
COMPONENTS = ("core", "inference", "server", "studio", "rag", "mcp", "documents", "training")
PARENTS = {name: "core" if name in ("inference", "server") else "server" for name in COMPONENTS[1:]}


def run(*args):
    return subprocess.check_output(args, text=True, timeout=30).strip()


def metadata(path):
    if path.suffix == ".deb":
        def field(name):
            return run("dpkg-deb", "--field", path, name)
        return field("Package"), field("Version"), field("Architecture"), field("Depends")
    name, version, arch, license_id = run("rpm", "-qp", "--qf",
        "%{NAME} %{VERSION}-%{RELEASE} %{ARCH} %{LICENSE}", path).split()
    if license_id != "EUPL-1.2":
        raise ValueError("unexpected RPM license")
    return name, version, arch, run("rpm", "-qp", "--requires", path)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder, fmt):
    files = sorted(folder.glob("*." + fmt))
    if len(files) != len(COMPONENTS):
        raise ValueError("expected exactly eight packages")
    rows = {}
    for path in files:
        if path.is_symlink() or not path.is_file() or not re.fullmatch(r"stratotensor-[\w.+~-]+", path.name):
            raise ValueError("unexpected path")
        name, version, arch, deps = metadata(path.resolve())
        component = name.removeprefix("stratotensor-")
        if (name != "stratotensor-" + component or component not in COMPONENTS or component in rows
                or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:~early\.|-0\.early\.)[0-9]+", version)
                or arch not in {"deb": ("arm64","amd64"), "rpm": ("x86_64","aarch64")}[fmt]):
            raise ValueError("unexpected package identity")
        requires = [d.strip() for d in re.split(r"[,\n]", deps) if d.strip()]
        internal = sorted(d for d in requires if d.startswith("stratotensor-"))
        parent = PARENTS.get(component)
        suffix = f" (= {version})" if fmt == "deb" else f" = {version}"
        if internal != (["stratotensor-" + parent + suffix] if parent else []):
            raise ValueError("missing, extra or unpinned dependency for " + name)
        rows[component] = dict(name=name, version=version, arch=arch, requires=sorted(requires),
                               file=path.name, sha256=checksum(path))
    if len({(r["arch"], r["version"]) for r in rows.values()}) != 1:
        raise ValueError("mixed architectures or builds")
    return rows


def documents(rows, sha, epoch, fmt, invocation):
    if not re.fullmatch("[a-f0-9]{40}",sha) or not re.fullmatch("[1-9][0-9]*",invocation):
        raise ValueError("expected a full source commit and run ID")
    subjects = [{"name":r["file"], "digest":{"sha256":r["sha256"]}} for r in rows.values()]
    identity = hashlib.sha256(json.dumps(subjects,sort_keys=True).encode()).hexdigest()
    namespace = f"{REPO}/commit/{sha}/spdx/{identity}"
    created = datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    packages, relationships = [], []
    for key, row in rows.items():
        pid = "SPDXRef-" + key
        packages.append(dict(SPDXID=pid, name=row["name"], versionInfo=row["version"],
            packageFileName=row["file"], downloadLocation="NOASSERTION", filesAnalyzed=False,
            licenseConcluded="NOASSERTION", licenseDeclared="EUPL-1.2", copyrightText="NOASSERTION",
            checksums=[dict(algorithm="SHA256", checksumValue=row["sha256"])],
            comment=json.dumps(dict(architecture=row["arch"],requires=row["requires"]),sort_keys=True)))
        relationships.append(dict(spdxElementId="SPDXRef-DOCUMENT",relationshipType="DESCRIBES",
                                  relatedSpdxElement=pid))
        if key in PARENTS:
            relationships.append(dict(spdxElementId=pid,relationshipType="DEPENDS_ON",
                                      relatedSpdxElement="SPDXRef-"+PARENTS[key]))
    sbom = dict(spdxVersion="SPDX-2.3", dataLicense="CC0-1.0", SPDXID="SPDXRef-DOCUMENT",
                name="StratoTensor preview "+fmt, documentNamespace=namespace,
                creationInfo=dict(created=created, creators=["Tool: StratoTensor-evidence-1"]),
                packages=packages, relationships=relationships)
    statement = {"_type":"https://in-toto.io/Statement/v1","subject":subjects,
        "predicateType":"https://slsa.dev/provenance/v1",
        "predicate":{"buildDefinition":{
            "buildType":REPO+"/blob/"+sha+"/packaging/build-preview.sh",
            "externalParameters":{"format":fmt, "architecture":rows["core"]["arch"],
                                  "version":rows["core"]["version"]},
            "resolvedDependencies":[{"uri":"git+"+REPO+".git","digest":{"gitCommit":sha}}]},
            "runDetails":{"builder":{"id":REPO+"/blob/"+sha+"/.github/workflows/package-preview.yml"},
                          "metadata":{"invocationId":REPO+"/actions/runs/"+invocation}}}}
    return {"preview.spdx.json":sbom, "provenance.intoto.json":statement}


def build(folder, fmt, sha, epoch, invocation, verify):
    rows = inventory(folder, fmt)
    result = documents(rows, sha, epoch, fmt, invocation)
    for name,obj in result.items():
        payload = (json.dumps(obj,sort_keys=True,indent=2)+"\n").encode()
        path = folder / name
        if verify:
            if path.is_symlink() or path.read_bytes() != payload:
                raise ValueError("evidence mismatch for " + name)
        else:
            with path.open("xb") as out:
                out.write(payload)
    print("Verified" if verify else "Recorded",fmt,rows["core"]["arch"],len(rows),"packages",sha)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("format",choices=("deb","rpm"))
    parser.add_argument("sha")
    parser.add_argument("timestamp",type=int)
    parser.add_argument("run")
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    build(args.folder,args.format,args.sha,args.timestamp,args.run,args.verify)
