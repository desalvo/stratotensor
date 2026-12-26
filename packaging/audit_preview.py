#!/usr/bin/env python3
# SPDX-License-Identifier: EUPL-1.2
"""Offline consumer for a single preview artifact. No generator imports or network access."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess

REPO = "https://github.com/desalvo/stratotensor"
NATIVE = {"core", "inference", "server", "studio", "rag", "mcp", "documents", "training"}
HEX = r"[0-9a-f]{64}"
SBOM = "preview.spdx.json"
STATEMENT = "provenance.intoto.json"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def read_json(path):
    require(path.stat().st_size <= 8 * 1024**2, "oversize evidence")
    return json.loads(path.read_bytes(), object_pairs_hook=unique, parse_constant=reject)


def reject(value):
    raise ValueError("invalid JSON number")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def manifest(root, fmt, anchor):
    # Never hand an untrusted path from the artifact to sha256sum or a package parser.
    sums = root / "SHA256SUMS"
    require(not root.is_symlink() and not sums.is_symlink() and sums.is_file()
            and sums.stat().st_size <= 8192, "invalid manifest path")
    data = sums.read_bytes()
    require(hashlib.sha256(data).hexdigest() == anchor, "untrusted manifest")
    files = {}
    for line in data.decode("ascii").splitlines():
        match = re.fullmatch(r"(" + HEX + r")  ([a-zA-Z0-9][a-zA-Z0-9_.+~-]{0,254})", line)
        require(match and match[2] not in files, "invalid manifest entry")
        files[match[2]] = match[1]
    expected = {SBOM, STATEMENT}
    if fmt == "oci":
        require(set(files) == expected | {"image-config.json", "runtime.json"}, "unexpected OCI files")
    else:
        entries = set(files) - expected
        require(len(files) == 10 and len(entries) == 8 and
                all(x.startswith("stratotensor-") and x.endswith("." + fmt) for x in entries),
                "unexpected package set")
    for name, value in files.items():
        path = root / name
        require(not path.is_symlink() and path.is_file() and digest(path) == value, "file digest mismatch")
    require({x.name for x in root.iterdir()} == set(files) | {"SHA256SUMS"}, "unlisted artifact entry")
    return files


def declared(path, fmt):
    def query(*args):
        return subprocess.check_output([*args, str(path.resolve())], text=True, timeout=30).strip()
    if fmt == "deb":
        name, version, arch, dependencies = [
            subprocess.check_output(["dpkg-deb", "--field", str(path.resolve()), field],
                                    text=True, timeout=30).strip()
            for field in ("Package", "Version", "Architecture", "Depends")]
    else:
        name, version, arch, license_id = query("rpm", "-qp", "--qf",
                                               "%{NAME} %{VERSION}-%{RELEASE} %{ARCH} %{LICENSE}").split()
        require(license_id == "EUPL-1.2", "unexpected RPM license")
        dependencies = query("rpm", "-qp", "--requires")
    requires = sorted(x.strip() for x in re.split(r"[,\n]", dependencies) if x.strip())
    return name, version, arch, requires


def packages(root, fmt, arch, files, spdx):
    seen, relationships, subjects, versions = set(), set(), {}, set()
    for pkg in spdx["packages"]:
        file = pkg["packageFileName"]
        require(file in files and file.endswith("." + fmt) and file not in subjects, "invalid package reference")
        name, version, cpu, requires = declared(root/file, fmt)
        component = name.removeprefix("stratotensor-")
        pid = "SPDXRef-" + component
        suffix = "~early." if fmt == "deb" else "-0.early."
        require(name == "stratotensor-" + component and component in NATIVE - seen and cpu == arch
                and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+" + re.escape(suffix) + r"[0-9]+", version),
                "unexpected package identity")
        require(pkg["SPDXID"] == pid and pkg["name"] == name and pkg["versionInfo"] == version
                and pkg["licenseDeclared"] == "EUPL-1.2" and pkg["filesAnalyzed"] is False
                and pkg["checksums"] == [{"algorithm":"SHA256", "checksumValue":files[file]}]
                and json.loads(pkg["comment"], object_pairs_hook=unique) == {"architecture":arch, "requires":requires},
                "SBOM package metadata mismatch")
        seen.add(component)
        versions.add(version)
        subjects[file] = files[file]
        relationships.add(("SPDXRef-DOCUMENT", "DESCRIBES", pid))
        internal = [x for x in requires if "stratotensor-" in x]
        if component == "core":
            require(not internal, "core has an internal dependency")
        else:
            parent = "core" if component in {"server", "inference"} else "server"
            dep = f" (= {version})" if fmt == "deb" else f" = {version}"
            require(internal == ["stratotensor-" + parent + dep], "unpinned package dependency")
            relationships.add((pid, "DEPENDS_ON", "SPDXRef-" + parent))
    require(seen == NATIVE and len(versions) == 1, "incomplete or mixed release")
    return subjects, relationships, {"version":versions.pop()}


def image(root, image_id, arch, files, spdx):
    require(isinstance(image_id, str) and image_id == "sha256:" + files["image-config.json"],
            "image config differs from independently supplied image ID")
    config = read_json(root/"image-config.json")
    settings = config["config"]
    layers = config["rootfs"]
    require(config["os"] == "linux" and config["architecture"] == arch
            and settings["User"] == "10001" and settings["Entrypoint"] == ["/usr/bin/strato"]
            and settings["Cmd"] == ["info"] and settings["WorkingDir"] == "/usr/share/stratotensor"
            and layers["type"] == "layers" and 1 <= len(layers["diff_ids"]) <= 128
            and all(re.fullmatch("sha256:" + HEX, x) for x in layers["diff_ids"]), "unexpected image profile")
    runtime = read_json(root/"runtime.json")
    require(runtime["image"] == image_id and re.fullmatch(r"22\.\d+\.\d+", runtime["node"])
            and re.fullmatch(HEX, runtime["nodeSha256"]), "unexpected runtime")
    items = runtime["dpkg"]
    require(1 <= len(items) <= 8192 and items == sorted(items)
            and len({(n, a) for n, v, a in items}) == len(items)
            and all(a in (arch, "all") and re.fullmatch(r"[a-z0-9][a-z0-9+.-]+", n)
                    and re.fullmatch(r"[A-Za-z0-9.+~:-]+", v) for n, v, a in items),
            "invalid dpkg inventory")
    require({"python3", "poppler-utils", "libstdc++6", "libssl3t64"} <= {x[0] for x in items},
            "missing runtime dependency")
    top, node, *children = spdx["packages"]
    require(top["SPDXID"] == "SPDXRef-Image" and top["name"] == "stratotensor"
            and top["versionInfo"] == image_id and top["checksums"] ==
            [{"algorithm":"SHA256", "checksumValue":files["image-config.json"]}]
            and top["licenseDeclared"] == "NOASSERTION", "wrong image identity")
    require(node["SPDXID"] == "SPDXRef-Node" and node["name"] == "node"
            and node["versionInfo"] == runtime["node"] and node["checksums"] ==
            [{"algorithm":"SHA256", "checksumValue":runtime["nodeSha256"]}], "wrong Node binary")
    edges = {("SPDXRef-DOCUMENT","DESCRIBES","SPDXRef-Image"),
             ("SPDXRef-Image","CONTAINS","SPDXRef-Node")}
    require(len(children) == len(items), "incomplete runtime inventory")
    for idx, (pkg, (name, version, cpu)) in enumerate(zip(children, items)):
        pid = "SPDXRef-Deb-" + str(idx)
        require(pkg["SPDXID"] == pid and pkg["name"] == name and pkg["versionInfo"] == version
                and pkg["comment"] == cpu and pkg["licenseDeclared"] == "NOASSERTION",
                "runtime SBOM mismatch")
        edges.add(("SPDXRef-Image","CONTAINS",pid))
    return {"image-config.json":files["image-config.json"], "runtime.json":files["runtime.json"]}, edges, {
        "imageId":image_id, "rootfsDiffIds":layers["diff_ids"]}


def audit(root, fmt, sha, run, arch, anchor, image_id=None):
    require(re.fullmatch("[0-9a-f]{40}", sha) and re.fullmatch("[1-9][0-9]*", run), "invalid source or run")
    require(arch in (("x86_64", "aarch64") if fmt == "rpm" else ("amd64", "arm64")), "invalid architecture")
    files = manifest(root, fmt, anchor)
    spdx = read_json(root/SBOM)
    statement = read_json(root/STATEMENT)
    require(spdx["spdxVersion"] == "SPDX-2.3" and spdx["dataLicense"] == "CC0-1.0"
            and spdx["SPDXID"] == "SPDXRef-DOCUMENT" and spdx["name"] == "StratoTensor preview " + fmt,
            "invalid SPDX identity")
    datetime.strptime(spdx["creationInfo"]["created"], "%Y-%m-%dT%H:%M:%SZ")
    if fmt == "oci":
        subjects, edges, params = image(root, image_id, arch, files, spdx)
        source = "packaging/oci/Dockerfile"
    else:
        subjects, edges, params = packages(root, fmt, arch, files, spdx)
        source = "packaging/build-preview.sh"
    actual = [(r["spdxElementId"], r["relationshipType"], r["relatedSpdxElement"]) for r in spdx["relationships"]]
    require(len(actual) == len(edges) and set(actual) == edges, "SBOM relationships mismatch")
    expected = [{"name":key, "digest":{"sha256":subjects[key]}} for key in sorted(subjects)]
    identity = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
    require(spdx["documentNamespace"] == f"{REPO}/commit/{sha}/spdx/{identity}", "wrong document namespace")
    require(statement["_type"] == "https://in-toto.io/Statement/v1" and statement["subject"] == expected
            and statement["predicateType"] == "https://slsa.dev/provenance/v1", "invalid provenance subjects")
    build = statement["predicate"]["buildDefinition"]
    require(build["buildType"] == f"{REPO}/blob/{sha}/{source}"
            and build["externalParameters"] == dict(format=fmt, architecture=arch, **params)
            and build["resolvedDependencies"] == [{"uri":"git+"+REPO+".git","digest":{"gitCommit":sha}}],
            "invalid build identity")
    details = statement["predicate"]["runDetails"]
    require(details["builder"]["id"] == f"{REPO}/blob/{sha}/.github/workflows/package-preview.yml"
            and details["metadata"]["invocationId"] == f"{REPO}/actions/runs/{run}", "invalid workflow identity")
    return {"format":fmt, "architecture":arch, "source":sha, "run":run,
            "manifestSha256":anchor, "spdxPackages":len(spdx["packages"]), "signed":False}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("fmt", choices=("deb","rpm","oci"))
    p.add_argument("sha")
    p.add_argument("run")
    p.add_argument("arch")
    p.add_argument("anchor", help="expected SHA-256 of SHA256SUMS, obtained independently")
    p.add_argument("--image-id", help="required for OCI, use the expected local config ID")
    args = p.parse_args()
    try:
        print(json.dumps(audit(**vars(args)), sort_keys=True))
    except (OSError, EOFError, ValueError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        p.error(str(error))
