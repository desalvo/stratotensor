#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run only on the owner's trusted workstation. No private-key files are created.
set -euo pipefail
set +x
repo=desalvo/stratotensor
env_name=release-signing
export GH_HOST=github.com
gh auth status --hostname github.com >/dev/null
selector=${1:-stratotensor}
keys=$(gpg --batch --with-colons --list-secret-keys -- "$selector" |
  awk -F: '$1=="sec"{primary=1; next} primary && $1=="fpr"{print $10; primary=0}')
if [[ ! "$keys" =~ ^[A-F0-9]{40}$ ]]; then
  echo "Expected exactly one dedicated key. Pass its full fingerprint." >&2
  exit 1
fi
gpg --list-secret-keys --fingerprint "$keys"
read -r -p "Configure and run early signing for $repo / $env_name? [y/N] " answer
[[ "$answer" == y || "$answer" == Y ]] || exit 1
key=$(gpg --armor --export-secret-keys "$keys")
[[ "$key" == "-----BEGIN PGP PRIVATE KEY BLOCK-----"* && "$key" == *"-----END PGP PRIVATE KEY BLOCK-----" ]] || exit 1
printf '%s\n' "$key" | gh secret set STRATO_REPO_GPG_PRIVATE_KEY --repo "$repo" --env "$env_name"
unset key
gh variable set STRATO_REPO_GPG_FINGERPRINT --repo "$repo" --env "$env_name" --body "$keys"
printf 'Fingerprint: %s\n' "$keys"
gh workflow run early-dnf.yml --repo "$repo" --ref main
