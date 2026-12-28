import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import stage_releases as releases


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.dest = Path(home.name)/'Downloads'
        self.dest.mkdir()
        self.enterContext(patch.object(Path, 'home', return_value=self.dest.parent))
        self.opener = self.enterContext(patch.object(releases, 'build_opener')).return_value
        self.enterContext(patch.dict(releases.PACKAGES, {
            k: (k+'.zip', 4, hashlib.sha256(b'1234').hexdigest()) for k in ('kuri', 'habal')}))

    def test_practice_stage_uses_its_own_release(self):
        with patch.dict(releases.PACKAGES, {'hairpin': ('Switchback-School-R3.zip', 4, hashlib.sha256(b'1234').hexdigest())}):
            self.opener.open.return_value = BytesIO(b'1234')
            releases.download('hairpin')
            self.assertEqual(self.opener.open.call_args.args[0],
                             releases.RELEASES+'/download/switchback-school-r3/Switchback-School-R3.zip')

    def test_join_directly_and_reuse_verified_file(self):
        self.opener.open.side_effect = [BytesIO(b'12'), BytesIO(b'34')]
        result = releases.download('kuri')
        self.assertEqual(Path(result['path']).read_bytes(), b'1234')
        self.assertEqual(releases.download('kuri'), result)
        self.assertEqual([call.args[0].split('/')[-1] for call in self.opener.open.call_args_list],
                         ['kuri.zip.001', 'kuri.zip.002'])
        self.assertEqual(list(self.dest.iterdir()), [self.dest/'kuri.zip'])

    def test_reject_unknown_stage_redirect_and_existing_conflict(self):
        with self.assertRaises(ValueError):
            releases.download('../somewhere')
        with self.assertRaises(ValueError):
            releases._ReleaseRedirect().redirect_request(None, None, 302, '', {}, 'https://example.org/')
        target = self.dest/'habal.zip'
        target.write_bytes(b'keep')
        with self.assertRaises(ValueError):
            releases.download('habal')
        self.assertEqual(target.read_bytes(), b'keep')
        self.opener.open.assert_not_called()

    def test_bad_or_interrupted_download_leaves_no_partial_zip(self):
        for response in (b'123', b'12345', b'1243'):
            self.opener.open.return_value = BytesIO(response)
            with self.assertRaises(ValueError):
                releases.download('habal')
            self.assertEqual(list(self.dest.iterdir()), [])
        self.opener.open.side_effect = [BytesIO(b'12'), TimeoutError()]
        with self.assertRaises(TimeoutError):
            releases.download('kuri')
        self.assertEqual(list(self.dest.iterdir()), [])
