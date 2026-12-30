# SPDX-License-Identifier: EUPL-1.2
"""Exercise the actual publish/retry and next-signature restore paths offline."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import snapshot as snap

GH = """#!/usr/bin/env python3
import fnmatch, json, os, shutil, sys
from pathlib import Path
args = sys.argv[1:]
repo = Path(os.environ["RELEASE"])
if args[0] == 'api':
    print('Archive SHA256 ' + os.environ['DIGEST'] if args[1].endswith('/jobs') else 'abc')
elif args[:2] == ['run','download']:
    assert args[2:5] == ['42','-n','signed-dnf-el10-42-1.json']
    shutil.copytree(repo.parent / 'source', args[-1])
elif args[:2] == ['release','view']:
    names = [p.name for p in repo.iterdir()]
    if '--jq' in args:
        print(*names,sep='\\n')
    else:
        print(json.dumps(dict(isDraft=False,isPrerelease=True,assets=[
            dict(name=n,state='uploaded',size=(repo/n).stat().st_size) for n in names])))
elif args[:2] == ['release','upload']:
    src = Path(args[3])
    assert not (repo/src.name).exists()
    if os.environ.get('STOP') and src.name.startswith('dnf-meta-'):
        sys.exit(1)
    shutil.copyfile(src, repo/src.name)
elif args[:2] == ['release','download']:
    dest = Path(args[args.index('-D')+1])
    dest.mkdir(exist_ok=True)
    for i, arg in enumerate(args):
        if arg == '-p':
            for src in repo.iterdir():
                if fnmatch.fnmatch(src.name,args[i+1]):
                    shutil.copyfile(src,dest/src.name)
else:
    raise SystemExit('unexpected invocation')
"""


class Snapshot(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        self.root = self.top / 'early-release'
        self.index = self.top / 'source/dnf-el10-42-1.json'
        self.repo = self.top / 'published'
        self.repo.mkdir()
        (self.top / 'gh').write_text(GH)
        (self.top / 'gh').chmod(0o755)
        for name in ['SHA256SUMS', 'SHA256SUMS.asc', 'fingerprint.txt',
                     'RPM-GPG-KEY-stratotensor-early', 'stratotensor-release-early.rpm',
                     'dnf/repodata/repomd.xml', 'dnf/repodata/repomd.xml.asc',
                     'dnf/stratotensor-release-early-1-1.el10.noarch.rpm',
                     'dnf/stratotensor-studio-server-0.1.0-0.early.80.el10.x86_64.rpm',
                     'dnf/stratotensor-studio-server-0.1.0-0.early.91.rc15.el10.x86_64.rpm',
                     'dnf/stratotensor-rc15-0.1.0-0.rc15.91.el10.x86_64.rpm']:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        snap.pack(self.root, self.index)
        self.digest = snap.sha(self.index)
        self.env = dict(os.environ, PATH=str(self.top) + ':' + os.environ['PATH'],
                        GH_REPO='desalvo/stratotensor', GITHUB_REPOSITORY='desalvo/stratotensor',
                        GITHUB_RUN_ID='42', GITHUB_RUN_ATTEMPT='2', GITHUB_SHA='abc',
                        RELEASE=str(self.repo), FILE=self.index.name, DIGEST=self.digest)
        self.obj = next(self.index.parent.glob('dnf-build-91-*'))

    def attempt(self, success=True, **kwargs):
        workflow = (HERE.parent/'.github/workflows/early-dnf.yml').read_text()
        script = textwrap.dedent(workflow.split('  archive:\n',1)[1].split('        run: |\n',1)[1])
        with tempfile.TemporaryDirectory(dir=self.top) as temp:
            (Path(temp)/'dnf').symlink_to(HERE, target_is_directory=True)
            proc = subprocess.run(['bash','-c',script],cwd=temp,env={**self.env,**kwargs},capture_output=True)
            self.assertEqual(proc.returncode == 0, success, proc.stderr.decode())

    def test_roundtrip(self):
        snap.unpack(self.index, self.digest, self.top/'restored')
        self.assertEqual(snap.members(self.top/'restored/early-release'),snap.members(self.root))
        second = self.top/'second/dnf-el10-43-1.json'
        (self.root/'SHA256SUMS').write_text('new metadata')
        snap.pack(self.root,second)
        self.assertTrue((second.parent/self.obj.name).is_file())
        self.assertNotEqual(snap.sha(second),self.digest)

    def test_retry_and_restore(self):
        self.attempt(False, DIGEST='0'*64)
        self.attempt(False, FILE='dnf-el10-41-1.json')
        self.assertFalse(list(self.repo.iterdir()))
        self.attempt(False, STOP='1')
        self.assertTrue((self.repo/self.obj.name).exists())
        self.assertFalse((self.repo/self.index.name).exists())
        self.attempt()
        self.attempt()
        for obj in self.index.parent.iterdir():
            self.assertEqual((self.repo/obj.name).read_bytes(),obj.read_bytes())
        work = self.top/'stage'
        work.mkdir()
        subprocess.run(['bash',str(HERE/'prepare.sh')],cwd=work,check=True,
                       env={**self.env,'RESTORE_ONLY':'1','SOURCE_RUN':''})
        rpms = {p.name:p.read_bytes() for p in (self.root/'dnf').glob('*.rpm')}
        self.assertEqual({p.name:p.read_bytes() for p in (work/'site/early-release/dnf').iterdir()},rpms)
        (self.repo/self.obj.name).write_bytes(b'mismatch')
        self.attempt(False)
        self.assertEqual((self.repo/self.obj.name).read_bytes(),b'mismatch')

    def test_feed_only_push_restores_signed_packages_without_studio_lookup(self):
        self.attempt()
        event = self.top / 'event.json'
        event.write_text(json.dumps({'head_commit': {'message': 'Shrink repository [feed-only]'}}))
        work = self.top / 'maintenance'
        work.mkdir()
        env = dict(self.env, GITHUB_EVENT_NAME='push', GITHUB_EVENT_PATH=str(event),
                   SOURCE_RUN='', BUILD='', RESTORE_ONLY='')
        subprocess.run(['bash', str(HERE / 'prepare.sh')], cwd=work, check=True, env=env)
        self.assertFalse(any((work / 'incoming').iterdir()))
        rpms = {p.name: p.read_bytes() for p in (self.root / 'dnf').glob('*.rpm')}
        self.assertEqual({p.name: p.read_bytes() for p in (work / 'site/early-release/dnf').iterdir()}, rpms)

    def test_incremental_transfer(self):
        self.attempt()
        assets = [dict(name=p.name, size=p.stat().st_size, state='uploaded',
                       digest='sha256:' + snap.sha(p)) for p in self.repo.iterdir()]
        snap.reduce_transfer(self.index, assets)
        self.assertEqual(list(self.index.parent.iterdir()), [self.index])
        self.attempt()
        (self.repo / self.obj.name).write_bytes(b'changed')
        self.attempt(False)

    def test_no_reuse_without_release_digests(self):
        assets = [dict(name=self.obj.name, size=self.obj.stat().st_size, state='uploaded')]
        for digest in (None, 'sha256:' + '0'*64):
            assets[0]['digest'] = digest
            snap.reduce_transfer(self.index, assets)
            self.assertTrue(self.obj.is_file())

    def test_bad_index(self):
        with self.assertRaises(ValueError):
            snap.read_index(self.index,'0'*64)
        original = json.loads(self.index.read_bytes())
        for obj in ('../bad.tar.gz',self.obj.name):
            self.index.write_text(json.dumps({**original, 'objects':original['objects']+[obj]}))
            with self.assertRaises(ValueError):
                snap.read_index(self.index,snap.sha(self.index))

    def test_corruption(self):
        self.obj.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            snap.unpack(self.index,self.digest,self.top/'bad')
        self.assertFalse((self.top/'bad/early-release').exists())

    def test_incomplete(self):
        self.obj.unlink()
        with self.assertRaises(FileNotFoundError):
            snap.unpack(self.index,self.digest,self.top/'missing')

    def test_limits(self):
        with patch.object(snap,'MAX_ASSET',100):
            with self.assertRaises(ValueError):
                snap.pack(self.root,self.top/'too-big/dnf-el10-42-2.json')
        (self.root/'dnf/foreign.rpm').touch()
        with self.assertRaises(ValueError):
            snap.members(self.root)


if __name__ == '__main__':
    unittest.main()
