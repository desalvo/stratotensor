#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Fresh, disposable Rocky 10 container without the build toolchain or ROCm.
set -euo pipefail
[[ -f /.dockerenv && -f /etc/rocky-release && $1 =~ ^[0-9a-f]{40}$ ]]
cd /result
sha256sum --strict -c SHA256SUMS
packages=(/result/*.rpm)
[[ ${#packages[@]} == 1 ]]
pkg=${packages[0]}
name=stratotensor-rc21
root=/usr/libexec/$name
launcher=/usr/bin/$name-bench
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
rpm -K "$pkg"
[[ $(rpm -qp --qf '%{NAME}.%{ARCH}' "$pkg") == "$name.x86_64" ]]
[[ -z $(rpm -qp --scripts "$pkg") ]]
rpm -qpl "$pkg" > "$work/files"
if grep -Ev "^($launcher|($root|/usr/share/(licenses|doc)/$name)(/.*)?)$" "$work/files"; then
    echo "Unexpected files outside the private kit" >&2
    exit 1
fi
rpm -qpR "$pkg" > "$work/requires"
if grep -Ei 'rocm|rocblas|hip|hsa-runtime|lemonade|stratotensor-studio' "$work/requires"; then
    echo "Unexpected dependency for a CPU-only installation" >&2
    exit 1
fi
dnf -qy --setopt=install_weak_deps=False install "$pkg"
rpm -V "$name"
[[ $(cat "$root/COMMIT") == "$1" && -x $launcher && ! -e /opt/rocm ]]
for notice in LICENSE llama-LICENSE llama-notices.tar.gz; do
    grep -Fxq "/usr/share/licenses/$name/$notice" "$work/files"
done

# Run the installed programs with an empty, unprivileged home. Resolve the
# existing synthetic FP32/Q4/ChatML bridge against only the packaged modules.
chmod 755 "$work"
install -d -m700 -o nobody "$work/home"
install -Dm644 /src/tests/decoder_bridge.py "$work/tests/decoder_bridge.py"
ln -s "$root/tools" "$work/tools"
cd "$work"
guest=(runuser -u nobody -- env -i HOME="$work/home" PATH=/usr/bin:/bin LANG=C.UTF-8)
# The campaign rejects uid 0 even for --help. Exercise the launcher's
# fallback to nobody without starting an extra benchmark.
"$launcher" --help > /dev/null
"${guest[@]}" "$root/llama-server" --version
"${guest[@]}" python3 -IB tests/decoder_bridge.py "$root"/bin/x86_64/strato-{export-decoder,decode}
"${guest[@]}" python3 -IB - "$root" <<'PY'
from pathlib import Path
import sys
kit = Path(sys.argv[1])
sys.path[:0] = [str(kit / "tools"), str(kit / "benchmarks/fieldkit")]
sys.path[:0] = [str(kit / "benchmarks"),str(kit / "benchmarks/qwen")]
import sustained
import tiles
import paired35
assert callable(paired35.measure)
assert sustained.SAMPLES == 20 and callable(tiles.compare)
import flm_probe
import lemonade_worker
assert Path(lemonade_worker.__file__) == kit / "tools/lemonade_worker.py"
assert flm_probe.flm is lemonade_worker
assert lemonade_worker._prefill_ms({"usage":{"prefill_duration_ttft":0.25}}) == 250
assert (kit / "plugins/npu-lemonade/worker.py").read_bytes() == Path(lemonade_worker.__file__).read_bytes()
print("Verified self-contained RC21 FLM adapter and prefill units")
PY
"${guest[@]}" python3 -IB - "$root" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
sys.path.insert(0, str(root / "tools"))
import gpu_plugins
import npu_plugins
found = gpu_plugins.discover()
assert set(found) == {(engine, "hip", arch) for engine in ("native", "llamacpp", "ggml")
                      for arch in ("gfx1151", "gfx1103")}
assert gpu_plugins.draft_capable(found["ggml", "hip", "gfx1151"], True)
assert npu_plugins.discover(checked_only=True) == {"lemonade": root / "plugins/npu-lemonade/worker.py"}
PY

"${guest[@]}" "$launcher" --self-test > offline-smoke.json
partial_run() {
    local status=0
    "${guest[@]}" "$launcher" "$@" || status=$?
    [[ $status == 2 ]]
}
partial_run > empty.json
reports=(offline-smoke.json)
if [[ -d /weights ]]; then
    partial_run --state /weights --model Qwen3-4B-Q4_K_M --threads 2 > installed-cpu.json
    reports+=(installed-cpu.json)
fi
python3 -IB - "$1" <<'PY'
import json
from pathlib import Path
import sys

def read(path, status):
    report = json.loads(Path(path).read_text())
    assert report["schema"] == "stratotensor.fieldkit.v1" and report["commit"] == sys.argv[1]
    assert report["status"] == status, report
    return report["results"]

smoke = read("offline-smoke.json", "ok")
assert smoke[0]["kind"] == "cpu-kernel" and smoke[0]["status"] == "ok"
expected = {"gpu-kernel", "cpu", "gpu", "cpu-gpu", "npu", "gpu-npu", "cpu-gpu-npu", "gpu-npu-draft"}
absent = read("empty.json", "partial")
assert expected <= {row["kind"] for row in absent}
assert all(row["status"] == "skipped" for row in absent if row["kind"] in expected), absent
if Path("installed-cpu.json").exists():
    rows = read("installed-cpu.json", "partial")
    cpu, = [row for row in rows if row["kind"] == "cpu"]
    assert cpu["status"] in ("ok", "inconclusive"), cpu
    trials = cpu["metrics"]["trials"]
    assert [trial["threads"] for trial in trials] == [1, 2, 1], trials
    for trial in trials:
        assert len(trial["samples"]) == 2
        assert all(sample["medianDecodeTps"] > 0 for sample in trial["samples"])
    for samples in zip(*(trial["samples"] for trial in trials), strict=True):
        assert len({sample["idsSha256"] for sample in samples}) == 1
PY

rpm -V "$name"
dnf -qy --noautoremove remove "$name"
[[ ! -e $root && ! -e $launcher && ! -e /var/lib/stratotensor-studio ]]
install -m644 "${reports[@]}" /result/
cd /result
sha256sum *.rpm README.md LEGGIMI.md "${reports[@]}" > SHA256SUMS
