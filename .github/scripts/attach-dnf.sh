#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Pages publishes a complete tree. Restore the last tested feed on every docs deploy.
set -euo pipefail
id=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/early-dnf.yml/runs?branch=main&status=success&per_page=1" --jq '.workflow_runs[0].id // empty')
if [[ -z "$id" ]]; then
  [[ "$GITHUB_EVENT_NAME" != workflow_run ]]
  count=$(gh release view server-packages-early --json assets --jq '[.assets[] | select(.name | startswith("dnf-el10-"))] | length')
  [[ "$count" == 0 ]] || exit 1
  echo 'No signed channel yet. Publishing documentation only.'
  exit 0
fi
[[ "$id" =~ ^[0-9]+$ ]]
digest=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$id/jobs" --jq '.jobs[] | select(.conclusion=="success" and (.name | startswith("Archive SHA256 "))) | .name' | cut -d' ' -f3)
[[ "$digest" =~ ^[0-9a-f]{64}$ ]]
gh release download server-packages-early -p "dnf-el10-$id-*" -D feed
if compgen -G "feed/dnf-el10-$id-*.json" >/dev/null; then
  snapshot=$(ls -1v feed/dnf-el10-"$id"-*.json | tail -1)
  python3 -IB dnf/snapshot.py restore "$snapshot" "$digest" assembled
  mv assembled/early-release feed/
  cd feed
else
cd feed
snapshot=$(ls -1v dnf-el10-*.tar.gz | tail -1)
echo "$digest  $snapshot" | sha256sum -c -
python3 - "$snapshot" <<'PY'
import sys,tarfile
with tarfile.open(sys.argv[1]) as archive:
    for m in archive:
        if not (m.isfile() or m.isdir()) or m.name.split('/')[0]!='early-release' or '..' in m.name.split('/'):
            raise ValueError('Unexpected archive member')
        archive.extract(m,filter='data')
PY
fi
cd early-release
export GNUPGHOME="$(mktemp -d)"
trap 'gpgconf --kill all || :; rm -rf "$GNUPGHOME"' EXIT
gpg --batch --import RPM-GPG-KEY-stratotensor-early
fpr=$(cat fingerprint.txt)
[[ "$fpr" =~ ^[0-9A-F]{40}$ ]]
gpg --batch --list-keys "$fpr" >/dev/null
gpg --batch --verify SHA256SUMS.asc SHA256SUMS
sha256sum -c SHA256SUMS
gpg --batch --verify dnf/repodata/repomd.xml.asc dnf/repodata/repomd.xml
cd ..
mv early-release ../pages/
# Include manuals, metadata, bootstrap and tar headers in the Pages budget.
# Check before handing anything to the Pages uploader.
bytes=$(tar --format=posix --dereference --hard-dereference -C ../pages -cf - . | wc -c)
echo "Complete Pages archive (bytes): $bytes"
if (( bytes > 1000000000 )); then
  echo "::error::Pages exceeds 1 GB. Review the Early rollback window before publishing."
  exit 1
fi
