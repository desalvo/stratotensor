#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Fail before building if a runner label resolves to a different toolchain.
set -euo pipefail
test "$(uname -m)" = arm64
version=$(xcodebuild -version)
printf '%s\n' "$version"
[[ ${version%%$'\n'*} =~ ^Xcode\ 27(\.[0-9]+){0,2}$ ]] || {
    echo 'Expected Xcode 27 on Apple Silicon' >&2
    exit 1
}
test "$#" -gt 0
for platform in "$@"; do
    case "$platform" in
        macosx|iphoneos|iphonesimulator) ;;
        *) echo "Unsupported SDK" >&2; exit 1 ;;
    esac
    sdk=$(xcrun --sdk "$platform" --show-sdk-version)
    printf '%s SDK %s\n' "$platform" "$sdk"
    [[ $sdk =~ ^27(\.[0-9]+){0,2}$ ]] || exit 1
done
