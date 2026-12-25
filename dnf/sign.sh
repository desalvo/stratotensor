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
if [[ ! -f "$dest/stratotensor-release-early-1-2.el10.noarch.rpm" ]]; then
  top="$RUNNER_TEMP/rpm-release-v2"
  mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
  sed 's/,stratotensor-lemonade-server,stratotensor-plugin-searxng$//' dnf/stratotensor-early.repo > "$top/SOURCES/stratotensor-early.repo"
  sed 's/^Release: 4.el10$/Release: 2.el10/' dnf/stratotensor-release-early.spec > "$top/SPECS/release.spec"
  cp "$base/$key" LICENSE "$top/SOURCES/"
  rpmbuild -bb --define "_topdir $top" "$top/SPECS/release.spec"
  cp "$top/RPMS/noarch/stratotensor-release-early-1-2.el10.noarch.rpm" incoming/
fi
if [[ ! -f "$dest/stratotensor-release-early-1-3.el10.noarch.rpm" ]] &&
   { compgen -G 'incoming/stratotensor-lemonade-server-*.rpm' >/dev/null ||
     compgen -G "$dest/stratotensor-lemonade-server-*.rpm" >/dev/null; }; then
  top="$RUNNER_TEMP/rpm-release"
  mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
  sed 's/,stratotensor-plugin-searxng$//' dnf/stratotensor-early.repo > "$top/SOURCES/stratotensor-early.repo"
  sed 's/^Release: 4.el10$/Release: 3.el10/' dnf/stratotensor-release-early.spec > "$top/SPECS/release.spec"
  cp "$base/$key" LICENSE "$top/SOURCES/"
  rpmbuild -bb --define "_topdir $top" "$top/SPECS/release.spec"
  cp "$top/RPMS/noarch/stratotensor-release-early-1-3.el10.noarch.rpm" incoming/
fi
if [[ ! -f "$dest/stratotensor-release-early-1-4.el10.noarch.rpm" ]] &&
   { compgen -G 'incoming/stratotensor-plugin-searxng-*.rpm' >/dev/null ||
     compgen -G "$dest/stratotensor-plugin-searxng-*.rpm" >/dev/null; }; then
  top="$RUNNER_TEMP/rpm-release-v4"
  mkdir -p "$top"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
  cp dnf/stratotensor-early.repo "$base/$key" LICENSE "$top/SOURCES/"
  rpmbuild -bb --define "_topdir $top" dnf/stratotensor-release-early.spec
  cp "$top/RPMS/noarch/stratotensor-release-early-1-4.el10.noarch.rpm" incoming/
fi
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
