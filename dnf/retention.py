# SPDX-License-Identifier: EUPL-1.2
"""Bound a fresh DNF staging tree before building and signing its metadata."""
import argparse
from pathlib import Path
import re

EARLY_KEEP = 3
STABLE_KEEP = 10
CHANNELS = ("early-release", "stable")
PACKAGE = re.compile(
    r"stratotensor-(?P<name>[a-z][a-z0-9-]*)-(?P<version>[0-9]+(?:\.[0-9]+)*)-"
    r"(?P<release>[0-9]+)(?:\.(?P<stream>early|stable)\.(?P<build>[0-9]+)(?P<candidate>\.(?:rc1[1-9]|rc2[01]))?)?"
    r"(?:\.el[0-9]+)?\.(?:x86_64|aarch64|noarch|arm64|amd64)\.rpm"
)


def retain(directory, channel):
    """Prune copies only. Never edit a live repository or a signed snapshot."""
    if (channel not in CHANNELS or directory.name != "dnf" or directory.parent.name != channel
            or not directory.is_dir() or directory.is_symlink() or directory.parent.is_symlink()
            or (directory/"repodata").exists()):
        raise ValueError("expected an unindexed channel staging directory")
    stream = "early" if channel == "early-release" else "stable"
    kits = set()
    candidates = set()
    groups = {}
    anchors = set()
    formats = set()
    for path in sorted(directory.glob("*.rpm")):
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid staged RPM")
        if re.fullmatch(rf"stratotensor-release-{stream}-[0-9]+-[0-9]+\.el[0-9]+\.noarch\.rpm", path.name):
            # Installation key and repository configuration, outside the build count.
            continue
        kit = re.fullmatch(r"stratotensor-((?:rc1[1-9]|rc2[01]))-0\.1\.0-0\.\1\.([1-9][0-9]*)\.el10\.x86_64\.rpm", path.name)
        if kit and stream == "early":
            key = (int(kit[2]),)
            kits.add((key, kit[1]))
            groups.setdefault(key, []).append(path)
            continue
        match = PACKAGE.fullmatch(path.name)
        if not match or (match["stream"] or "stable") != stream:
            raise ValueError(f"unexpected {channel} RPM: {path.name}")
        if match["build"] is not None:
            # Studio, plugins and Lemonade share the build number, not the upstream version.
            key = (int(match["build"]),)
            if match["candidate"]:
                if stream != "early":
                    raise ValueError("RC package in stable repository")
                if match["name"] == "studio-server":
                    candidates.add((key, match["candidate"][1:]))
            formats.add("sequence")
        else:
            key = (tuple(map(int,match["version"].split("."))), int(match["release"]))
            formats.add("version")
        groups.setdefault(key, []).append(path)
        if match["name"] in ("studio-server", "core"):
            anchors.add(key)
    if kits != candidates or len(kits) != len({key for key, _ in kits}):
        raise ValueError("RC kit and Studio must share the same candidate and build")
    if len(formats) != 1 or groups.keys() != anchors:
        raise ValueError("missing server/core or mixed DNF release conventions")
    limit = EARLY_KEEP if channel == "early-release" else STABLE_KEEP
    retained = sorted(anchors)[-limit:]
    # Validate the entire input before changing any staged file.
    for key in sorted(anchors)[:-limit]:
        for path in groups[key]:
            path.unlink()
    print(f"{channel} DNF retained {len(retained)} of {len(groups)} releases: {retained}")
    return retained


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel", choices=CHANNELS)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    retain(args.directory, args.channel)
