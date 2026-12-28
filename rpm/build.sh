#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run in a disposable Rocky Linux 10 build container, after trial/build.py.
set -euo pipefail
cd /src
[[ $1 =~ ^[0-9]+([.]rc11)?$ ]]
dnf -qy install rpm-build python3 nodejs systemd systemd-rpm-macros shadow-utils util-linux-core gcc-c++ make cmake tar gzip
cat /etc/rocky-release
g++ -std=c++17 -Wall -Wextra -Wpedantic -Werror -Iinclude tests/ggml_protocol.cpp -o /tmp/strato-ggml-protocol
/tmp/strato-ggml-protocol | python3 -IB tests/ggml_protocol.py
# Check the host implementation of the exact pipeline header with the
# packaging compiler before starting the longer accelerator builds.
g++ -std=c++20 -O3 -DNDEBUG -ffp-contract=off -Wall -Wextra -Wpedantic -Werror -Iinclude tests/hip_quant.cpp -o /tmp/strato-hip-quant
/tmp/strato-hip-quant
g++ -std=c++20 -O3 -mno-fma -ffp-contract=off -pthread -Wall -Wextra -Wpedantic -Werror -Iinclude tests/kv_cache.cpp -o /tmp/strato-hip-attention
/tmp/strato-hip-attention --measure
top=/tmp/studio-build
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
cp out/StratoTensor-auto-linux-x86_64.tar.gz "$top/SOURCES/studio.tar.gz"
cp rpm/{stratotensor-studio.service,stratotensor-studio,studio.conf,initialize.py} "$top/SOURCES/"
bash rpm/build-llama-hip.sh "$top/SOURCES"
bash rpm/build-provider.sh "$top/SOURCES"
rpmbuild -bb --define "_topdir $top" --define "sequence $1" rpm/stratotensor-studio-server.spec
pkg=$(find "$top/RPMS" -name 'stratotensor-studio-server-*.rpm' -print -quit)
rpm -K "$pkg"
dnf -qy install "$pkg"
root=/usr/libexec/stratotensor-studio
resume=/usr/lib/systemd/system/lemond.service.d/50-stratotensor-resume.conf
test -d "$root/plugins" && test ! -e "$resume"
test -z "$(ls -A "$root/plugins")"
bash rpm/package-plugins.sh hip "$top/SOURCES" "$1"
dnf -qy install /result/stratotensor-plugin-native-hip-*.rpm
test -d "$root/plugins/native-hip"
test ! -e "$root/plugins/llamacpp-hip"
dnf -qy install /result/stratotensor-plugin-llamacpp-hip-*.rpm
test ! -e "$root/plugins/ggml-hip"
dnf -qy install /result/stratotensor-plugin-ggml-hip-*.rpm
rpm -V stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip stratotensor-plugin-ggml-hip
test ! -e "$root/tools/lemonade_worker.py"
cp /src/tools/lemonade_worker.py /src/LICENSE /src/rpm/lemonade.conf /src/rpm/lemond-resume.conf "$top/SOURCES/"
rpmbuild -bb --define "_topdir $top" --define "sequence $1" rpm/npu-lemonade.spec
cp "$top"/RPMS/x86_64/stratotensor-plugin-npu-lemonade-*.rpm /result/
test "$(find /lemonade -maxdepth 1 -name '*.rpm' | wc -l)" = 1
(cd /lemonade && sha256sum --strict -c SHA256SUMS)
if rpm -q stratotensor-lemonade-server; then exit 1; fi
dnf -qy install /result/stratotensor-plugin-npu-lemonade-*.rpm /lemonade/*.rpm
rpm -V stratotensor-plugin-npu-lemonade stratotensor-lemonade-server
grep -Fxq 'LimitMEMLOCK=4G' /usr/lib/systemd/system/lemond.service
grep -Fq 'worker.py --save-npu' "$resume"
grep -Fq 'worker.py --restore-npu' "$resume"
runuser -u lemonade -- /usr/bin/python3 -IB "$root/plugins/npu-lemonade/worker.py" --restore-npu | grep -F 'nothing-saved'
# Check cancellation and reuse against the installed plugin and Studio pipe.
runuser -u stratostudio -- python3 -IB /src/benchmarks/test_draft_pipe.py "$root/tools"
runuser -u stratostudio -- python3 -IB /src/benchmarks/test_xdna_early81.py "$root/tools"
bash /src/packaging/lemonade/test.sh
cp /lemonade/*.rpm /result/
secret=/etc/stratotensor-studio/initial-admin-password
db=/var/lib/stratotensor-studio/.stratotensor-trial/studio/knowledge.sqlite3
test "$(stat -c '%u:%a' "$secret")" = 0:600
test "$(stat -c '%U' "$db")" = stratostudio
test -s "$db"
if runuser -u stratostudio -- test -r "$secret"; then exit 1; fi
before=$(sha256sum "$db" "$secret")
dnf -qy reinstall "$pkg"
test "$before" = "$(sha256sum "$db" "$secret")"
rpm -V stratotensor-studio-server
rpm -ql stratotensor-studio-server | grep /llama-LICENSE$
rpm -ql stratotensor-studio-server | grep /llama-notices.tar.gz$
# Require real linked GPU binaries even on builders with no GPU devices.
rpm -qpR "$pkg" > /tmp/requirements
if grep -Ei 'lib(amdhip|rocblas|hipblas|hsa-runtime)' /tmp/requirements; then exit 1; fi
gpu=$root/plugins
for tool in ggml-hip/strato-ggml llamacpp-hip/llama-server-hip native-hip/{gfx1151,gfx1103}/{bench,decoder}; do
    test -x "$gpu/$tool"
    LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 ldd "$gpu/$tool" | tee /tmp/deps
    grep -q libamdhip64 /tmp/deps
    if grep -q 'not found' /tmp/deps; then exit 1; fi
    case "$tool" in
        */gfx1103/*) grep -aq gfx1103 "$gpu/$tool" ;;
        *) grep -aq gfx1151 "$gpu/$tool" ;;
    esac
done
LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 "$gpu/llamacpp-hip/llama-server-hip" --version
python3 -IB rpm/test_activation.py
runuser -u stratostudio -- /usr/bin/stratotensor-studio --detect
# Prove the policy and the adapter both come from the installed Studio kit.
test -r "$root/tools/chat_weather.py" && test -r "$root/tools/chat_search.py" && test -r "$root/tools/chat_web.py"
runuser -u stratostudio -- python3 -IB /src/tests/test_chat_web.py "$root/tools"
runuser -u stratostudio -- python3 -IB /src/tests/test_training.py "$root/tools"
# Exercise both scheduling orders against the installed HTTP service without accelerators.
runuser -u stratostudio -- python3 -IB /src/tests/test_studio_bundled.py "$root/tools" -k PairedChat -k draft_deadline
runuser -u stratostudio -- env LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 python3 -IB tests/ggml_direct.py "$gpu/ggml-hip/strato-ggml" "$root/tools"
runuser -u stratostudio -- env LD_LIBRARY_PATH=/opt/rocm/lib:/opt/rocm/lib64 python3 -IB rpm/check_qwen4.py "$gpu/ggml-hip/strato-ggml" "$root/tools"
# Daemon is deliberately absent in this image. The packaged supervisor
# must drop privileges, discover the actual plugin and return no timing claim.
status=0
python3 -IB "$root/tools/xdna_pair.py" --pair-moe > /tmp/xdna.json || status=$?
test "$status" = 2
python3 -IB -c 'import json,sys
r=json.load(sys.stdin)
assert r["status"]=="incomplete" and r["npu"]["plugin"]
assert r["npu"]["reason"]=="daemon-or-catalog" and not r["rows"]' < /tmp/xdna.json
status=0
python3 -IB "$root/tools/xdna_pair.py" --preflight > /tmp/xdna-preflight.json || status=$?
test "$status" = 2
python3 -IB -c 'import json,sys
r=json.load(sys.stdin)
assert r["status"]=="incomplete" and r["npu"]["reason"]=="daemon-or-catalog"
assert not r["rows"] and "gpu" not in r' < /tmp/xdna-preflight.json
# No weights are installed in the image. Verify GPU-only diagnostics as
# stratostudio even without lemond or an AMD device on the build runner.
status=0
python3 -IB "$root/tools/xdna_pair.py" --check-moe > /tmp/xdna-budget.json || status=$?
test "$status" = 2
python3 -IB -c 'import json,sys
r=json.load(sys.stdin)
assert r["status"]=="incomplete" and r["stage"]=="gpu-ready"
assert r["gpu"]["reason"]=="missing-weights" and not r["gpu"]["ready"]
assert "npu" not in r and not r["rows"]' < /tmp/xdna-budget.json
echo "Verified isolated XDNA preflight without a running daemon"
runuser -u stratostudio -- python3 -IB rpm/verify.py < "$secret"
rm "$secret"
/usr/bin/python3 -IB /usr/libexec/stratotensor-studio/initialize.py
test ! -e "$secret"
echo "Verified automatic initialization, reinstall and credential removal"
dnf -qy --noautoremove remove stratotensor-plugin-ggml-hip stratotensor-plugin-npu-lemonade stratotensor-plugin-native-hip stratotensor-plugin-llamacpp-hip
rpm -V stratotensor-studio-server
test ! -e "$resume"
test -z "$(ls -A "$root/plugins")"
report=$(mktemp)
status=0
runuser -u stratostudio -- /usr/bin/stratotensor-studio --hip-check quick > "$report" || status=$?
test "$status" = 2
python3 -I -c 'import json,sys
report=json.load(sys.stdin)
assert report["status"]=="incomplete" and report["stage"]=="plugin" and not report["rows"]' < "$report"
rm "$report"
echo "Verified offline HIP diagnostic after plugin removal"
test "$(find /src/search -maxdepth 1 -name '*.rpm' | wc -l)" = 1
dnf -qy install /src/search/stratotensor-plugin-searxng-*.rpm
rpm -V stratotensor-plugin-searxng
runuser -u stratostudio -- python3 -IB -c 'import sys; sys.path.insert(0,"/usr/libexec/stratotensor-studio/tools"); import internal_search; assert internal_search.status()["ready"]'
dnf -qy --noautoremove remove stratotensor-plugin-searxng
test ! -e /usr/libexec/stratotensor-searxng
rpm -V stratotensor-studio-server
cp /src/search/stratotensor-plugin-searxng-*.rpm /result/
cp "$pkg" /result/
cd /result
sha256sum *.rpm > SHA256SUMS
