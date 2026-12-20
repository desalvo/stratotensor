#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run only in the temporary builder. First finish the unmodified reference.
set -euo pipefail
cmake --build build --parallel 3 --target llama-server
sha256sum build/bin/llama-server > reference.sha256
dir=source/ggml/src/ggml-cuda
echo "0992cbbe004a370d4f699b2144e7f673b594182657cf813053bad900cda14937  $dir/argmax.cu" | sha256sum -c -
mv "$dir/argmax.cu" "$dir/strato_original_argmax.inc"
cp /src/include/strato/ggml_greedy.hpp "$dir/strato_greedy.hpp"
cp /src/src/ggml_greedy.cu "$dir/argmax.cu"
cmake --build build --parallel 3 --target strato-ggml
sha256sum -c reference.sha256
