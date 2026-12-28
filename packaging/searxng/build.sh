#!/bin/bash
# SPDX-License-Identifier: EUPL-1.2
# Run only in the isolated Rocky 10 build container, with approved source mounted read-only.
set -euo pipefail
export LC_ALL=C.UTF-8
[[ $1 =~ ^[0-9]+([.]rc12)?$ ]]
dnf -qy install python3 python3-pip rpm-build util-linux-core tar gzip
root=/tmp/searx-build
mkdir -p "$root"/{SOURCES,SPECS,BUILD,BUILDROOT,RPMS,SRPMS}
stage="$root/SOURCES/engine"
mkdir -p "$stage/vendor"
cd /src/packaging/searxng
cp worker.py settings.yml "$stage"
cp /upstream/{LICENSE,requirements.txt} "$stage"
cp -R /upstream/searx "$stage/vendor/"
test ! -e "$stage/vendor/searx/version_frozen.py"
cat > "$stage/vendor/searx/version_frozen.py" <<'PY'
# SPDX-License-Identifier: AGPL-3.0-or-later
VERSION_STRING = VERSION_TAG = DOCKER_TAG = "2026.12.23+83df62b08"
GIT_URL = "https://github.com/searxng/searxng"
GIT_BRANCH = "83df62b08fba75f8bc54de31e44a105291cbd125"
PY
python3 -m pip install --no-cache-dir --no-compile --disable-pip-version-check \
  --only-binary=:all: --target "$stage/vendor" --require-hashes -r constraints.txt --report "$stage/dependencies.json"
python3 -IB - "$stage/dependencies.json" "$stage/requirements.txt" <<'PYTHON'
import json,sys,re
def normalized(name):
    return re.sub(r"[-_.]+","-",name).lower()
report=json.load(open(sys.argv[1]))
installed={normalized(p["metadata"]["name"]):p["metadata"]["version"] for p in report["install"]}
for entry in open(sys.argv[2]):
    if entry.strip() and not entry.startswith("#"):
        name,version=entry.strip().split("==")
        assert installed.get(normalized(name))==version,name
for pkg in report["install"]:
    info=pkg["download_info"]
    print("wheel",pkg["metadata"]["name"],pkg["metadata"]["version"],info["archive_info"]["hashes"]["sha256"])
PYTHON
rm -rf "$stage/vendor/bin"
find "$stage/vendor" -type f ! -name '*.so*' -exec chmod a-x {} +
tar -C /upstream --exclude=.git -czf "$stage/source.tar.gz" .
tar -C "$stage" -czf "$root/SOURCES/engine.tar.gz" .
rpmbuild -bb --define "_topdir $root" --define "sequence $1" plugin.spec
cp "$root"/RPMS/x86_64/*.rpm /result/
cp "$stage/dependencies.json" /result/
cd /result
sha256sum *.rpm > SHA256SUMS
