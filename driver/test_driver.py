"""These checks have no dependency on a game, registry or prepared Windows runtime."""
import base64
import io
import json
from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_source
import source_recipe
import maintenance
import package_trial
import recipe
import worker
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
import stage_management as management


class RecipeTests(unittest.TestCase):
    def test_setup_uses_each_download_page_route(self):
        routes = [tuple(package_trial.route_points(slug)) for slug in recipe.STAGES]
        self.assertEqual(len(set(routes)), len(recipe.STAGES))
        for points in routes:
            self.assertNotEqual(points[0], points[-1])

    def test_painting_has_no_embedded_photo_or_other_opaque_payload(self):
        placed = dict(asset='/Game/Test', x=0, y=0, scale=1, angle=0, radius=1, id='plant')
        doc = dict(stage='test', format='elatia-painter/1', revision='rev', added=[placed],
                   removed=[], far_away={}, stage_dressing={}, road_texture_width_m=4,
                   loading_photo=dict(name='file', png='private'))
        result = export_source.painting(doc, 'test', 1)
        self.assertNotIn('loading_photo', result)
        self.assertEqual(result['added'], [placed])
        for extra in ({'binary': 'x'}, {'added':[placed | {'opaque': True}]}, {'removed':['a']}):
            with self.assertRaises(ValueError):
                export_source.painting(doc | extra, 'test', 1)

    def test_two_pinned_documents_and_exact_stage_image(self):
        key = recipe.STAGES['el-habal'][0]
        frame = b'approved frame'
        def sample(extra=False, photo=False, png=frame):
            stream = io.BytesIO()
            with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                archive.writestr('road.json', b'{}')
                doc = dict(stage=key, revision='a'*64, removed=[])
                if photo:
                    doc['loading_photo'] = {}
                archive.writestr('painting.json', json.dumps(doc))
                if png is not None:
                    archive.writestr('loading.png', png)
                if extra:
                    archive.writestr('extra.pak', b'unexpected')
            return stream.getvalue()
        good = sample()
        for payload in (good, good+b'trailing data', sample(extra=True), sample(photo=True)):
            with self.assertRaises(ValueError):
                source_recipe.read(io.BytesIO(payload))
        def read_pinned(data):
            pinned = {recipe.digest(data):('el-habal', 'hafren')}
            approved = {'el-habal':('test.png', recipe.digest(frame))}
            with patch.dict(source_recipe.SOURCES, pinned), patch.dict(recipe.PHOTOS, approved):
                return source_recipe.read(io.BytesIO(data))
        slug, metadata, road, doc = read_pinned(good)
        self.assertEqual((slug, metadata['source'], road), ('el-habal', {'showcase':'hafren'}, b'{}'))
        self.assertEqual(doc['loading_photo'], dict(name='test.png', png=base64.b64encode(frame).decode()))
        for payload in (sample(extra=True), sample(photo=True), sample(png=None), sample(png=b'wrong')):
            with self.assertRaises(ValueError):
                read_pinned(payload)

    def test_installer_process_is_distinct_from_the_running_game(self):
        from package_trial import installer_name
        names = {installer_name(slug) for slug in recipe.STAGES}
        self.assertEqual(len(names), len(recipe.STAGES))
        for name in names:
            self.assertNotRegex(Path(name).stem, r'(?i)^(acr($|-)|AssettoCorsaRally)')
            self.assertTrue(name.endswith('-Setup.exe'))

    def test_pinned_files_and_mismatch(self):
        self.assertEqual(set(recipe.STAGES), {s for s, _ in source_recipe.SOURCES.values()})
        for slug in recipe.STAGES:
            row = source_recipe.reference(slug)
            self.assertEqual(row['version'], 6)
            self.assertTrue(row['photo'])
            self.assertEqual(row['loading_photo'], dict(action='set', name=recipe.PHOTOS[slug][0]))
            texture = 'acr/Content/Stagegen/'+row['level']+'/T_LoadingPhoto.uasset'
            result = dict(row, ground_cache_reused=False, omitted_placement_ids=[],
                          chunks={texture:row['texture_sha256']},
                          file_hashes={n:f['sha256'] for n, f in row['files'].items()})
            source_recipe.verify(result, row)
            for changed in (dict(file_hashes={}), dict(omitted_placement_ids=['tree']),
                            dict(chunks={}), dict(chunks={texture:'other'}), dict(photo_sha256='other'),
                            dict(ground_cache_reused=True), dict(game_build='0')):
                with self.assertRaises(ValueError):
                    source_recipe.verify(result | changed, row)
            for name, f in row['files'].items():
                target = source_recipe.release_name(name, f['role'])
                if f['role'] == 'paint':
                    self.assertIn('_87_P.', target)
                else:
                    self.assertEqual(name, target)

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

    def registration(self, slug='panuco-forward'):
        d = self.driver
        d.row = source_recipe.reference(slug)
        d.stage = d.row['stage']
        d.game.build = d.row['game_build']
        d.apps.existing = Mock(return_value=None)
        d.install._catalog_path.return_value = d.home/'catalog.json'
        d.sm.profile.return_value = d.home/'ContourTrackPainter'
        d.sm.private_file = management.private_file
        d.sm.complete = management.complete
        d.sm.read = management.read
        d.sm.regular = lambda p: p
        workspace = d.sm.profile()/'Workspace'
        source = workspace/'builds'/'project'
        row = dict(stage=d.stage, state='installed', level=d.row['level'], build=d.game.build,
                   workspace=str(workspace), source=str(source), files=d.row['files'],
                   owner=str(workspace/'engine-state/installed.json'),
                   destination=str(d.mods), physical_destination=str(d.mods))
        d.sm.registry.return_value = dict(stages={d.stage:row})
        return row

    def test_clean_first_install_and_independent_stage_records(self):
        d = self.driver
        for slug in recipe.STAGES:
            self.registration(slug)
            d.sm.registry.return_value = dict(stages={'lidar-123456789abc':dict(state='installed')})
            self.assertEqual(d.status(), ['install'])
            self.assertIsNone(d.stale)

    def test_only_an_abandoned_listing_can_be_replaced(self):
        d = self.driver
        for slug in recipe.STAGES:
            row = self.registration(slug)
            before = json.dumps(row)
            self.assertEqual(d.status(), ['install'])
            self.assertEqual(d.stale, row)
            self.assertEqual(json.dumps(row), before)
            self.assertFalse(Path(row['workspace']).exists())
            self.assertFalse(d.journal.exists())
            self.assertEqual(list(d.mods.iterdir()), [])

    def test_never_claim_an_editor_install(self):
        d = self.driver
        row = self.registration()
        file = d.mods/next(iter(row['files']))
        file.write_bytes(b'edited stage')
        with self.assertRaisesRegex(worker.OwnershipError, 'original tool'):
            d.status()
        self.assertEqual(file.read_bytes(), b'edited stage')
        file.unlink()
        owner = Path(row['owner'])
        owner.parent.mkdir(parents=True)
        owner.write_text(json.dumps(dict(destination=str(d.mods), files=row['files'])))
        with self.assertRaises(worker.OwnershipError):
            d.status()
        owner.write_text(json.dumps(dict(destination=str(d.mods), files={})))
        source = Path(row['source'])
        source.mkdir(parents=True)
        for state in ('installed', 'uninstalled'):
            (source/'installation.json').write_text(json.dumps(dict(state=state, stage=d.stage,
                source=str(source), destination=str(d.mods))))
            if state == 'installed':
                with self.assertRaises(worker.OwnershipError):
                    d.status()
            else:
                self.assertEqual(d.status(), ['install'])

    def test_unavailable_or_ambiguous_evidence_stays_blocked(self):
        d = self.driver
        row = self.registration()
        for file in (Path(row['owner']), Path(row['owner']).parent/'menu-swap-pending.json',
                     d.install.RECEIPT.parent/'menu-swap-pending.json',
                     Path(row['source'])/'driver.json', d.install._catalog_path(d.stage)):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b'invalid')
            with self.assertRaises(worker.OwnershipError):
                d.status()
            self.assertEqual(file.read_bytes(), b'invalid')
            file.unlink()
        row = self.registration()
        d.apps.existing.return_value = 'managed by Windows'
        with self.assertRaises(worker.OwnershipError):
            d.status()
        other = d.home/'missing'
        row.update(workspace=str(other), source=str(other/'builds/project'),
                   owner=str(other/'engine-state/installed.json'))
        d.apps.existing.return_value = None
        with self.assertRaises(worker.OwnershipError):
            d.status()

    def test_conflict_codes_are_specific_and_do_not_leak_paths(self):
        d = self.driver
        for code, patch_row in [('RECORD',dict(state='incomplete')), ('GAME',dict(destination='elsewhere')),
                                ('RECORD',dict(physical_destination=42)), ('RECORD',dict(stage='different')),
                                ('SOURCE',dict(source=str(d.home/'private'))),('WORKSPACE',dict(files={}))]:
            self.registration().update(patch_row)
            with self.assertRaises(worker.OwnershipError) as error:
                d.status()
            self.assertEqual(error.exception.code, code)
            self.assertNotIn(str(d.home), str(error.exception))

    def test_newly_claimed_listing_blocks_approval_before_writes(self):
        d = self.driver
        row = self.registration()
        self.assertEqual(d.status(), ['install'])
        d.review = dict(action='install', id='test', old=None, stale=d.stale)
        d.sm.registry.return_value = dict(stages={})
        with self.assertRaisesRegex(ValueError, 'listing changed'):
            d.apply('test')
        d.sm.registry.return_value = dict(stages={d.stage:row})
        (d.mods/next(iter(row['files']))).write_bytes(b'now owned')
        with self.assertRaises(worker.OwnershipError):
            d.apply('test')
        d.install.apply.assert_not_called()
        self.assertFalse(d.journal.exists())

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
