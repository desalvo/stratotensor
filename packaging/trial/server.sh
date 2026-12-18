#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
umask 077
cd "$(dirname "$0")"
action=${1:-run}
backend=${2:-cpu}
[[ $(uname -s) == Linux && $EUID -ne 0 ]] || { echo "Use a regular Linux account." >&2; exit 1; }
case "$action" in run|test|install) ;; *) echo "Use run, test or install" >&2; exit 2;; esac
case "$backend" in cpu|hip) ;; *) echo "Choose cpu or hip" >&2; exit 2;; esac
unit="$HOME/.config/systemd/user/stratotensor-trial.service"
target="$HOME/.local/opt/stratotensor-trial"
if [[ $action == install ]]; then
    systemctl --user show-environment >/dev/null || { echo "No systemd user session. Use ./server.sh run $backend" >&2; exit 1; }
    for path in "$unit" "$target"; do
        [[ ! -e $path && ! -L $path ]] || { echo "Already installed at $path. Refusing to overwrite." >&2; exit 1; }
    done
fi
if [[ $backend == hip ]]; then
    [[ -c /dev/kfd && -r /dev/kfd && -w /dev/kfd ]] || { echo "Missing read/write access to /dev/kfd inside the container" >&2; exit 1; }
    render=false
    for dev in /dev/dri/renderD*; do
        if [[ -c $dev && -r $dev && -w $dev ]]; then render=true; break; fi
    done
    "$render" || { echo "No accessible DRM render node in this container" >&2; exit 1; }
    rocm=${ROCM_PATH:-/opt/rocm}
    [[ -x "$rocm/llvm/bin/clang++" ]] || { echo "ROCm SDK missing at $rocm. Check ROCM_PATH" >&2; exit 1; }
    build=$(mktemp -d)
    trap 'rm -rf -- "$build"' EXIT
    cmake -S native -B "$build" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
        -DSTRATO_ENABLE_HIP=ON -DCMAKE_HIP_ARCHITECTURES=gfx1151 \
        -DCMAKE_HIP_COMPILER="$rocm/llvm/bin/clang++" -DCMAKE_HIP_COMPILER_ROCM_ROOT="$rocm" \
        -DCMAKE_PREFIX_PATH="$rocm" -DCMAKE_BUILD_RPATH="$rocm/lib"
    cmake --build "$build" --parallel 2 --target strato-decode-hip strato-hip-bench
    "$build/strato-hip-bench" 0 512
    install -m 755 "$build/strato-decode-hip" bin/strato-decode-hip
    rm -rf -- "$build"
    trap - EXIT
fi
if [[ $action == run ]]; then
    exec ./Start.command --no-browser --backend "$backend" --download
fi
./Start.command --self-test --backend "$backend" --download
[[ $action == install ]] || exit 0
./Start.command --initialize --backend "$backend"
mkdir -p "$(dirname "$target")" "$(dirname "$unit")"
mkdir "$target"
cp -R bin apps docs tools COMMIT LICENSE trial.py Start.command "$target/"
sed "s/@BACKEND@/$backend/" stratotensor-trial.service.in > "$unit"
systemctl --user daemon-reload
systemctl --user enable --now stratotensor-trial.service
for attempt in {1..60}; do
    if systemctl --user is-active --quiet stratotensor-trial.service && \
       curl -q --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8765/web/ 2>/dev/null | grep 'data-login' >/dev/null; then
        echo "Studio ready on http://127.0.0.1:8765/web/"
        exit 0
    fi
    sleep 1
done
echo "Check journalctl --user -u stratotensor-trial.service" >&2
exit 1
