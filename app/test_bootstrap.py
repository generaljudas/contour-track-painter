import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bootstrap


class SetupTests(unittest.TestCase):
    def fixture(self,root,build='26756580'):
        game=root/'Steam/steamapps/common/ACR Fixture'
        (game/'acr/Content/Paks').mkdir(parents=True)
        (game.parent.parent/'appmanifest_3917090.acf').write_text('"appid" "3917090"\n"installdir" "ACR Fixture"\n"buildid" "'+build+'"')
        return game

    def test_setup_validates_and_does_not_write_game(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);game=self.fixture(root)
            before=set(game.rglob('*'))
            with patch.object(bootstrap,'PROFILE',root/'profile'),patch.object(bootstrap,'SETTINGS',root/'profile/setup.json'):
                info=bootstrap.configure(game,root/'Work')
                self.assertEqual(info['build'],'26756580')
                self.assertTrue((root/'profile/setup.json').exists())
            self.assertEqual(before,set(game.rglob('*')))

    def test_unsupported_build_explained(self):
        with tempfile.TemporaryDirectory() as temp:
            game=self.fixture(Path(temp),'unsupported')
            with self.assertRaisesRegex(ValueError,'supports ACR build'):bootstrap.game_info(game)

    def test_changed_game_keeps_setup_available(self):
        with tempfile.TemporaryDirectory() as temp:
            game=self.fixture(Path(temp),'unsupported')
            with patch.object(bootstrap,'settings',return_value=dict(game=str(game),workspace=str(Path(temp)/'Work'))),patch.object(bootstrap,'discover',return_value=[]):
                result=bootstrap.status()
            self.assertFalse(result['ready'])
            self.assertIn('supports ACR build',result['error'])

    def test_game_or_app_workspace_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            game=self.fixture(Path(temp))
            for work in (game,game/'Projects',bootstrap.APP):
                with self.subTest(work=work),self.assertRaises(ValueError):bootstrap.configure(game,work,persist=False)

    def test_low_space_preserves_existing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);game=self.fixture(root);work=root/'Work';work.mkdir();(work/'keep.txt').write_text('keep')
            with patch('bootstrap.shutil.disk_usage',return_value=type('Usage',(),dict(total=100*1024**3,free=1024**3))):
                with self.assertRaisesRegex(ValueError,'10%'):bootstrap.configure(game,work,persist=False)
            self.assertEqual((work/'keep.txt').read_text(),'keep')


if __name__=='__main__':unittest.main()
