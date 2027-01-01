#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Disposable Rocky 10 builder only. Mount the checkout read-only at /src.
set -euo pipefail
umask 022
[[ -f /.dockerenv && -f /etc/rocky-release && $(uname -m) == x86_64 ]]
[[ $1 =~ ^[0-9]+$ && $2 =~ ^[0-9a-f]{40}$ ]]
cd /src
dnf -qy install rpm-build python3 git-core gcc-c++ make cmake binutils tar gzip
[[ $(git -c safe.directory=/src rev-parse HEAD) == "$2" ]]
[[ $(git -c safe.directory=/src/out/llama.cpp -C out/llama.cpp rev-parse HEAD) == ce8635e3eeda898d63529232e5c8da116b92b875 ]]

top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
kit=$top/fieldkit
root=$kit/payload
workers=$top/workers
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS} "$workers" "$kit/licenses"
mkdir -p "$root"/{bin/x86_64,tools,benchmarks/{qwen,fieldkit},plugins/{ggml-hip,llamacpp-hip,native-hip}}
install -m755 packaging/fieldkit/stratotensor-rc21-bench "$kit/"
install -m644 packaging/fieldkit/{README,LEGGIMI}.md "$kit/"
install -m644 LICENSE "$kit/licenses/"
printf '%s\n' "$2" > "$root/COMMIT"
install -m755 build/strato-{devices,decode,packed-bench} "$root/bin/x86_64/"
install -m755 rust/strato-model/target/release/strato-{tokenize,export-decoder} "$root/bin/x86_64/"
for file in tools/*.py; do
    case "$file" in tools/generate-*|tools/render-*) continue ;; esac
    install -m644 "$file" "$root/tools/"
done
install -m644 benchmarks/xdna_pair.py "$root/benchmarks/"
install -m644 benchmarks/qwen/{cpu_scaling,local_gguf,native_cooperation}.py "$root/benchmarks/qwen/"
install -m644 benchmarks/fieldkit/*.py "$root/benchmarks/fieldkit/"
install -Dm644 tools/lemonade_worker.py "$root/plugins/npu-lemonade/worker.py"
echo '{"protocol":1,"id":"npu-lemonade","completion":"bound-v1"}' > "$root/plugins/npu-lemonade/plugin.json"

# Reuse both pinned worker recipes without installing any Studio packages.
bash rpm/build-llama-hip.sh "$workers"
bash rpm/build-provider.sh "$workers"
install -m644 "$workers"/{llama-LICENSE,llama-notices.tar.gz} "$kit/licenses/"
install -m755 "$workers/llama-server" "$root/"
install -m755 "$workers/llama-server-hip" "$root/plugins/llamacpp-hip/"
install -m755 "$workers/strato-ggml" "$root/plugins/ggml-hip/"
for arch in gfx1151 gfx1103; do
    mkdir "$root/plugins/native-hip/$arch"
    install -m755 "$workers/$arch"/{bench,decoder} "$root/plugins/native-hip/$arch/"
done
for binary in "$root"/plugins/{native-hip/*/{bench,decoder},ggml-hip/strato-ggml,llamacpp-hip/llama-server-hip}; do
    LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 ldd "$binary" > "$top/linked"
    grep -F libamdhip64 "$top/linked"
    if grep -F 'not found' "$top/linked"; then exit 1; fi
done
python3 -IB - "$root/plugins" <<'PY'
import json
from pathlib import Path
import sys

for name in ("native-hip", "ggml-hip", "llamacpp-hip"):
    direct = name == "ggml-hip"
    manifest = dict(protocol=1, id=name, architectures=["gfx1151", "gfx1103"],
                    qwen4MoE=direct, textDraft=direct, draftReplay=direct)
    (Path(sys.argv[1]) / name / "plugin.json").write_text(json.dumps(manifest) + "\n")
PY

tar -C "$top" -czf "$top/SOURCES/fieldkit.tar.gz" fieldkit
rpmbuild -bb --define "_topdir $top" --define "sequence $1" packaging/fieldkit/stratotensor-rc21.spec
pkg=("$top"/RPMS/x86_64/stratotensor-rc21-*.rpm)
[[ ${#pkg[@]} == 1 ]]
rpm -K "${pkg[0]}"
install -m644 "${pkg[0]}" "$kit"/{README,LEGGIMI}.md /result/
cd /result
sha256sum *.rpm README.md LEGGIMI.md > SHA256SUMS
