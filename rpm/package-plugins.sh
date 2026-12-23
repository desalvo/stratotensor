#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
api=$1
out=$2
number=$3
top=$(mktemp -d)
trap 'rm -rf "$top"' EXIT
mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
case "$api" in
    hip) targets=(gfx1151 gfx1103) ;;
    cuda) targets=(sm_86 sm_89 sm_120) ;;
    *) exit 1 ;;
esac
for engine in native llamacpp ggml; do
    stage="$top/plugin"
    mkdir -p "$stage"/{payload,licenses}
    if [[ $engine == native ]]; then
        cp /src/LICENSE "$stage/licenses/"
        for arch in "${targets[@]}"; do
            mkdir "$stage/payload/$arch"
            install -m755 "$out/$arch"/{bench,decoder} "$stage/payload/$arch/"
        done
    else
        if [[ $engine == ggml ]]; then
            install -m755 "$out/strato-ggml" "$stage/payload/"
            cp /src/LICENSE "$stage/licenses/LICENSE-StratoTensor"
        else
            install -m755 "$out/llama-server-$api" "$stage/payload/"
        fi
        cp /src/out/llama.cpp/LICENSE "$stage/licenses/"
        tar -C /src/out/llama.cpp -czf "$stage/licenses/llama-notices.tar.gz" LICENSE vendor
    fi
    python3 -c 'import json,sys; print(json.dumps(dict(protocol=1,id=sys.argv[1],architectures=sys.argv[2:],qwen4MoE=sys.argv[1].startswith("ggml-"),textDraft=sys.argv[1]=="ggml-hip",draftReplay=sys.argv[1]=="ggml-hip")))' \
        "$engine-$api" "${targets[@]}" > "$stage/payload/plugin.json"
    tar -C "$top" -czf "$top/SOURCES/plugin.tar.gz" plugin
    rpmbuild -bb --define "_topdir $top" --define "sequence $number" \
        --define "engine $engine" --define "backend $api" /src/rpm/gpu-plugin.spec
    rm -rf "$stage"
    pkg=( "$top"/RPMS/x86_64/stratotensor-plugin-"$engine-$api"-*.rpm )
    rpm -qpR "${pkg[0]}"
    cp "${pkg[0]}" /result/
done
