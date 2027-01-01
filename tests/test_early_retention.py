# SPDX-License-Identifier: EUPL-1.2
"""Never touch active, unrelated or unverified assets."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.github/scripts'))
import early_retention as r
import rc21


def asset(name, i, **opts):
    return {**dict(name=name, id=i, size=1, state='uploaded', digest='sha256:'+'1'*64,
                   uploader={'login':'github-actions[bot]'}, created_at='2026-01-01'), **opts}


class Retention(unittest.TestCase):
    def setUp(self):
        self.name = 'dnf-el10-200-1.json'
        self.live = [f'dnf-build-{i}-' + '1'*64 + '.tar.gz' for i in (80, 85, 89)]
        self.live.append('dnf-meta-' + '1'*64 + '.tar.gz')
        self.data = dict(objects=self.live, files={
            'dnf/' + name.replace("rc21", candidate): '1'*64
            for build, candidate in ((80, "rc19"), (85, "rc20"), (89, "rc21"))
            for name in set.union(*rc21.contents(build))})
        for i in range(1, 16):
            self.data['files'][f'dnf/stratotensor-release-early-1-{i}.el10.noarch.rpm'] = '2'*64
        self.assets = {n:asset(n,i) for i,n in enumerate(self.live,1)}
        self.assets[self.name] = asset(self.name,20,created_at='2026-12-29')

    def check(self, *extra):
        data = {**self.assets, **{x['name']:x for x in extra}}
        builds, stale = r.plan(data, self.name, self.data)
        self.assertEqual(builds, [80, 85, 89])
        return {x['id'] for x in stale}

    def test_release(self):
        old = 'dnf-build-79-' + '1'*64 + '.tar.gz'
        self.assertEqual(self.check(asset('dnf-el10-100-1.tar.gz',31),asset('dnf-el10-150-2.json',32),
                                    asset(old,33),asset('dnf-meta-'+'0'*64+'.tar.gz',34),
                                    asset('dnf-el10-210-1.json',35),asset('unrelated.txt',36)),{31,32,33})

    def test_bootstrap(self):
        for suffix in ('rpm','rpm.sha256'):
            def rpm(n):
                return asset(f'stratotensor-studio-server-0.1.0-0.early.{n}.el10.x86_64.{suffix}',1000+n)
            self.assertEqual(self.check(*map(rpm,[2,3,4,34,79,80,85,89,90])),{1004,1079})

    def test_must_fail_closed(self):
        self.assertFalse(self.check(asset('dnf-el10-111-1.tar.gz',51,uploader={'login':'another'}),
                                    asset('dnf-el10-112-2.tar.gz',52,created_at='2027-01-01'),
                                    asset('dnf-el10-113-2.tar.gz',53,digest=None)))
        self.data['files'].pop(next(iter(self.data['files'])))
        with self.assertRaises(ValueError):
            self.check()

    def test_every_rollback_payload_and_configuration_is_required(self):
        for name in list(self.data['files']):
            with self.subTest(name=name):
                digest = self.data['files'].pop(name)
                with self.assertRaises(ValueError):
                    self.check()
                self.data['files'][name] = digest
        self.live.pop(0)
        with self.assertRaises(ValueError):
            self.check()

    def test_transfers(self):
        runs = [dict(id=i,head_sha=str(i),path='.github/workflows/early-dnf.yml',status='completed',
                     head_branch='main',head_repository={'full_name':r.REPO}) for i in (100,200,300)]
        def artifact(i, name, rid=100, **kw):
            origin = dict(id=rid,head_sha=str(rid),head_branch='main',repository_id=1499316085,
                          head_repository_id=1499316085)
            return dict(id=i, name=name, workflow_run={**origin,**kw}, expired=False, size_in_bytes=10)
        items = [artifact(1,'signed-dnf'), artifact(2,'signed-dnf-el10-100-1.tar.gz'),
                 artifact(3,'signed-dnf-el10-200-1.json',200),artifact(4,'signed-dnf',300),
                 artifact(5,'signed-dnf',head_sha='changed'),artifact(6,'signed-dnf',head_repository_id=2),
                 artifact(7,'signed-dnf-el10-101-1.tar.gz'), artifact(8,'virtual-rc-x'),
                 artifact(9,'studio-server-el10-x86_64'),artifact(10,'github-pages-1'),
                 artifact(11,'signed-dnf',head_branch='other'),artifact(12,'signed-dnf',101)]
        self.assertEqual([x['id'] for x in r.transfers(200,runs,items)],[1,2,3])
        with self.assertRaises(ValueError):
            r.transfers(200,[],items)

    def test_never_delete_a_tag_or_run(self):
        for path in ('releases/123', 'actions/runs/99', 'releases/assets/2/../1',
                     'actions/artifacts/0','releases/assets/a','git/refs/tags/example'):
            with self.assertRaises(ValueError):
                r.remove(path)

    def test_transient_throttle(self):
        slow = r.subprocess.CompletedProcess([],1,stdout='Retry-After: 65',stderr='HTTP 429')
        done = r.subprocess.CompletedProcess([],0,stdout='',stderr='')
        with patch.object(r.subprocess,'run',side_effect=[slow,done]) as send, \
                patch.object(r.time,'sleep') as sleep:
            r.remove('releases/assets/56')
            self.assertEqual(send.call_args_list[0],send.call_args_list[1])
            self.assertEqual(sleep.call_args_list[0].args,(67,))

    def test_retirement_requires_successful_public_verification(self):
        with patch.object(r,'remove') as remove, patch.object(r,'current',return_value=200), \
                patch.object(r,'release',return_value=self.assets), \
                patch.object(r,'verified_index',return_value=(self.name,self.data)), \
                patch.object(r,'verify_public',side_effect=ValueError('bad signature')), \
                patch.object(sys,'argv',['retention','--apply']):
            with self.assertRaises(ValueError):
                r.main()
            remove.assert_not_called()


if __name__ == '__main__':
    unittest.main()
