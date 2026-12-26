# SPDX-License-Identifier: EUPL-1.2
"""Assemble the portable CPU trial from a clean checkout and release binaries."""
import gzip
import hashlib
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def packed_entry(entry):
    """Fix metadata, including directory permissions and PAX fractions, for repeatable kits."""
    if not (entry.isfile() or entry.isdir()):
        raise ValueError(f"Unexpected archive entry: {entry.name}")
    entry.uid = entry.gid = entry.mtime = 0
    entry.uname = entry.gname = ""
    entry.mode = 0o755 if entry.isdir() or entry.mode & 0o111 else 0o644
    return entry


def build(native, rust, out):
    out.mkdir(exist_ok=True)
    tag = platform.system().lower() + "-" + platform.machine()
    archive = out / f"StratoTensor-auto-{tag}.tar.gz"
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True)
    with tempfile.TemporaryDirectory() as work:
        kit = Path(work) / "StratoTensor"
        binaries = kit / "bin" / platform.machine()
        binaries.mkdir(parents=True)
        for folder, names in [(native, ["strato-decode", "strato-devices"]),
                              (rust, ["strato-tokenize", "strato-export-decoder"])]:
            for name in names:
                shutil.copyfile(folder / name, binaries / name)
                (binaries / name).chmod(0o755)
        (kit / "COMMIT").write_text(commit)
        shutil.copyfile(ROOT / "LICENSE", kit / "LICENSE")
        for name in ("README.md", "LEGGIMI.md", "trial.py", "Start.command"):
            shutil.copyfile(HERE / name, kit / name)
        (kit / "Start.command").chmod(0o755)
        if tag in ("linux-x86_64", "linux-aarch64"):
            for name in ("server.sh", "stratotensor-trial.service.in"):
                shutil.copyfile(HERE / name, kit / name)
            (kit / "server.sh").chmod(0o755)
            for name in ("include", "src"):
                shutil.copytree(ROOT / name, kit / "native" / name)
            shutil.copyfile(ROOT / "CMakeLists.txt", kit / "native/CMakeLists.txt")
        shutil.copytree(ROOT / "apps", kit / "apps", ignore=shutil.ignore_patterns(
            "*.test.mjs", "node_modules", "quorum.mjs", "fixture.py", "*.pyc", "__pycache__", ".DS_Store"))
        (kit / "tools").mkdir()
        for src in (ROOT / "tools").glob("*.py"):
            if not src.name.startswith(("generate-", "render-")):
                shutil.copyfile(src, kit / "tools" / src.name)
        for script in ("ggml_moe_probe.py", "xdna_pair.py"):
            shutil.copyfile(ROOT / "benchmarks" / script, kit / "tools" / script)
        cover = Path("docs/manuals/assets/cover-lab.jpg")
        (kit / cover).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / cover, kit / cover)
        with archive.open("wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as tar:
                tar.add(kit, arcname=kit.name, filter=packed_entry)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / "SHA256SUMS").write_text(f"{digest}  {archive.name}\n")


if __name__ == "__main__":
    build(ROOT / "build", ROOT / "rust/strato-model/target/release", ROOT / "out")
