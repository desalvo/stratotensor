#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
tag=server-packages-early
mkdir -p incoming site/early-release/dnf
dest=site/early-release/dnf
# Restore only previously signed packages. Verify them against the configured key before indexing.
# An API error is not an empty repository. Ignore incomplete release uploads.
assets=$(gh release view "$tag" --json assets --jq '.assets[] | select(.state=="uploaded" and .size>0) | .name')
previous=$(printf '%s\n' "$assets" | sed -nE '/^dnf-el10-[0-9]+-[0-9]+\.(tar\.gz|json)$/p' | sort -V | tail -1)
# A feed-only push may rotate the verified snapshot, never recover an
# unrelated newer Studio build or bootstrap from unsigned release assets.
if [[ ${GITHUB_EVENT_NAME:-} == push && -n ${GITHUB_EVENT_PATH:-} ]]; then
  message=$(jq -er '.head_commit.message' "$GITHUB_EVENT_PATH")
  if [[ "$message" == *'[feed-only]'* ]]; then
    [[ "$previous" == *.json && -z "${SOURCE_RUN:-}" && -z "${BUILD:-}" ]]
    RESTORE_ONLY=1
  fi
fi
if [[ -n "$previous" ]]; then
  gh release download "$tag" -p "$previous" -D restored
  if [[ "$previous" == *.json ]]; then
    id=${previous#dnf-el10-}
    id=${id%%-*}
    digest=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$id/jobs" --jq '.jobs[] | select(.conclusion=="success" and (.name | startswith("Archive SHA256 "))) | .name' | cut -d' ' -f3)
    [[ "$digest" =~ ^[0-9a-f]{64}$ ]]
    python3 -IB "$(dirname "$0")/snapshot.py" restore "restored/$previous" "$digest" verified-feed
    cp verified-feed/early-release/dnf/*.rpm "$dest/"
  else
    python3 - "restored/$previous" <<'PY'
import re,sys,tarfile
from pathlib import Path
with tarfile.open(sys.argv[1]) as archive:
    for member in archive:
        if member.isfile() and re.fullmatch(r'early-release/dnf/stratotensor-[a-z0-9._-]+\.rpm',member.name):
            Path('site',member.name).write_bytes(archive.extractfile(member).read())
PY
  fi
  test -s "$dest/stratotensor-release-early-1-1.el10.noarch.rpm"
fi
if [[ ${RESTORE_ONLY:-} == 1 ]]; then
  [[ -n "$previous" && -z "${SOURCE_RUN:-}" ]]
  exit 0
fi
# Restoring an existing snapshot must never bring expired builds back.
# The historical seeds are only for a first bootstrap without a snapshot.
if [[ -z "$previous" ]]; then
  # Reviewed initial assets. Future builds come only from the successful main workflow.
  for n in 2 3; do
    file=stratotensor-studio-server-0.1.0-0.early.$n.el10.x86_64.rpm
    if [[ ! -f "$dest/$file" ]]; then
      gh release download "$tag" -p "$file" -D incoming
      case "$n" in
        2) digest=e89195104fa1ef8c00d3015178bdd589a977b71bed8c2cfc3b9921194ab75dc3 ;;
        3) digest=c7df087c62d40656e84dd20f457ca1563a49bd09bdb25dc4ffa270308fbc3ea2 ;;
      esac
      echo "$digest  incoming/$file" | sha256sum -c -
    fi
  done
  # Recover the exact successful build that first shipped all seven adapters.
  # Still compare every artifact to its release asset before signing. Stop using
  # the historical run as soon as the signed snapshot contains this version.
  if [[ -z "${SOURCE_RUN:-}" && ! -f "$dest/stratotensor-studio-server-0.1.0-0.early.34.el10.x86_64.rpm" ]]; then
    SOURCE_RUN=50547724741
    BUILD=34
    gh api "repos/$GITHUB_REPOSITORY/actions/runs/$SOURCE_RUN" | jq -e '
      .conclusion == "success" and .event == "push" and .head_branch == "main" and
      .head_repository.full_name == "desalvo/stratotensor" and .run_number == 34 and
      .workflow_id == 459598095 and .head_sha == "ae9bf8764e4c6f8a84c7f799e7862d16408c20b9"'
  fi
fi
# A signing-only push can recover the latest successful Studio build after
# an archive timeout. Never reintroduce a superseded build or trust a tag alone.
if [[ -n "$previous" && -z "${SOURCE_RUN:-}" && "${GITHUB_EVENT_NAME:-}" == push ]]; then
  newest=$(find "$dest" -name 'stratotensor-studio-server-*.rpm' -printf '%f\n' |
    sed -nE 's/^.*\.early\.([0-9]+)(\.(rc1[1-9]|rc2[01]))?\.el10\.x86_64\.rpm$/\1/p' | sort -n | tail -1)
  [[ "$newest" =~ ^[0-9]+$ ]]
  run=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/studio-rpm.yml/runs?branch=main&event=push&status=success&per_page=1" |
    jq -er --arg repo "$GITHUB_REPOSITORY" '.workflow_runs[0] |
      select(.workflow_id == 459598095 and .conclusion == "success" and .event == "push" and
             .head_branch == "main" and .head_repository.full_name == $repo) |
      [.id,.run_number] | @tsv')
  read -r candidate number <<< "$run"
  [[ "$candidate" =~ ^[0-9]+$ && "$number" =~ ^[0-9]+$ ]]
  if (( number > newest )); then
    SOURCE_RUN=$candidate
    BUILD=$number
    echo "Recovering verified Studio early.$BUILD from run $SOURCE_RUN"
  fi
fi
if [[ -n "${SOURCE_RUN:-}" ]]; then
  [[ "$SOURCE_RUN" =~ ^[0-9]+$ && "$BUILD" =~ ^[0-9]+$ ]]
  names=(studio-server)
  gh run download "$SOURCE_RUN" -n studio-server-el10-x86_64 -D verified
  if compgen -G 'verified/stratotensor-plugin-native-hip-*.rpm' >/dev/null; then
    gh run download "$SOURCE_RUN" -n studio-cuda-el10-x86_64 -D cuda
    cp cuda/*.rpm verified/
    names+=(plugin-{native,llamacpp}-{hip,cuda} plugin-npu-lemonade)
    if compgen -G 'verified/stratotensor-plugin-ggml-hip-*.rpm' >/dev/null; then
      names+=(plugin-ggml-{hip,cuda})
    fi
  fi
  if compgen -G 'verified/stratotensor-plugin-searxng-*.rpm' >/dev/null; then
    names+=(plugin-searxng)
  fi
  gh release download "$tag" -p "*-*.early.$BUILD.el10.x86_64.rpm" -D published
  for name in "${names[@]}"; do
    file="stratotensor-$name-0.1.0-0.early.$BUILD.el10.x86_64.rpm"
    cmp "verified/$file" "published/$file"
    if [[ ! -f "$dest/$file" ]]; then cp "verified/$file" incoming/; fi
  done
  # The first integrated build and all successors include the independently
  # tested Lemonade RPM in the same Studio artifact and release.
  lemonade="stratotensor-lemonade-server-2026.51.5-1.early.$BUILD.el10.x86_64.rpm"
  if [[ -f "verified/$lemonade" ]]; then
    cmp "verified/$lemonade" "published/$lemonade"
    if [[ ! -f "$dest/$lemonade" ]]; then cp "verified/$lemonade" incoming/; fi
  fi
fi
