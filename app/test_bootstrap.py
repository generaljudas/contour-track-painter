import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import bootstrap
import application


class SetupTests(unittest.TestCase):
    def fixture(self,root,build='26756580'):
        game=root/'Steam/steamapps/common/ACR Fixture'
        (game/'acr/Content/Paks').mkdir(parents=True)
        (game.parent.parent/'appmanifest_3917090.acf').write_text('"appid" "3917090"\n"installdir" "ACR Fixture"\n"buildid" "'+build+'"')
        return game

    def test_discovery_skips_broken_libraries_and_reads_both_vdf_formats(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            one, two = self.fixture(root/'Uno [SSD]'), self.fixture(root/'Pánuco')
            steam = root/'client'
            (steam/'config').mkdir(parents=True)
            (steam/'steamapps').mkdir()
            (steam/'steamapps/libraryfolders.vdf').write_bytes(b'\xff')
            (steam/'steamapps/appmanifest_3917090.acf').write_bytes(b'\xff')
            (steam/'config/libraryfolders.vdf').write_text(
                '"path" '+json.dumps(str(one.parents[2]), ensure_ascii=False)+'\n'+
                '"1"\t'+json.dumps(str(two.parents[2]), ensure_ascii=False)+'\n"path" "relative"',
                encoding='utf-8-sig')
            with patch.object(bootstrap, 'steam_roots', return_value=[root/'offline', steam, one.parents[2]]):
                self.assertEqual(bootstrap.discover(), [str(one), str(two)])
                (two.parent.parent/'appmanifest_3917090.acf').write_text('"installdir" "../bad"')
                self.assertEqual(bootstrap.discover(), [str(one)])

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

    @unittest.skipUnless(os.name == 'nt', 'Windows junction')
    def test_link_confirmation_survives_workspace_changes_and_checks_new_target(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            game = self.fixture(root)
            first_work, second_work = root/'Old Work', root/'New Work'
            first_work.mkdir()
            (first_work/'saved-draft.json').write_text('keep')
            profile = root/'profile'
            profile.mkdir()
            config = profile/'setup.json'
            old_settings = dict(bootstrap.game_info(game), workspace=str(first_work), format='contour-setup/1')
            config.write_text(json.dumps(old_settings))
            mods = game/'acr/Content/Paks/~mods'
            first_target, next_target = root/'SSD Mods', root/'Moved Mods'
            first_target.mkdir()
            next_target.mkdir()

            def junction(target):
                subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(mods), str(target)],
                               capture_output=True, check=True)

            with (patch.object(bootstrap, 'PROFILE', profile), patch.object(bootstrap, 'SETTINGS', config),
                  patch.object(application, 'SETTINGS', config), patch.object(bootstrap, 'discover', return_value=[])):
                junction(first_target)
                self.assertFalse(bootstrap.status()['ready'])
                self.assertEqual(bootstrap.configure(game, first_work)['link_confirmation'], str(first_target))
                self.assertEqual(json.loads(config.read_bytes()), old_settings)
                bootstrap.configure(game, first_work, approved_target=str(first_target))
                self.assertTrue(bootstrap.status()['ready'])
                approved = json.loads(config.read_bytes())['mod_directory']
                config.write_text(json.dumps(old_settings))
                previous_mapping = first_work/'engine-state/ssd-mods.json'
                previous_mapping.parent.mkdir()
                previous_mapping.write_text(json.dumps(approved))
                self.assertTrue(bootstrap.status()['ready'])
                result = bootstrap.configure(game, second_work)
                self.assertEqual(result['mod_directory']['physical_path'], str(first_target))
                mods.rmdir()
                with self.assertRaisesRegex(ValueError, 'destination changed'):
                    bootstrap.configure(game, second_work, approved_target=str(first_target))
                junction(next_target)
                try:
                    self.assertFalse(bootstrap.status()['ready'])
                    with self.assertRaisesRegex(ValueError, 'destination changed'):
                        bootstrap.configure(game, second_work, approved_target=str(first_target))
                    next_target.rmdir()
                    self.assertIn('unavailable', bootstrap.status()['error'])
                    self.assertEqual(json.loads(config.read_bytes()), result)
                finally:
                    mods.rmdir()
            self.assertEqual((first_work/'saved-draft.json').read_text(), 'keep')


if __name__=='__main__':unittest.main()
