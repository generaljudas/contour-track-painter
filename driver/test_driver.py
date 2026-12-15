"""These checks have no dependency on a game, registry or prepared Windows runtime."""
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import maintenance
import recipe
import worker


class RecipeTests(unittest.TestCase):
    def decode(self, stream, expected=b'ABCD', stock=b'BCDE'):
        out = io.BytesIO()
        templates = SimpleNamespace(get=lambda i: stock, hashes={'1':recipe.digest(stock)})
        record = dict(bytes=len(expected), sha256=recipe.digest(expected))
        recipe.assemble(io.BytesIO(stream), out, record, templates, {'1':recipe.digest(b'BCDE')})
        self.assertEqual(out.getvalue(), expected)

    def test_structured_reconstruction(self):
        op = recipe.OP.pack
        self.decode(op(0, 0, 1)+b'A'+op(1, 0, 3))

    def test_bounds_hashes_and_truncation(self):
        op = recipe.OP.pack
        for stream in (op(0, 0, 5)+b'abcde', op(0, 0, 4)+b'abc', op(1, 2, 3),
                       op(0, 0, 4)+b'ABCD'+b'!', op(0, 0, 0), op(0, 0, 4)+b'ACCD'):
            with self.subTest(data=stream), self.assertRaises(ValueError):
                self.decode(stream)
        with self.assertRaises(ValueError):
            self.decode(op(0, 0, 1)+b'A'+op(1, 0, 3), stock=b'BCDX')

    def test_only_the_requested_forward_stages(self):
        self.assertEqual(set(recipe.STAGES), {'el-habal','panuco-forward','castle-creek'})
        for slug, (stage, name, km) in recipe.STAGES.items():
            row = dict(stage=stage, title=name, slug=slug, level='ContourLidar'+stage[6:],
                       game_build=recipe.BUILD, format=recipe.FORMAT, version=1, reverse=False,
                       timing_gates_m=[0, 2000, 4000, km*1000])
            recipe.check_header(row)
            for change in (dict(stage='lidar-ffffffffffff'), dict(game_build='1'), dict(reverse=True),
                           dict(version=0), dict(timing_gates_m=[1, 3, 2, 4])):
                with self.assertRaises(ValueError):
                    recipe.check_header(row | change)


class DriverTests(unittest.TestCase):
    def setUp(self):
        self.driver = worker.Driver.__new__(worker.Driver)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name).resolve()
        self.driver.home = home
        self.driver.stage = recipe.STAGES['el-habal'][0]
        self.driver.journal = home/'pending.json'
        self.driver.sm = Mock(EXTENSIONS=('.pak', '.ucas', '.utoc'))
        self.driver.sm.pending.return_value = []
        self.driver.install = Mock()
        self.driver.install.RECEIPT = home/'missing.json'
        self.driver.apps = maintenance.InstalledApps(home, registry=Mock())
        self.driver.game = SimpleNamespace(paks=home/'Paks')
        self.driver.game.paks.mkdir()
        self.driver.mods = home/'Paks/~mods'
        self.driver.mods.mkdir()
        self.driver.components = {'stage.recipe':'digest'}
        self.driver.record = dict(version=2, components=self.driver.components)

    def test_game_open_never_stages_files(self):
        self.driver.sm.game_closed.side_effect = RuntimeError('game open')
        self.driver.status = lambda: ['install']
        with self.assertRaises(RuntimeError):
            self.driver.prepare('install')
        self.assertFalse((self.driver.home/'builds').exists())

    def test_refuse_unrelated_mod_and_nested_folder(self):
        for path in (self.driver.mods/'foreign.utoc', self.driver.game.paks/'foreign.pak'):
            path.write_bytes(b'private')
            with self.assertRaises(ValueError):
                self.driver.check_mods()
            self.assertEqual(path.read_bytes(), b'private')
            path.unlink()
        (self.driver.mods/'another-mod').mkdir()
        with self.assertRaises(ValueError):
            self.driver.check_mods()

    def test_never_claim_an_editor_install(self):
        self.driver.sm.registry.return_value = dict(stages={self.driver.stage:dict(
            state='installed', workspace=str(self.driver.home/'editor'))})
        with self.assertRaisesRegex(ValueError, 'original tool'):
            self.driver.current()

    def test_version_order_and_immutable_release(self):
        for version, expected in [(1, 'update'), (2, 'repair'), (3, 'uninstall')]:
            self.driver.apps.existing = lambda stage: None
            self.driver.current = lambda: self.driver.record | dict(version=version)
            self.assertEqual(self.driver.status()[0], expected)
        self.driver.current = lambda: dict(version=2, components={'stage.recipe':'different'})
        with self.assertRaises(ValueError):
            self.driver.status()

    def test_wrong_approval_no_writes(self):
        self.driver.review = dict(id='123', action='install')
        with self.assertRaises(ValueError):
            self.driver.apply('321')
        self.driver.install.apply.assert_not_called()
        self.assertFalse(self.driver.journal.exists())

    def test_registration_scope(self):
        apps = self.driver.apps
        for key in ('', r'..\foreign', 'lidar-bbbbbbbbbbbb'):
            with self.assertRaises(ValueError):
                apps.path(key)
        with self.assertRaises(ValueError):
            apps.directory(self.driver.stage, '../escape')
        self.assertEqual(apps.path(self.driver.stage), maintenance.UNINSTALL+'\\ContourDriver-'+self.driver.stage)
        apps.existing = lambda stage: 'other app'
        with self.assertRaises(ValueError):
            apps.remove(dict(stage=self.driver.stage, bundle='a'*64))
        apps.reg.DeleteKey.assert_not_called()

    def test_space_combines_cache_and_game(self):
        with patch('worker.shutil.disk_usage', return_value=SimpleNamespace(
                total=10**10, free=2*10**9)), self.assertRaises(ValueError):
            worker.check_space([(self.driver.home, 500000000), (self.driver.mods, 500000000)])


if __name__ == '__main__':
    unittest.main()
