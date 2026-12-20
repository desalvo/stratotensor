#!/usr/bin/env bash
# SPDX-License-Identifier: EUPL-1.2
# Stage signed early metadata and optionally a reviewed stable RPM directory. No deployment.
retention="$(dirname "$(realpath "$0")")/../../dnf/retention.py"
set -euo pipefail
export LC_ALL=C
input="$(realpath "${1:?package directory}")"
site="$(realpath -m "${2:?new staging directory}")"
fingerprint="${STRATO_REPO_GPG_FINGERPRINT:?Set exact trusted signing fingerprint}"
[[ "$fingerprint" =~ ^[A-Fa-f0-9]{40}$ ]]
test ! -e "$site"
mkdir -p "$site/early-release/apt/pool/main" "$site/early-release/dnf" "$site/stable"
shopt -s nullglob
debs=("$input"/*.deb)
rpms=("$input"/*.rpm)
(( ${#debs[@]} > 0 && ${#rpms[@]} > 0 ))
for f in "${debs[@]}"; do
  [[ "$(dpkg-deb -f "$f" Version)" == *~early.* ]]
  cp -- "$f" "$site/early-release/apt/pool/main/"
done
for f in "${rpms[@]}"; do
  [[ "$(rpm -qp --qf '%{RELEASE}' "$f")" == 0.early.* ]]
  cp -- "$f" "$site/early-release/dnf/"
done
gpg --batch --armor --export "$fingerprint" > "$site/stratotensor-repo.asc"
test -s "$site/stratotensor-repo.asc"
# RPM clients must verify each package as well as repository metadata.
python3 -IB "$retention" early-release "$site/early-release/dnf"
for f in "$site/early-release/dnf/"*.rpm; do
  rpmsign --define "_gpg_name $fingerprint" --define "_gpg_digest_algo sha256" --addsign "$f"
done
createrepo_c "$site/early-release/dnf"
gpg --batch --local-user "$fingerprint" --armor --detach-sign "$site/early-release/dnf/repodata/repomd.xml"
(
  cd "$site/early-release/apt"
  for arch in amd64 arm64; do
    dest="dists/early-release/main/binary-$arch"
    mkdir -p "$dest"
    dpkg-scanpackages --arch "$arch" --multiversion pool /dev/null > "$dest/Packages"
    gzip -n -c "$dest/Packages" > "$dest/Packages.gz"
  done
  apt-ftparchive -o APT::FTPArchive::Release::Origin=StratoTensor \
    -o APT::FTPArchive::Release::Label=StratoTensor \
    -o APT::FTPArchive::Release::Suite=early-release \
    -o APT::FTPArchive::Release::Codename=early-release \
    -o APT::FTPArchive::Release::Architectures="amd64 arm64" \
    -o APT::FTPArchive::Release::Components=main \
    release dists/early-release > Release.tmp
  # The release is intentionally short-lived; refresh only via the signing pipeline.
  printf 'Valid-Until: %s\n' "$(date -Ru -d '+7 days')" >> Release.tmp
  mv Release.tmp dists/early-release/Release
  gpg --batch --local-user "$fingerprint" --clearsign --output dists/early-release/InRelease dists/early-release/Release
  gpg --batch --local-user "$fingerprint" --armor --detach-sign --output dists/early-release/Release.gpg dists/early-release/Release
)
if [[ -n "${3:-}" ]]; then
  # Only explicitly supplied stable packages. Never promote preview inputs.
  stable_input=$(realpath "$3")
  mkdir "$site/stable/dnf"
  for f in "$stable_input"/*.rpm; do
    [[ -f "$f" && ! -L "$f" ]]
    [[ "$(rpm -qp --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm' "$f")" == "${f##*/}" ]]
    cp -- "$f" "$site/stable/dnf/"
  done
  python3 -IB "$retention" stable "$site/stable/dnf"
  for f in "$site/stable/dnf/"*.rpm; do
    rpmsign --define "_gpg_name $fingerprint" --define "_gpg_digest_algo sha256" --addsign "$f"
  done
  createrepo_c "$site/stable/dnf"
  gpg --batch --local-user "$fingerprint" --armor --detach-sign "$site/stable/dnf/repodata/repomd.xml"
else
  printf '%s\n' 'Stable channel not yet released.' > "$site/stable/index.html"
fi
printf '%s\n' 'StratoTensor early-release repository staging; not yet published.' > "$site/index.html"
