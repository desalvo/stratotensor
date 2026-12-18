#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
# Called only by the trusted main documentation publication job.
set -euo pipefail
artifact="$(realpath "${1:?publication artifact directory}")"
source_sha="${2:?source Git SHA}"
run_id="${3:?publication run ID}"
[[ "$source_sha" =~ ^[0-9a-f]{40}$ && "$run_id" =~ ^[0-9]+$ ]]
[[ "$(cat "$artifact/SCREENSHOT-COMMIT")" == "$source_sha" ]]
[[ "$(git rev-parse HEAD)" == "$source_sha" ]]
[[ -z "$(git status --porcelain)" ]]
files=()
for kind in user-guide admin-guide brochure architecture; do
 for lang in en it; do
  f="StratoTensor-0.1.0-$kind.$lang.pdf"
  [[ -f "$artifact/$f" && ! -L "$artifact/$f" ]]
  [[ "$(head -c 5 "$artifact/$f")" == "%PDF-" ]]
  [[ "$(stat -c %s "$artifact/$f")" -le 16777216 ]]
  files+=("$f")
 done
done
# No stale publication; don't overwrite advances to main.
remote_tip="$(git ls-remote --exit-code origin refs/heads/main | cut -f1)"
if [[ "$remote_tip" != "$source_sha" ]]; then
 echo "Main changed; skipping superseded PDF publication."
 exit 0
fi
branch="docs-pdf/$run_id"
git switch -c "$branch" "$source_sha"
dest=docs/manuals/pdf
mkdir -p "$dest"
for f in "${files[@]}"; do cp -- "$artifact/$f" "$dest/$f"; done
test -s "$artifact/ARCHITECTURE-SOURCES.json"
cp -- "$artifact/ARCHITECTURE-SOURCES.json" "$dest/ARCHITECTURE-SOURCES.json"
printf '%s\n' "$source_sha" > "$dest/SCREENSHOT-COMMIT"
(
 cd "$dest"
 sha256sum "${files[@]}" > SHA256SUMS
 sha256sum --check SHA256SUMS
 cat > README.md <<EOF
# StratoTensor 0.1.0 — PDF publications

Development preview, not a release candidate. Rendered from source commit \`$source_sha\`.

| Publication | English | Italiano |
|---|---|---|
| User guide | [PDF](StratoTensor-0.1.0-user-guide.en.pdf) | [PDF](StratoTensor-0.1.0-user-guide.it.pdf) |
| Administrator guide | [PDF](StratoTensor-0.1.0-admin-guide.en.pdf) | [PDF](StratoTensor-0.1.0-admin-guide.it.pdf) |
| Architecture handbook | [PDF](StratoTensor-0.1.0-architecture.en.pdf) | [PDF](StratoTensor-0.1.0-architecture.it.pdf) |
| Product brochure | [PDF](StratoTensor-0.1.0-brochure.en.pdf) | [PDF](StratoTensor-0.1.0-brochure.it.pdf) |

[SHA-256 checksums](SHA256SUMS) · [Capture source commit](SCREENSHOT-COMMIT) · [Editorial sources](../README.md)
EOF
)
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git add -- "$dest"
if git diff --cached --quiet; then echo "PDFs already current."; exit 0; fi
git commit -m "Publish illustrated bilingual PDF manuals and brochures"
# Staging branch is intentionally temporary; merge, not a force push.
git push origin "HEAD:refs/heads/$branch"
git switch --detach "$source_sha"
git merge --no-ff "$branch" -m "Merge verified PDF documentation preview"
git push origin HEAD:refs/heads/main
[[ "$(git ls-remote --exit-code origin refs/heads/main | cut -f1)" == "$(git rev-parse HEAD)" ]]
git push origin --delete "$branch"
