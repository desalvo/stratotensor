# SPDX-License-Identifier: EUPL-1.2
"""Store signed Early builds once, with a small, run-specific index published last."""
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

TAG = 'server-packages-early'
INDEX = re.compile(r'dnf-el10-([1-9][0-9]*)-([1-9][0-9]*)\.json')
OBJECT = re.compile(r'dnf-(meta|build-[1-9][0-9]*)-([a-f0-9]{64})\.tar\.gz')
RPM = re.compile(r'dnf/stratotensor-[a-z0-9._-]+\.rpm')
MAX_ASSET = 2 ** 31 - 1
ROOT = 'early-release'


def require(valid, message):
    if not valid:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def group(name):
    if RPM.fullmatch(name) and not name.startswith('dnf/stratotensor-release-early-'):
        match = re.search(r'\.(?:early|rc[0-9]+)\.([1-9][0-9]*)(?:\.rc[0-9]+)?\.el10\.x86_64\.rpm$', name)
        require(match, f'unknown Early package {name}')
        return 'build-' + match[1]
    require(RPM.fullmatch(name) or re.fullmatch(r'dnf/repodata/[a-zA-Z0-9._-]+', name)
            or name in ('SHA256SUMS', 'SHA256SUMS.asc', 'fingerprint.txt',
                        'RPM-GPG-KEY-stratotensor-early', 'stratotensor-release-early.rpm'),
            f'unexpected file {name}')
    return 'meta'


def members(path):
    require(path.is_dir() and not path.is_symlink(), 'invalid feed')
    result = {}
    for item in sorted(path.rglob('*')):
        require(not item.is_symlink(), 'unexpected symlink')
        if not item.is_dir():
            require(item.is_file(), 'not a regular file')
            name = item.relative_to(path).as_posix()
            group(name)
            result[name] = sha(item)
    return result


def pack(root, index):
    require(INDEX.fullmatch(index.name), 'invalid index name')
    index.parent.mkdir(parents=True, exist_ok=True)
    files = members(root)
    groups = defaultdict(list)
    for name in files:
        groups[group(name)].append(name)
    objects = []
    for key, names in sorted(groups.items()):
        # Stable headers allow retained builds to be reused across signing runs.
        temp = index.parent / (key + '.tmp')
        with temp.open('xb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw,
                compresslevel=6, mtime=0) as stream, tarfile.open(fileobj=stream, mode='w|') as archive:
            for name in names:
                path = root / name
                info = tarfile.TarInfo(ROOT + '/' + name)
                info.size = path.stat().st_size
                with path.open('rb') as source:
                    archive.addfile(info, source)
        require(0 < temp.stat().st_size <= MAX_ASSET, f'oversized individual group {key}')
        target = index.parent / f'dnf-{key}-{sha(temp)}.tar.gz'
        temp.rename(target)
        print(f'{key}: {len(names)} files, {target.stat().st_size} compressed bytes', file=sys.stderr)
        objects.append(target.name)
    index.write_text(json.dumps(dict(version=1, objects=objects, files=files), sort_keys=True) + '\n')
    read_index(index, sha(index))


def read_index(index, digest):
    require(INDEX.fullmatch(index.name) and index.stat().st_size < 1024**2
            and sha(index) == digest, 'index identity mismatch')
    data = json.loads(index.read_bytes())
    require(data['version'] == 1 and isinstance(data['objects'], list)
            and isinstance(data['files'], dict), 'invalid format')
    keys = set()
    for name in data['objects']:
        match = OBJECT.fullmatch(name)
        require(match and match[1] not in keys, 'unknown or duplicate object')
        keys.add(match[1])
    require('meta' in keys and 2 <= len(keys) <= 11 and keys == {group(n) for n in data['files']},
            'incomplete snapshot or invalid release window')
    require({'SHA256SUMS', 'SHA256SUMS.asc', 'dnf/repodata/repomd.xml', 'dnf/repodata/repomd.xml.asc',
             'stratotensor-release-early.rpm', 'RPM-GPG-KEY-stratotensor-early', 'fingerprint.txt'}
            <= data['files'].keys(), 'missing signed metadata')
    for key in keys - {'meta'}:
        require(any(n.startswith('dnf/stratotensor-studio-server-') and group(n) == key
                    for n in data['files']), 'missing Studio')
    return data


def unpack(index, digest, dest):
    data = read_index(index, digest)
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir=dest) as work:
        root = Path(work) / ROOT
        for name in data['objects']:
            key, expected = OBJECT.fullmatch(name).groups()
            obj = index.parent / name
            require(sha(obj) == expected, 'wrong object digest')
            with tarfile.open(obj, 'r|gz') as archive:
                for entry in archive:
                    prefix, _, rel = entry.name.partition('/')
                    require(prefix == ROOT and entry.isfile() and rel in data['files']
                            and group(rel) == key and not (root / rel).exists(), 'invalid member')
                    archive.extract(entry, path=work, filter='data')
        require(members(root) == data['files'], 'changed or missing signed file')
        root.rename(dest / ROOT)
    print(f"Verified {len(data['files'])} files across {len(data['objects'])-1} builds", file=sys.stderr)


def download(names, folder):
    patterns = [arg for name in names for arg in ('-p', name)]
    subprocess.run(['gh', 'release', 'download', TAG, *patterns, '-D', str(folder)], check=True)


def reduce_transfer(index, assets):
    """Leave only new objects in the disposable Actions transfer directory."""
    data = read_index(index, sha(index))
    stored = {a['name']: a for a in assets if a['state'] == 'uploaded'}
    saved = 0
    for name in data['objects']:
        item = stored.get(name)
        path = index.parent / name
        if not item:
            continue
        size = path.stat().st_size
        if item.get('digest') == 'sha256:' + OBJECT.fullmatch(name)[2] and item['size'] == size:
            path.unlink()
            saved += size
    print(f'Reused {saved} compressed bytes from Early. Archive verification will recheck each object.')


def publish(index, digest):
    data = read_index(index, digest)
    release = json.loads(subprocess.check_output(
        ['gh', 'release', 'view', TAG, '--json', 'assets,isPrerelease,isDraft']))
    require(release['isPrerelease'] and not release['isDraft'], 'expected existing Early channel')
    present = {a['name'] for a in release['assets'] if a['state'] == 'uploaded' and a['size'] > 0}
    # A retry cannot replace any existing asset. Verify reused objects too.
    for name in data['objects']:
        path = index.parent / name
        if name not in present:
            require(sha(path) == OBJECT.fullmatch(name)[2], 'invalid local object')
            subprocess.run(['gh', 'release', 'upload', TAG, str(path)], check=True)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        download(data['objects'], folder)
        for name in data['objects']:
            require(sha(folder / name) == OBJECT.fullmatch(name)[2], 'release object mismatch')
        if index.name not in present:
            subprocess.run(['gh', 'release', 'upload', TAG, str(index)], check=True)
        download([index.name], folder)
        read_index(folder / index.name, digest)
        print(f'Archive index verified: {index.name} {digest}')


if __name__ == '__main__':
    command, path, *args = sys.argv[1:]
    index = Path(path)
    if command == 'pack':
        pack(Path('site') / ROOT, index)
        if args == ['--reuse']:
            release = json.loads(subprocess.check_output(
                ['gh', 'api', 'repos/desalvo/stratotensor/releases/tags/' + TAG]))
            require(release['prerelease'] and not release['draft'] and release['tag_name'] == TAG,
                    'wrong release target')
            reduce_transfer(index, release['assets'])
        with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
            print(f'filename={index.name}\ndigest={sha(index)}', file=out)
    elif command == 'publish':
        publish(index, *args)
    elif command == 'restore':
        digest, directory = args
        download(read_index(index, digest)['objects'], index.parent)
        unpack(index, digest, Path(directory))
    else:
        raise SystemExit('unknown snapshot operation')
