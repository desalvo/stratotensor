#!/bin/sh
# SPDX-License-Identifier: EUPL-1.2
set -eu
cd "$(dirname "$0")"
if [ "$(uname -s)" = Darwin ]; then
    PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
    export PATH
fi
exec python3 -IB trial.py "$@"
