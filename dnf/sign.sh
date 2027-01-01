#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
set -euo pipefail
umask 077
export GNUPGHOME
GNUPGHOME=$(mktemp -d)
trap 'gpgconf --kill all || :; rm -rf "$GNUPGHOME"' EXIT
[[ -n "${PRIVATE_KEY:-}" ]] || { echo "::error::Missing STRATO_REPO_GPG_PRIVATE_KEY in release-signing"; exit 1; }
fingerprint=$(printf '%s' "${FINGERPRINT:-}" | tr -d '[:space:]' | tr a-f A-F)
[[ "$fingerprint" =~ ^[A-F0-9]{40}$ ]] || { echo "::error::Expected full STRATO_REPO_GPG_FINGERPRINT in release-signing"; exit 1; }
printf '%s\n' "${PASSPHRASE:-}" > "$GNUPGHOME/pass"
printf '%s\n' "$PRIVATE_KEY" > "$GNUPGHOME/key"
unset PRIVATE_KEY PASSPHRASE
gpg --batch --quiet --import "$GNUPGHOME/key"
rm "$GNUPGHOME/key"
gpg --batch --with-colons --list-secret-keys "$fingerprint" | awk -F: '$1=="fpr"{print $10}' | grep -Fxq "$fingerprint" || { echo "::error::Signing key fingerprint mismatch"; exit 1; }
cat > "$GNUPGHOME/signer" <<'SH'
#!/bin/sh
exec /usr/bin/gpg --batch --pinentry-mode loopback --passphrase-file "$GNUPGHOME/pass" "$@"
SH
chmod 700 "$GNUPGHOME/signer"
base=site/early-release
dest=$base/dnf
key=RPM-GPG-KEY-stratotensor-early
gpg --batch --armor --export "$fingerprint" > "$base/$key"
test -s "$base/$key"
if [[ "$fingerprint" == E75546DC4FA8BFBFFFF915FBF29DD42FB7AF229E ]]; then
  echo "f25e32fd50213b2b5f10f8d96534982d1f7c5209212fde2345f116fbcaf9fd46  $base/$key" | sha256sum -c -
fi
printf '%s\n' "$fingerprint" > "$base/fingerprint.txt"
db=$GNUPGHOME/rpmdb
rpm --dbpath "$db" --import "$base/$key"
verify(){
  local result
  result=$(rpmkeys --dbpath "$db" --checksig --verbose "$1")
  grep -qi 'signature.*: OK' <<<"$result"
}
shopt -s nullglob
for f in "$dest"/*.rpm; do verify "$f"; done
bootstrap=stratotensor-release-early-1-1.el10.noarch.rpm
# Keep the SHA-pinned bootstrap URL immutable. Existing clients can already
# see the release package, so use it to deliver the revised package filter.
test -f "$dest/$bootstrap"
echo "59de2756078d110ac16a0f74593f57662bb7bb37bbcd2821bc546fcde2bce123  $dest/$bootstrap" | sha256sum -c -
# Never expose a new dependency via the bootstrap upgrade until a tested
# Lemonade RPM is included in this signed snapshot. Preserve version 1-2.
release_package() {
  local revision=$1 top="$RUNNER_TEMP/rpm-release-v$1"
  local rpm="stratotensor-release-early-1-$1.el10.noarch.rpm"
  if [[ -f "$dest/$rpm" ]]; then return; fi
  mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
  # Preserve older allowlists for clients installing the pinned bootstrap.
  sed "$2" dnf/stratotensor-early.repo > "$top/SOURCES/stratotensor-early.repo"
  sed "s/^Release: 15.el10$/Release: $revision.el10/" dnf/stratotensor-release-early.spec > "$top/SPECS/release.spec"
  cp "$base/$key" LICENSE "$top/SOURCES/"
  rpmbuild -bb --define "_topdir $top" "$top/SPECS/release.spec"
  cp "$top/RPMS/noarch/$rpm" incoming/
}
present() {
  compgen -G "incoming/$1-*.rpm" >/dev/null || compgen -G "$dest/$1-*.rpm" >/dev/null
}
release_package 2 's/,stratotensor-lemonade-server,.*$//'
if present stratotensor-lemonade-server; then release_package 3 's/,stratotensor-plugin-searxng,.*$//'; fi
if present stratotensor-plugin-searxng; then release_package 4 's/,stratotensor-rc11,.*$//'; fi
if present stratotensor-rc11; then release_package 5 's/,stratotensor-rc12,.*$//'; fi
if present stratotensor-rc12; then release_package 6 's/,stratotensor-rc13,.*$//'; fi
if present stratotensor-rc13; then release_package 7 's/,stratotensor-rc14,.*$//'; fi
if present stratotensor-rc14; then release_package 8 's/,stratotensor-rc15,.*$//'; fi
if present stratotensor-rc15; then release_package 9 's/,stratotensor-rc16,.*$//'; fi
if present stratotensor-rc16; then release_package 10 's/,stratotensor-rc17,.*$//'; fi
if present stratotensor-rc17; then release_package 11 's/,stratotensor-rc18,.*$//'; fi
if present stratotensor-rc18; then release_package 12 's/,stratotensor-rc19,.*$//'; fi
if present stratotensor-rc19; then release_package 13 's/,stratotensor-rc20,.*$//'; fi
if present stratotensor-rc20; then release_package 14 's/,stratotensor-rc21$//'; fi
if present stratotensor-rc21; then release_package 15 ''; fi
for f in incoming/*.rpm; do
  [[ "$(rpm -qp --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm' "$f")" == "${f##*/}" ]]
  rpmsign --define "_gpg_name $fingerprint" --define "__gpg $GNUPGHOME/signer" \
    --define "_gpg_digest_algo sha256" --addsign "$f"
  verify "$f"
  mv "$f" "$dest/"
done
python3 -IB dnf/retention.py early-release "$dest"
createrepo_c --checksum sha256 "$dest"
sign(){
  "$GNUPGHOME/signer" --local-user "$fingerprint" --armor --detach-sign "$1"
  gpg --batch --verify "$1.asc" "$1"
}
sign "$dest/repodata/repomd.xml"
cp "$dest/$bootstrap" "$base/stratotensor-release-early.rpm"
(cd "$base"; sha256sum "$key" fingerprint.txt stratotensor-release-early.rpm dnf/*.rpm dnf/repodata/* > SHA256SUMS)
sign "$base/SHA256SUMS"
chmod -R u=rwX,go=rX site
