"""These checks have no dependency on a game, registry or prepared Windows runtime."""
import base64
import io
import json
import os
import subprocess
import zlib
from zipfile import ZipFile, ZIP_DEFLATED
from pathlib import Path
import sys
import tarfile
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
import stage_doctor
import launcher_compat
import launcher_zip
import gold_hill_kit
import unpack_runtime
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app/engine/remixer'))
import stage_management as management


class LauncherZipTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.group, self.name = launcher_zip.identity(dict(slug='panuco-forward', version=7))
        self.zip = self.folder/self.name
        self.expected = {}
        for role in ('world', 'paint', 'menu'):
            for ext in ('.pak', '.utoc', '.ucas'):
                name = role+ext
                data = name.encode()
                (self.folder/name).write_bytes(data)
                self.expected[name] = len(data), recipe.digest(data)

    def test_distinct_exports_for_approved_editions_only(self):
        groups, names = set(), set()
        for slug, edition in source_recipe.EDITIONS.items():
            row = source_recipe.reference(slug)
            group, name = launcher_zip.identity(row)
            groups.add(group)
            names.add(name)
            self.assertEqual(name, f'Contour-{slug.title()}-Edition-{edition}.zip')
            self.assertEqual(group, 'Contour '+slug.title().replace('-', ' '))
            self.assertEqual(len(launcher_zip.expected_files(row)), 9)
            with self.assertRaises(stage_doctor.Issue):
                launcher_zip.identity(row | dict(version=edition+1))
            path = self.folder/name
            launcher_zip.write_zip(self.folder, path, self.expected, group)
            with self.assertRaises(stage_doctor.Issue):
                launcher_zip.verify_zip(path, self.expected, 'Another Stage')
        self.assertEqual(len(groups), len(recipe.STAGES))
        self.assertEqual(len(names), len(recipe.STAGES))

    def test_only_one_launcher_item_no_private_metadata(self):
        (self.folder/'private.json').write_bytes(b'secret')
        launcher_zip.write_zip(self.folder, self.zip, self.expected, self.group)
        with ZipFile(self.zip) as archive:
            self.assertEqual(archive.namelist(), [self.group+'/'+n for n in sorted(self.expected)])
        with ZipFile(self.zip, 'a') as archive:
            archive.writestr('unexpected.pak', b'')
        with self.assertRaises(stage_doctor.Issue):
            launcher_zip.verify_zip(self.zip, self.expected, self.group)

    def test_edited_file_never_published(self):
        (self.folder/'menu.ucas').write_bytes(b'changed!!')
        with self.assertRaises(stage_doctor.Issue):
            launcher_zip.write_zip(self.folder, self.zip, self.expected, self.group)
        self.assertFalse(self.zip.exists())

    def test_existing_file_is_never_replaced(self):
        self.zip.write_bytes(b'preserve')
        with self.assertRaises(stage_doctor.Issue):
            launcher_zip.write_zip(self.folder, self.zip, self.expected, self.group)
        self.assertEqual(self.zip.read_bytes(), b'preserve')

    def test_zip_reuse_never_starts_an_install_or_reads_mod_tables(self):
        import os
        target = self.folder/'ContourDrivers/Exports'
        target.mkdir(parents=True)
        dest = target/self.name
        launcher_zip.write_zip(self.folder, dest, self.expected, self.group)
        row = dict(slug='panuco-forward', version=7)
        with (patch.dict(os.environ, LOCALAPPDATA=str(self.folder)),
              patch.object(launcher_zip, 'game_root', return_value=self.folder/'game'),
              patch.object(source_recipe, 'inspect', return_value=row),
              patch.object(launcher_zip, 'send'), patch.object(worker, 'session', side_effect=AssertionError),
              patch.object(launcher_zip, 'expected_files', return_value=self.expected),
              patch.object(launcher_zip.menu_audit.Audit, 'inspect', side_effect=AssertionError)):
            self.assertEqual(launcher_zip.export(stage_doctor.Report(), self.folder), dest)
            dest.write_bytes(b'wrong')
            with self.assertRaises(stage_doctor.Issue) as stop:
                launcher_zip.export(stage_doctor.Report(), self.folder)
            self.assertEqual(stop.exception.code, 'ZIP-EXISTS')


class BuildDirectoryTests(unittest.TestCase):
    @staticmethod
    def windows_error(number):
        error = OSError('PRIVATE')
        error.winerror = number
        return error

    @unittest.skipUnless(os.name == 'nt', 'Windows path handling')
    def test_assembly_can_reopen_and_remove_deep_world_after_cache_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            for layout in ('builds/'+'b'*32, 'Exports/build-12345678'):
                folder = base/'profile-for-the-gold-hill-test'/'ContourDrivers'/layout
                folder.mkdir(parents=True)
                with source_recipe.build_directory(source_recipe._assembly_parent(folder), 'assembly-') as name:
                    self.assertTrue(name.startswith('\\\\?\\'))
                    cache = Path(name)/'tracks/lidar-8c25e502748d/native-cache'
                    staging = cache/'ground-12345678'
                    staging.mkdir(parents=True)
                    index = 'pakchunk99-ContourLidarWorld8c25e502748df817624e_9_P.utoc'
                    (staging/index).write_bytes(b'world')
                    final = cache/('c'*64)
                    staging.rename(final)
                    self.assertGreaterEqual(len(str(final/index)[4:]), 260)
                    self.assertEqual((final/index).read_bytes(), b'world')
                self.assertEqual(list(folder.iterdir()), [])

    @unittest.skipUnless(os.name == 'nt', 'Windows path handling')
    def test_assembly_rejects_noncanonical_or_nonlocal_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for folder in (Path('relative'), root/'..', Path(r'\\server\share\build'),
                           Path('\\\\?\\'+str(root))):
                with self.assertRaises(stage_doctor.Issue) as error:
                    source_recipe._assembly_parent(folder)
                self.assertEqual(error.exception.code, 'REDIRECT')

    def test_late_file_retries_only_assembly_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            game = SimpleNamespace(build=recipe.BUILD, paks=folder/'acr/Content/Paks')
            data = b'checked output'
            files = {'test.pak':dict(role='world', bytes=len(data), sha256=recipe.digest(data))}
            row = dict(slug='el-habal', version=7, files=files)
            rmdir = os.rmdir
            attempts = []

            def late_file(path, *args, **kwargs):
                root = Path(path)
                if root.name.startswith('assembly-') and root.parent.samefile(folder):
                    attempts.append(root)
                    if len(attempts) == 1:
                        (root/'late').touch()
                        if os.name != 'nt':
                            raise self.windows_error(145)
                return rmdir(path, *args, **kwargs)

            def cook():
                root = Path(start.call_args.kwargs['env']['CONTOUR_DATA'])
                self.assertEqual(start.call_args.args[0][-1], str(root))
                self.assertTrue(root.parent.samefile(folder))
                (root/'output').mkdir()
                (root/'output/test.pak').write_bytes(data)
                return 0

            with (patch.object(source_recipe, 'inspect', return_value=row),
                  patch.object(source_recipe, 'reference', return_value=row),
                  patch.object(subprocess, 'Popen') as start,
                  patch.object(os, 'rmdir', late_file), patch.object(source_recipe.time, 'sleep') as sleep):
                start.return_value.__enter__.return_value.wait.side_effect = cook
                source_recipe.reconstruct(folder/'stage.recipe', folder, game, row, Mock())
                start.assert_called_once()
                sleep.assert_called_once()
            self.assertEqual(len(attempts), 2)
            self.assertEqual(attempts[0], attempts[1])
            self.assertEqual(list(folder.iterdir()), [folder/'test.pak'])
            self.assertEqual((folder/'test.pak').read_bytes(), data)

    def test_export_handles_transient_locks_and_bounds_persistent_failure(self):
        with patch.object(source_recipe.time, 'sleep') as sleep, patch.object(tempfile, 'TemporaryDirectory') as temp:
            cleanup = temp.return_value.cleanup
            cleanup.side_effect = [self.windows_error(n) for n in (5, 32, 33)] + [None]
            with source_recipe.build_directory('exports', 'build-'):
                pass
            self.assertEqual(sleep.call_count, 3)
            sleep.reset_mock()
            cleanup.side_effect = self.windows_error(145)
            with self.assertRaises(stage_doctor.Issue) as caught:
                with source_recipe.build_directory('exports', 'build-'):
                    pass
            self.assertEqual(sleep.call_count, 5)
            report = stage_doctor.Report()
            report.phase = 'EXPORT'
            result = report.result(caught.exception)
            self.assertEqual(result['labels'], ['TEMP-CLEANUP-EXPORT'])
            self.assertIn('win32=145', result['report'])
            self.assertNotIn('PRIVATE', result['report'])

    def test_original_build_error_survives_both_cleanup_failures(self):
        report = stage_doctor.Report()
        report.issue('SPACE')
        driver = Mock()
        driver.cleanup.side_effect = self.windows_error(32)
        def prepare(action):
            with source_recipe.build_directory('fixture', 'assembly-'):
                raise stage_doctor.BuildFailure('doctor-site new_stage_cook.py 123')
        driver.prepare.side_effect = prepare
        with (patch.object(tempfile, 'TemporaryDirectory') as temp,
              patch.object(sys, 'stdin', io.StringIO('install\n')), patch.object(source_recipe.time, 'sleep') as sleep,
              self.assertRaises(stage_doctor.BuildFailure) as caught):
            temp.return_value.cleanup.side_effect = self.windows_error(145)
            worker.transaction(driver, report)
        self.assertEqual(sleep.call_count, 5)
        result = report.result(caught.exception)
        self.assertEqual(result['labels'], ['REBUILD-REVIEW', 'SPACE-OPEN', 'TEMP-CLEANUP-REVIEW'])
        self.assertIn('new_stage_cook.py line 123', result['report'])
        self.assertNotIn('PRIVATE', result['report'])
        driver.apply.assert_not_called()

    def test_other_errors_are_not_retried(self):
        work = Mock()
        work.cleanup.side_effect = self.windows_error(112)
        with self.assertRaises(OSError):
            source_recipe._cleanup(work)
        work.cleanup.assert_called_once()


class RecipeTests(unittest.TestCase):
    def test_painted_scenery_must_exist_in_stock_index(self):
        doc = dict(added=[dict(asset='/Game/Props/Table')]*12)
        source_recipe.check_scenery(doc, {'acr/Content/Props/Table.uasset': 1})
        with self.assertRaises(stage_doctor.Issue) as missing:
            source_recipe.check_scenery(doc, {'acr/Content/Other/Table.uasset': 1})
        self.assertEqual(missing.exception.code, 'STOCK-SCENERY')

    def test_gold_hill_is_the_twelve_table_copy(self):
        key, title, km = recipe.STAGES['gold-hill']
        self.assertEqual((key, title), ('lidar-8c25e502748d', 'FENCING/CONES TEST - Dunes'))
        row = source_recipe.reference('gold-hill')
        start, _, _, finish = row['timing_gates_m']
        self.assertEqual(start, 16)
        self.assertAlmostEqual(finish-start, km*1000)
        self.assertEqual(round(1000*km), 69)
        table = dict(asset='/Game/Props/Dressing/OutdoorTableA/SM_OutdoorTableA',
                     x=0, y=0, scale=1, angle=0, radius=1, id='table')
        doc = dict(stage=key, format='elatia-painter/1', revision='rev', removed=[],
                   far_away=dict(preset='elatia_360', variation=0, lighting='soft'),
                   added=[table | dict(id=str(i)) for i in range(12)], road_texture_width_m=5.5)
        count = export_source.INPUTS['gold-hill'][2]
        clean = export_source.painting(doc, key, count)
        self.assertEqual(clean['far_away'], dict(preset='elatia_360', variation=0))
        self.assertEqual(clean['added'], doc['added'])
        self.assertIn('lighting', doc['far_away'])
        for change in (dict(added=doc['added'][:-1]), dict(stage_dressing={}),
                       dict(added=doc['added'][:-1]+[table | dict(asset='/Game/Other')])):
            with self.assertRaises(ValueError):
                export_source.painting(doc | change, key, count)

    def test_compact_runtime_only_creates_new_library_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            def extract(name, kind=tarfile.REGTYPE):
                with tarfile.open(root/'libraries.tar.xz', 'w:xz') as archive:
                    member = tarfile.TarInfo(name)
                    member.type = kind
                    archive.addfile(member)
                unpack_runtime.unpack(root)
            extract('runtime/node/fixture')
            self.assertTrue((root/'runtime/node/fixture').is_file())
            with self.assertRaises(FileExistsError):
                extract('runtime/node/fixture')
            with self.assertRaises(ValueError):
                extract('runtime/link', tarfile.SYMTYPE)
            for name in ('worker.py', 'runtime/../worker.py', 'runtime/data:stream'):
                with self.assertRaises(ValueError):
                    extract(name)
            self.assertFalse((root/'worker.py').exists())
            with self.assertRaises(ValueError):
                gold_hill_kit.assemble(root/'libraries.tar.xz', root/'kit.zip', False)
            self.assertFalse((root/'kit.zip').exists())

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

    def test_imperial_menu_and_output_priorities(self):
        for slug, old in [('el-habal', 7), ('panuco-forward', 8), ('free-draw-hairpin', 1)]:
            row = source_recipe.reference(slug)
            self.assertEqual(row['version'], old+1)
            self.assertEqual(launcher_zip.MENUS[slug, old], launcher_zip.MENUS[slug, old+1])
            self.assertNotEqual(launcher_zip.identity(row)[1], launcher_zip.identity(dict(row, version=old))[1])
            self.assertEqual(len(launcher_zip.expected_files(row)), 9)

    def test_two_pinned_documents_and_exact_stage_image(self):
        key = recipe.STAGES['el-habal'][0]
        frame = b'approved frame'
        def sample(extra=False, photo=False, png=frame, crop=True):
            stream = io.BytesIO()
            with ZipFile(stream, 'w', ZIP_DEFLATED) as archive:
                archive.writestr('road.json', b'{}')
                doc = dict(stage=key, revision='a'*64, removed=[])
                if photo:
                    doc['loading_photo'] = {}
                archive.writestr('painting.json', json.dumps(doc))
                if png is not None:
                    archive.writestr('loading.png', png)
                if crop:
                    archive.writestr('imperial.f32', b'elevation')
                archive.writestr('edge.json', b'[]')
                archive.writestr('camber.json', b'[]')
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
        for payload in (sample(crop=False), sample(extra=True), sample(photo=True), sample(png=None), sample(png=b'wrong')):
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
            castle = slug == 'castle-creek'
            version = {'gold-hill': 1, 'free-draw-hairpin': 2, 'panuco-forward': 9}.get(slug, 8)
            self.assertEqual(row['version'], version)
            if castle:
                self.assertEqual(row['timing_gates_m'][::3], [40., 6740.])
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
                target = source_recipe.release_name(name, f['role'], row['version'])
                if f['role'] == 'paint':
                    self.assertIn(f'_{81+version}_P.', target)
                else:
                    self.assertEqual(name, target)

    def test_castle_creek_stop_control(self):
        from compare_source import check_castle_finish
        gates = source_recipe.reference('castle-creek')['timing_gates_m']
        role = 'BC_StopMarshalEndSequence'
        cell = dict(marshals={role: {}}, child_trigger_links=[['event', 'ComeCloser', role+'_C']])
        world = dict(sector_stations_m=gates, surveyed_finish_runout_m=357.1535,
                     restored_sequence_cells={'end': cell})
        audit = dict(timing_gates_m=gates, native_world=world)
        check_castle_finish(audit)
        for change in (dict(surveyed_finish_runout_m=120.), dict(sector_stations_m=gates[:-1]),
                       dict(restored_sequence_cells={'end': cell | dict(child_trigger_links=[])})):
            with self.assertRaises(ValueError):
                check_castle_finish(audit | dict(native_world=world | change))

    def test_only_the_requested_forward_stages(self):
        self.assertEqual(set(recipe.STAGES), {'el-habal','panuco-forward','castle-creek','free-draw-hairpin','gold-hill'})
        for slug, (stage, name, km) in recipe.STAGES.items():
            row = dict(stage=stage, title=name, slug=slug, level='ContourLidar'+stage[6:],
                       game_build=recipe.BUILD, format=recipe.FORMAT, version=1, reverse=False,
                       timing_gates_m=[0, km*1000/3, km*2000/3, km*1000])
            recipe.check_header(row)
            for change in (dict(stage='lidar-ffffffffffff'), dict(game_build='1'), dict(reverse=True),
                           dict(version=0), dict(timing_gates_m=[1, 3, 2, 4])):
                with self.assertRaises(ValueError):
                    recipe.check_header(row | change)


class CrowdTests(unittest.TestCase):
    def test_turn_direction_wrap_and_crest(self):
        import numpy as np
        from crowd_banks import highlights
        station = np.arange(321.)
        for sign in (1, -1):
            heading = np.radians(175 + sign*np.clip(4*(station-90), 0, 90))
            points = np.c_[np.cumsum(np.cos(heading)), np.cumsum(np.sin(heading)),
                           -.08*abs(station-230)]
            sites = list(highlights(SimpleNamespace(station=station, points=points), 0, 320))
            self.assertEqual(len(sites), 2)
            self.assertLess(abs(sites[0][0]-101), 12)
            self.assertEqual(sites[0][1], sign)
            self.assertAlmostEqual(sites[1][0], 230)

    def test_gap_targets_stay_inside_timing_lines(self):
        from crowd_banks import quiet_stretches
        targets = list(quiet_stretches(40, 440, [8, 90, 380, 500]))
        self.assertEqual(targets, [148, 206, 264, 322])

    def test_fixed_actors_barriers_and_escape_strips(self):
        import numpy as np
        from crowd_banks import fixed_sites
        with patch('crowd_banks.escape_lane', return_value=np.array([[8., 9.], [8., 10.]])):
            tree = fixed_sites(None, None, [[3., 1., 0., .5, 2.]],
                               [([0., 2., 0.], [6., 2., 0.])], [dict(s=2., offset=1.)])
        self.assertLess(tree.query([[3., 1.], [3., 2.], [8., 10.]])[0].max(), .25)

    def test_replay_checks_every_visible_leg_of_a_switchback(self):
        import numpy as np
        from crowd_banks import replay_clear
        views = [(np.array([0., 0., 2.]), np.array([[10., 0., 1.]]))]
        self.assertFalse(replay_clear([5., 0., 0.], views))
        self.assertTrue(replay_clear([5., 4., 0.], views))

    def test_repeated_group_plan_preserves_exclusions_and_budget(self):
        import numpy as np
        from crowd_banks import supplement
        from scipy.spatial.distance import pdist
        s = np.arange(321.)
        track = SimpleNamespace(station=s, width=np.full_like(s, 6.), points=np.c_[s, s*0, s*0],
                                ground=SimpleNamespace(sample=lambda x, y: (0., 0.)),
                                anchor=lambda x, y: (x, y, abs(y)-3, (0., 0.)))
        sizes = [12, 10, 4]

        def plan(block):
            return list(supplement(track, 0, 320, sizes, [], [], [[64, 1, 6.]],
                                   [[60, 8, 0, .5, 2]], [], [], lambda pts: np.ones(len(pts)),
                                   lambda at, side: np.full(np.shape(at), block or side < 0), None))

        self.assertFalse(plan(True))
        groups = plan(False)
        for index, poses in groups:
            self.assertEqual(len(poses), sizes[index])

        def positions(groups):
            return np.array([pt for _, poses in groups for _, _, pt, _ in poses])

        pts = positions(groups)
        self.assertGreater(len(pts), 12)
        self.assertLessEqual(len(pts), 320*.34)
        np.testing.assert_array_equal(pts, positions(plan(False)))
        self.assertGreaterEqual(pdist(pts).min(), 1.)
        self.assertTrue(np.all(pts[:, 1] > 0))
        self.assertTrue(np.all(pts[abs(pts[:, 0]-64) < 11, 1] >= 7))


class DriverTests(unittest.TestCase):
    def test_doctor_every_code_has_support_guidance(self):
        guide = Path(__file__).with_name('STAGE-DOCTOR.md').read_text(encoding='utf8')
        host = {'HOST-'+step for step in ('TEMP', 'EXTRACT', 'KIT', 'RECIPE', 'MAINTENANCE',
                                          'UNPACK', 'WORKER', 'REPLY', 'LAUNCH')}
        for code in set(stage_doctor.HELP) | host:
            with self.subTest(code=code):
                self.assertIn('`'+code+'`', guide)
                if code in stage_doctor.HELP:
                    self.assertTrue(stage_doctor.HELP[code].strip())

    def setUp(self):
        self.driver = worker.Driver.__new__(worker.Driver)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = Path(self.tmp.name).resolve()
        self.driver.home = home
        self.driver.base = home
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

    def test_refuse_incomplete_packages_and_allow_empty_folder(self):
        for path in (self.driver.mods/'foreign.utoc', self.driver.game.paks/'foreign.pak'):
            path.write_bytes(b'private')
            with self.assertRaises(ValueError):
                self.driver.check_mods()
            self.assertEqual(path.read_bytes(), b'private')
            path.unlink()
        (self.driver.mods/'another-mod').mkdir()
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

    def doctor_fixture(self):
        d = self.driver
        row = self.registration()
        d.sm.MENU_FILE = management.MENU_FILE
        d.kit = d.home/'kit'
        d.kit.mkdir()
        (d.kit/'stage.recipe').write_bytes(b'fixture')
        d.record['bytes'] = 1024
        return d, row

    def test_gold_hill_before_el_habal_distinguishes_stage_and_shared_menu(self):
        d, _ = self.doctor_fixture()
        d.stage = recipe.STAGES['el-habal'][0]
        gold = source_recipe.reference('gold-hill')
        menu = ['pakchunk99-ContourMenuLidar'+gold['stage'][6:]+'_81_P'+ext
                for ext in management.EXTENSIONS]
        names = list(gold['files']) + menu
        receipt = dict(destination=str(d.mods), files=dict.fromkeys(names, 'PRIVATE_DIGEST'))
        d.install.RECEIPT.write_text(json.dumps(receipt))
        for name in names:
            self.make_file(name)
        self.assertEqual(d.status(), ['install'])
        data = next(n for n in gold['files'] if n.endswith('.ucas'))
        (d.mods/data).unlink()
        with self.assertRaises(worker.OwnershipError) as caught:
            d.status()
        self.assertEqual(caught.exception.code, 'MISSING')
        report = stage_doctor.Report()
        d.check_mods(True, report=report)
        self.assertIn('Missing managed files — gold-hill — 1', report.facts)
        self.assertNotIn('PRIVATE_DIGEST', report.result()['report'])
        d.stage = gold['stage']
        d.game.index = {}
        with patch('worker.menu_audit.Audit') as audit:
            audit.return_value.notes = []
            d.check_mods(True)
            self.assertEqual(set(audit.return_value.inspect.call_args.kwargs['incomplete']), {'gold-hill'})
        del d.game.index
        for name in menu:
            (d.mods/name).unlink()
        for slug in ('gold-hill', 'el-habal'):
            d.stage = recipe.STAGES[slug][0]
            report = stage_doctor.Report()
            d.check_mods(True, report=report)
            self.assertIn('Missing managed files — shared menu — 3', report.facts)
            self.assertEqual(report.result()['code'], 'MISSING-MENU')
            with self.assertRaises(worker.OwnershipError) as caught:
                d.check_mods(True)
            self.assertEqual(caught.exception.code, 'MISSING-MENU')
        self.assertEqual(json.loads(d.install.RECEIPT.read_bytes()), receipt)
        self.assertEqual(len(list(d.mods.iterdir())), 5)

    def test_receipt_from_another_game_never_prompts_stage_repair(self):
        d, _ = self.doctor_fixture()
        d.install.RECEIPT.write_text(json.dumps(dict(destination=str(d.home/'other'), files={})))
        with self.assertRaises(stage_doctor.Issue) as caught:
            d.check_mods(True)
        self.assertEqual(caught.exception.code, 'GAME')

    def test_doctor_reports_both_conflicts_in_one_read_only_pass(self):
        d, row = self.doctor_fixture()
        row['title'] = 'PRIVATE_PROJECT'
        row['files'] = {}
        folder = d.mods/'AcrLauncher Merged Tables'
        folder.mkdir()
        for ext in ('utoc', 'ucas', 'pak'):
            (folder/('PRIVATE_MOD.'+ext)).write_bytes(b'PRIVATE_DATA')
        before = {p: p.read_bytes() for p in d.home.rglob('*') if p.is_file()}
        report = stage_doctor.Report()
        report.profile(d.sm, d.base)
        report.scan(d)
        with self.assertRaises(worker.OwnershipError) as caught:
            d.status()
        result = report.result(caught.exception)
        self.assertEqual(result['issues'], 2)
        self.assertEqual(result['code'], 'LIST-EMPTY')
        self.assertEqual(result['labels'], ['LIST-EMPTY-OPEN', 'TABLES-PACKAGES-OPEN'])
        for item in ('LIST-EMPTY-OPEN', 'TABLES-PACKAGES-OPEN', '1 PAK, 1 UTOC, 1 UCAS',
                     'default editor', 'Space for install'):
            self.assertIn(item, result['report'])
        for private in (str(d.home), 'PRIVATE', row['source'], row['owner']):
            self.assertNotIn(private, json.dumps(result))
            self.assertNotIn(private, result['report'])
        self.assertEqual(before, {p: p.read_bytes() for p in d.home.rglob('*') if p.is_file()})
        d.install.apply.assert_not_called()
        d.sm.atomic.assert_not_called()
        d.apps.reg.CreateKeyEx.assert_not_called()

    def test_doctor_root_causes_do_not_collapse_to_workspace(self):
        d = self.driver
        for patch_row, code in [(dict(build='earlier'), 'OLD-BUILD'), (dict(level='wrong'), 'WORLD'),
                                (dict(owner='elsewhere'), 'OWNER-PATH'), (dict(owner=None), 'OWNER-PATH'),
                                (dict(files=None), 'LIST-INVALID'), (dict(files={'other':{}}), 'FILE-SET')]:
            self.registration().update(patch_row)
            with self.assertRaises(worker.OwnershipError) as caught:
                d.current()
            self.assertEqual(stage_doctor.error_code(caught.exception), code)

    def test_doctor_space_running_game_and_changed_windows_entry(self):
        d, _ = self.doctor_fixture()
        d.sm.registry.return_value = dict(stages={})
        d.apps.existing.return_value = 'PRIVATE_COMMAND'
        d.sm.game_closed.side_effect = RuntimeError('Close ACR before changing installed mod files')
        report = stage_doctor.Report()
        with patch('stage_doctor.shutil.disk_usage', return_value=SimpleNamespace(total=10**10, free=1)):
            report.scan(d)
        result = report.result()
        self.assertEqual(set(report.findings), {'RUNNING', 'WINDOWS-ENTRY', 'SPACE'})
        self.assertNotIn('PRIVATE_COMMAND', result['report'])
        self.assertIn('workspace + maintenance + game', result['report'])
        self.assertIn('free another', result['report'])

    def test_doctor_partial_scan_and_recovery_have_priority_over_normal_actions(self):
        d, _ = self.doctor_fixture()
        d.journal.write_text(json.dumps(dict(new=dict(stage=d.stage, title='PRIVATE_TITLE'))))
        d.sm.registry.side_effect = ValueError('PRIVATE_PROFILE')
        d.sm.pending.return_value = ['PRIVATE_OPERATION']
        (d.mods/'PRIVATE_MOD.utoc').write_bytes(b'')
        report = stage_doctor.Report()
        report.profile(d.sm, d.base)
        report.scan(d)
        self.assertEqual(d.status(), ['recover'])
        result = report.result()['report']
        for item in ('RECORD-OPEN','REMOVAL-OPEN','LAUNCHER-INCOMPLETE-OPEN','pending for panuco-forward','deferred'):
            self.assertIn(item, result)
        self.assertNotIn('PRIVATE', result)

    def test_unknown_report_is_repeatable_and_never_copies_arbitrary_text(self):
        report = stage_doctor.Report()
        report.phase, report.action = 'APPLY', 'update'
        report.step = 'game files'
        a = report.result(RuntimeError(r'C:\Users\PRIVATE\file'), journal=True)
        b = report.result(RuntimeError('PRIVATE_OTHER'), journal=True)
        self.assertEqual(a,b)
        self.assertRegex(a['code'], r'^UNKNOWN-[A-F0-9]{8}$')
        self.assertIn('pending', a['report'])
        self.assertNotIn('PRIVATE', json.dumps(a))
        report.step = 'Windows registration (rolled back)'
        self.assertEqual(report.result(RuntimeError('message'))['code'], 'REGISTER')
        report.step = 'rollback after Windows registration'
        self.assertEqual(report.result(RuntimeError('message'))['code'], 'RECOVERY')

    def test_doctor_child_log_and_private_fields_stay_local(self):
        error = stage_doctor.BuildFailure('doctor-site new_stage_cook.py 123')
        self.assertIn('new_stage_cook.py line 123',stage_doctor.origin(error))
        for tail in ('PRIVATE', 'doctor-site PRIVATE.py 123', 'doctor-site recipe.py 2\nPRIVATE'):
            error = stage_doctor.BuildFailure(tail)
            self.assertNotIn('PRIVATE', json.dumps(stage_doctor.Report().result(error)))

    @patch.dict(os.environ, CONTOUR_SETUP_FOLDER='')
    def test_doctor_game_detection_and_error_protocol(self):
        import bootstrap
        def library(name, build=recipe.BUILD):
            game = self.driver.home/name/'steamapps/common/ACR'
            paks = game/'acr/Content/Paks'
            paks.mkdir(parents=True)
            for stem in ('global', 'pakchunk0-Windows'):
                for ext in ('.ucas', '.utoc'):
                    (paks/(stem+ext)).write_bytes(b'fixture')
            (game.parent.parent/'appmanifest_3917090.acf').write_text(
                f'"appid" "3917090" "installdir" "ACR" "buildid" "{build}"')
            return game

        good, other, old = library('Pánuco [SSD]'), library('other'), library('old', '12345')
        broken = library('broken')
        (broken/'acr/Content/Paks/pakchunk0-Windows.ucas').unlink()
        for choices, why in [([], 'STEAM-NONE'), ([good, other], 'STEAM-MULTIPLE'),
                             ([old], 'STEAM-BUILD'), ([broken], 'STEAM-FILES')]:
            report = stage_doctor.Report()
            with patch.object(bootstrap, 'discover', return_value=choices), self.assertRaises(stage_doctor.Issue) as error:
                worker.game_root(report)
            self.assertEqual(error.exception.code, why)
            if why == 'STEAM-BUILD':
                self.assertIn('ACR build — 12345', report.facts)
        with patch.object(bootstrap, 'discover', return_value=[old, broken, good, good/'..'/'ACR']):
            self.assertEqual(worker.game_root(), good)
        with patch.object(bootstrap, 'discover', return_value=[]):
            self.assertEqual(worker.game_root(hint=str(good)), good)
        with patch.object(bootstrap, 'discover', side_effect=AssertionError):
            os.environ['CONTOUR_SETUP_FOLDER'] = str(other)
            self.assertEqual(worker.game_root(hint=str(good)), other)
            os.environ['CONTOUR_SETUP_FOLDER'] = str(good.parent)
            with self.assertRaises(stage_doctor.Issue) as invalid:
                worker.game_root(hint=str(good))
            self.assertEqual(invalid.exception.code, 'STEAM-MANIFEST')
        with patch.object(worker, 'session', side_effect=PermissionError('PRIVATE')), \
                patch('sys.stdout', new_callable=io.StringIO) as stream:
            self.assertEqual(worker.main(), 1)
        response = json.loads(stream.getvalue())
        self.assertEqual(response['doctor']['code'], 'ACCESS')
        self.assertNotIn('PRIVATE', stream.getvalue())

    def test_isolated_setup_ignores_broken_editor_and_developer_overrides(self):
        import application
        config = self.driver.home/'setup.json'
        config.write_bytes(b'{PRIVATE')
        report = stage_doctor.Report()
        with patch.object(application, 'SETTINGS', config), patch.dict(os.environ,
                CONTOUR_SETUP_STOCK_ONLY='1', CONTOUR_DATA=str(self.driver.home), ACR_STAGE_LAB='PRIVATE',
                ACR_OODLE_DLL='PRIVATE', NODE_OPTIONS='PRIVATE', NODE_PATH='PRIVATE'):
            self.assertEqual(worker.editor_hints(report), {})
            self.assertNotIn('PRIVATE', str(report.facts))
            self.assertEqual(application.configure(), self.driver.home)
            self.assertEqual(Path(os.environ['ACR_STAGE_LAB']), application.APP/'engine')
            for name in ('ACR_OODLE_DLL', 'NODE_PATH', 'NODE_OPTIONS'):
                self.assertNotIn(name, os.environ)

    def test_stock_reader_uses_literal_library_name(self):
        from stagegen.extract import iostore
        path = self.driver.home/'Pánuco [SSD]'
        path.mkdir()
        (path/'mod.utoc').touch()
        stock = path/'pakchunk0-Windows.utoc'
        stock.touch()
        with patch.dict(os.environ, CONTOUR_SETUP_STOCK_ONLY='1'), patch.object(iostore, 'Container') as read:
            iostore.GameFS(str(path))
            read.assert_called_once_with(str(stock))

    def test_diagnostic_phase_does_not_relabel_opening_findings(self):
        report = stage_doctor.Report()
        report.issue('SPACE')
        report.phase, report.action = 'REVIEW', 'repair'
        result = report.result(stage_doctor.Issue('CHANGED'))
        self.assertIn('CHANGED-REVIEW', result['report'])
        self.assertIn('SPACE-OPEN', result['report'])
        self.assertEqual(result['issues'], 2)

    def test_clean_first_install_and_independent_stage_records(self):
        d = self.driver
        for slug in recipe.STAGES:
            self.registration(slug)
            d.sm.registry.return_value = dict(stages={'lidar-123456789abc':dict(state='installed')})
            self.assertEqual(d.status(), ['install'])
            self.assertIsNone(d.stale)

    def test_merged_tables_only_ignores_empty_folder_and_inert_notes(self):
        d = self.driver
        folder = d.mods/'AcrLauncher Merged Tables'
        folder.mkdir()
        d.check_mods()
        (folder/'details.json').write_text('{}')
        d.check_mods()
        for name in ('menu.pak', 'nested', 'menu.utoc'):
            path = folder/name
            path.write_bytes(b'launcher')
            with self.assertRaises(worker.OwnershipError) as error:
                d.check_mods()
            self.assertEqual(error.exception.code, 'TABLES-UNKNOWN' if name == 'nested' else 'TABLES-PACKAGES')
            self.assertEqual(path.read_bytes(), b'launcher')
            path.unlink()

    def test_orphan_catalog_requires_same_stage_and_missing_menu(self):
        d = self.driver
        row = self.registration()
        row['title'] = 'Test'
        menu = 'pakchunk99-ContourMenuLidar'+d.stage[6:]+'_81_P.utoc'
        stage = dict(id=row['level']+'FullForward', name='Test (Forward)', world=row['level'], region='Local stages')
        catalog = dict(schema=1, build=row['build'], provider=menu, sha256='a'*64, stages=[stage])
        path = d.install._catalog_path(d.stage)
        path.write_text(json.dumps(catalog))
        self.assertEqual(d.status(), ['install'])
        self.assertEqual(d.stale_catalog, catalog)
        (d.mods/menu).write_bytes(b'active')
        with self.assertRaises(worker.OwnershipError):
            d.status()
        (d.mods/menu).unlink()
        stage['world'] = 'unrelated'
        path.write_text(json.dumps(catalog))
        with self.assertRaises(worker.OwnershipError):
            d.status()

    def test_editor_copy_requires_explicit_review_and_matching_receipts(self):
        d = self.driver
        d.game.paks = d.home/'game/acr/Content/Paks'
        d.mods = d.game.paks/'~mods'
        d.mods.mkdir(parents=True)
        row = self.registration()
        workspace = Path(row['workspace'])
        source = Path(row['source'])
        source.mkdir(parents=True)
        (source/'installation.json').write_text(json.dumps(row))
        d.install.RECEIPT = Path(row['owner'])
        d.install.RECEIPT.parent.mkdir(parents=True)
        hashes = {n:management.digest(self.make_file(n)) for n in row['files']}
        row['files'] = {n:dict(bytes=3, sha256=h) for n,h in hashes.items()}
        d.install.RECEIPT.write_text(json.dumps(dict(destination=str(d.mods), files=hashes)))
        d.home = worker.installation_home(d.base, d.game.paks.parents[2], d.sm, None)
        self.assertEqual(d.home, workspace)
        self.assertEqual(worker.installation_home(d.base, d.base/'other-game', d.sm, None), d.base)
        self.assertEqual(d.status(), ['replace'])
        self.assertRaises(ValueError, d.prepare, 'install')
        d.install.apply.assert_not_called()
        (d.mods/next(iter(hashes))).write_bytes(b'changed')
        with self.assertRaises(worker.OwnershipError):
            d.status()

    def make_file(self, name):
        path = self.driver.mods/name
        path.write_bytes(b'old')
        return path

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
        with self.assertRaisesRegex(worker.OwnershipError, 'Another Contour workspace'):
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
                                ('SOURCE',dict(source=str(d.home/'private'))),('LIST-EMPTY',dict(files={}))]:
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

    def test_editor_replacement_advances_local_priority_then_repairs_same_names(self):
        row = source_recipe.reference('el-habal')
        row['files'] = {source_recipe.release_name(n, f['role'], row['version']):f
                        for n,f in row['files'].items()}
        before = json.dumps(row)
        prior = {n.replace('_88_P.', '_89_P.') for n in row['files']}
        names = worker.placement_names(row, prior, reuse=False)
        self.assertEqual(sum('_90_P.' in n for n in names.values()), 3)
        self.assertEqual(worker.placement_names(row, names.values(), reuse=True), names)
        self.assertEqual(sum('_91_P.' in n for n in
                             worker.placement_names(row, names.values(), reuse=False).values()), 3)
        self.assertEqual(json.dumps(row), before)
        with self.assertRaises(stage_doctor.Issue):
            worker.placement_names(row, prior | set(names.values()), reuse=True)

    def test_editor_neighbor_needs_matching_registration_and_receipt(self):
        d, _ = self.doctor_fixture()
        d.sm.KEY = management.KEY
        d.home = d.sm.profile()/'Workspace'
        d.install.RECEIPT = d.home/'engine-state/installed.json'
        key = 'lidar-123456789abc'
        names = ['pakchunk99-ContourPaintLidar123456789abc_82_P'+ext for ext in management.EXTENSIONS]
        row = dict(stage=key, level='ContourLidar123456789abc', state='installed', build=d.game.build,
                   owner=str(d.install.RECEIPT), workspace=str(d.home), destination=str(d.mods),
                   physical_destination=str(d.mods), source=str(d.home/'builds'/'local'),
                   files={n:dict(sha256='hash') for n in names})
        d.sm.registry.return_value = dict(stages={key:row})
        owned = dict.fromkeys(names, 'hash')
        self.assertEqual(d.editor_neighbors(owned, True), (set(names), {row['level']}))
        d.sm._verify_private_packages.assert_called_once_with(row, d.mods)
        self.assertEqual(d.editor_neighbors(owned | {names[0]:'changed'}, False), (set(), set()))
        row['workspace'] = 'other'
        self.assertEqual(d.editor_neighbors(owned, False), (set(), set()))

    def test_version_order_and_immutable_release(self):
        for version, expected in [(1, 'update'), (2, 'repair'), (3, 'uninstall')]:
            self.driver.apps.existing = lambda stage: None
            self.driver.current = lambda: self.driver.record | dict(version=version)
            self.assertEqual(self.driver.status()[0], expected)
        self.driver.current = lambda: dict(version=2, components={'stage.recipe':'different'})
        with self.assertRaises(ValueError):
            self.driver.status()

    def test_same_edition_moves_legacy_stage_once(self):
        from menu_audit import COMMUNITY_LOCATION, LEVELS
        level = LEVELS['el-habal']
        self.driver.row = {'level': level}
        self.driver.apps.existing = lambda stage: None
        self.driver.check_mods = Mock()
        self.driver.record['bundle'] = 'new'
        self.driver.current = lambda: self.driver.record | {'bundle': 'old'}
        local = SimpleNamespace(tracks={level: ((level,), (level+'FullForward',), ('Wales',))})
        self.driver.menu = SimpleNamespace(local=local)
        self.assertEqual(self.driver.status(), ['update', 'uninstall'])
        local.tracks[level] = ((level,), (level+'FullForward',), (COMMUNITY_LOCATION,))
        self.assertEqual(self.driver.status(), ['repair', 'uninstall'])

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
        with patch('stage_doctor.shutil.disk_usage', return_value=SimpleNamespace(
                total=10**10, free=2*10**9)), self.assertRaises(ValueError):
            worker.check_space([('cache', self.driver.home, 500000000), ('game', self.driver.mods, 500000000)])



class LauncherTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.game = SimpleNamespace(paks=self.base/'acr/Content/Paks', contour_launcher=True)
        self.root = self.game.paks/'~mods'
        for name in launcher_compat.CATEGORIES:
            (self.root/name).mkdir(parents=True)
        self.dest = management.stage_directory(self.game)
        self.merge = self.root/launcher_compat.TABLES/'AcrLauncherTables_9_P'
        self.table = 'acr/Content/Data/Database/Main/TrackSelection/DT_Tracks.uasset'
        self.write(self.merge, self.table)

    @staticmethod
    def write(stem, path):
        from stagegen.build.iostore_write import ChunkIn, write_container
        stem.parent.mkdir(parents=True, exist_ok=True)
        write_container(str(stem), 42, [ChunkIn(bytes(12), b'fixture', path)], b'fixture')

    def findings(self):
        report = stage_doctor.Report()
        launcher_compat.scan(self.game, self.dest, report)
        return report.result()

    def test_launcher_exact_report_layout_and_nested_packages_are_read_only(self):
        self.assertTrue(launcher_compat.active(self.root, self.dest, self.base/'receipt', management))
        self.assertEqual(self.findings()['issues'], 0)
        self.write(self.root/'Cars/PRIVATE/Custom_3_P', 'acr/Content/Data/Vehicles/PRIVATE.uasset')
        self.write(self.root/'Stages/PRIVATE/Track_2_P', self.table)
        def snapshot():
            return {f: f.read_bytes() for f in self.root.rglob('*') if f.is_file()}
        before = snapshot()
        result = self.findings()
        self.assertEqual(result['issues'], 0)
        self.assertIn('3 indexed', result['report'])
        self.assertIn('1 of 5', result['report'])
        self.assertIn('launcher package detected', result['report'])
        self.assertNotIn('PRIVATE', result['report'])
        self.assertNotIn(str(self.root), result['report'])
        self.assertFalse(self.dest.exists())
        self.assertEqual(before, snapshot())

    def test_existing_editor_directory_requires_a_complete_recognized_launcher_merge(self):
        import menu_audit
        from stagegen.build.iostore_write import ChunkIn, write_container
        self.game.contour_launcher = False
        with self.assertRaises(stage_doctor.Issue) as error:
            launcher_compat.scan(self.game, self.root, root_merge=True)
        self.assertEqual(error.exception.code, 'TABLES-PACKAGES')
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).unlink()
        stem = self.merge.with_name('AcrLauncherTables_1000_P')
        write_container(str(stem), 42, [ChunkIn(bytes([i])*12, b'fixture', p)
                                        for i,p in enumerate(menu_audit.PATHS)], b'fixture')
        sources = []
        launcher_compat.scan(self.game, self.root, root_merge=True, sources=sources)
        self.assertEqual([(p.kind, p.rank) for p in sources], [('launcher', 1000)])
        self.assertEqual(management.stage_directory(self.game), self.root)
        self.write(self.root/'Stages/Private_1001_P', self.table)
        with self.assertRaises(stage_doctor.Issue) as error:
            launcher_compat.scan(self.game, self.root, root_merge=True)
        self.assertEqual(error.exception.code, 'LAUNCHER-PRIORITY')

    def test_launcher_destination_is_pinned_and_editor_is_unchanged(self):
        self.assertEqual(self.dest, self.root/'Stages/Contour Community Stages')
        receipt = self.base/'receipt'
        for path, expected in [(self.root, False), (self.dest, True)]:
            receipt.write_text(json.dumps(dict(destination=str(path), files={})))
            self.assertEqual(launcher_compat.active(self.root, self.dest, receipt, management), expected)
        self.game.contour_launcher = False
        self.assertEqual(management.stage_directory(self.game), self.root)

    def test_launcher_blocks_unsupported_entries_independently(self):
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).unlink()
        (self.root/'Misc/PRIVATE.pak').write_bytes(b'legacy')
        (self.root/'Cars/incomplete.ucas').write_bytes(b'bad')
        self.write(self.root/'Stages/PRIVATE_9_P', self.table)
        self.write(self.root/'Co-drivers/Another', 'acr/Content/Levels/ContourLidar50fc9107d53d.umap')
        (self.root/'Unknown').mkdir()
        labels = self.findings()['labels']
        for code in ('LAUNCHER-PAK', 'LAUNCHER-INCOMPLETE', 'LAUNCHER-DUPLICATE', 'LAUNCHER-PRIORITY'):
            self.assertIn(code+'-OPEN', labels)
        with self.assertRaises(stage_doctor.Issue):
            launcher_compat.scan(self.game, self.dest)

    def test_reported_launcher_layout_and_stock_isolation(self):
        from stagegen.extract.iostore import GameFS
        old = self.merge.with_name('zz_'+self.merge.name)
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).rename(old.with_suffix(ext))
        self.write(self.game.paks/'PRIVATE', self.table)
        self.write(self.game.paks/'Outside/Extra', 'acr/Content/Other.uasset')
        for i in range(10):
            self.write(self.root/'Stages'/f'PRIVATE{i}_9_P', self.table)
        self.write(self.root/'Stages/Other_12_P', self.table)
        result = self.findings()
        self.assertEqual(result['issues'], 0)
        self.assertIn('MENU-WARNING', result['report'])
        self.assertIn('10 tied with launcher default (9), 1 higher', result['report'])
        self.assertNotIn('PRIVATE', result['report'])
        with patch.dict('os.environ', CONTOUR_SETUP_STOCK_ONLY='1'):
            self.assertEqual(GameFS(str(self.game.paks)).containers, [])
        self.write(self.game.paks/'Outside/Extra', 'acr/Content/Levels/ContourLidar50fc9107d53d.umap')
        self.assertIn('LAUNCHER-DUPLICATE-OPEN', self.findings()['labels'])

    def test_standalone_pak_checks_directory_and_integrity(self):
        import hashlib
        import struct
        file = self.root/'Misc/PRIVATE.pak'
        def pak(name):
            def string(raw):
                return struct.pack('<I', len(raw)+1)+raw+bytes(1)
            def pointer(offset, raw):
                return struct.pack('<QQ', offset, len(raw))+hashlib.sha1(raw).digest()
            directory = struct.pack('<I', 1)+string(b'/')+struct.pack('<I', 1)+string(name)+bytes(4)
            primary = string(b'../../../')+struct.pack('<IQII', 1, 0, 0, 1)+pointer(0, directory)
            footer = bytes(17)+struct.pack('<II', 0x5a6f12e1, 11)+pointer(len(directory), primary)+bytes(160)
            file.write_bytes(directory+primary+footer)
        pak(b'Other.uasset')
        self.assertEqual(self.findings()['issues'], 0)
        file.write_bytes(b'X'+file.read_bytes()[1:])
        self.assertEqual(self.findings()['code'], 'LAUNCHER-PAK')
        pak(b'DT_Tracks.uasset')
        self.assertEqual(self.findings()['code'], 'LAUNCHER-PAK-TABLE')
        pak(b'ContourLidar50fc9107d53d.umap')
        self.assertEqual(self.findings()['code'], 'LAUNCHER-DUPLICATE')

    def test_large_volume_caps_reserve_and_still_enforces_actual_shortage(self):
        items = [('workspace', self.base, 6*10**9), ('maintenance', self.base, 200000000)]
        space = SimpleNamespace(total=500*10**9, free=40568435456)
        with patch('stage_doctor.shutil.disk_usage', return_value=space):
            worker.check_space(items)
            space.free = 10**10
            with self.assertRaises(stage_doctor.Issue):
                worker.check_space(items)

    def test_published_launcher_raises_output_above_active_inputs(self):
        for name in launcher_compat.CATEGORIES:
            (self.root/name).rmdir()
        target = self.merge.with_name('AcrLauncherTables_1000_P')
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).rename(target.with_suffix(ext))
        self.write(self.root/'Independent_999_P', self.table)
        self.assertTrue(launcher_compat.active(self.root, self.dest, self.base/'receipt', management))
        result = self.findings()
        self.assertIn('dynamic name, patch 1000', result['report'])
        self.assertNotIn('MENU-WARNING', result['report'])
        self.assertFalse(result['issues'])
        for stem in ('another_1000_P', 'AcrLauncherTables_extra_1000_P', 'AcrLauncherTables_1000_P.bak'):
            self.assertIsNone(launcher_compat.OUTPUT.fullmatch(stem))

    def test_alternate_merge_priority_from_real_inventory_shape(self):
        alt = self.merge.with_name('PRIVATE_100_P')
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).rename(alt.with_suffix(ext))
        for i in range(10):
            self.write(self.root/'Stages'/f'Test_{9+i}_P', self.table)
        result = self.findings()
        self.assertEqual(result['issues'], 0)
        self.assertIn('MENU-WARNING', result['report'])
        self.assertIn('1 tied with launcher default (9), 9 higher', result['report'])
        self.assertIn('alternate name, patch 100, 1 of 5 stage tables, 0 other menus', result['report'])
        self.assertNotIn('PRIVATE', result['report'])
        launcher_compat.scan(self.game, self.dest)
        self.write(alt, 'acr/Content/Levels/ContourLidar50fc9107d53d.umap')
        self.assertIn('LAUNCHER-DUPLICATE-OPEN', self.findings()['labels'])
        self.write(alt, 'acr/Content/Levels/Other.umap')
        self.assertEqual(self.findings()['labels'], ['LAUNCHER-MERGE-OPEN'])
        self.write(alt, 'acr/Content/Other.uasset')
        self.assertEqual(self.findings()['labels'], ['LAUNCHER-MERGE-MIXED-OPEN'])
        self.write(alt, self.table)
        self.write(self.merge, self.table)
        self.assertIn('LAUNCHER-MERGE-MULTIPLE-OPEN', self.findings()['labels'])

    def test_alternate_merge_index_rechecked_before_changes(self):
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).unlink()
        package = self.merge.with_name('PRIVATE')
        self.write(package, self.table)
        self.write(self.root/'Stages/Other_42_P', self.table)
        self.assertIn('patch 0, 1 of 5 stage tables, 1 other menus', self.findings()['report'])
        package.with_suffix('.utoc').write_bytes(b'bad')
        with self.assertRaises(stage_doctor.Issue) as stopped:
            launcher_compat.scan(self.game, self.dest)
        self.assertEqual(stopped.exception.code, 'LAUNCHER-INDEX')
        package.with_suffix('.ucas').unlink()
        self.assertIn('LAUNCHER-INCOMPLETE-OPEN', self.findings()['labels'])

    def test_launcher_folder_name_is_insufficient(self):
        for name in launcher_compat.CATEGORIES:
            (self.root/name).rmdir()
        self.assertTrue(launcher_compat.active(self.root, self.dest, self.base/'receipt', management))
        self.write(self.merge, 'acr/Content/Levels/Other.umap')
        self.assertEqual(self.findings()['code'], 'LAUNCHER-MERGE')
        self.write(self.merge, self.table)
        file = self.merge.with_suffix('.utoc')
        raw = bytearray(file.read_bytes())
        raw[80] |= 2
        file.write_bytes(raw)
        self.assertEqual(self.findings()['code'], 'LAUNCHER-INDEX')
        file.write_bytes(b'bad')
        self.assertEqual(self.findings()['code'], 'LAUNCHER-INDEX')
        for ext in launcher_compat.PARTS:
            self.merge.with_suffix(ext).unlink()
        self.assertFalse(launcher_compat.active(self.root, self.dest, self.base/'receipt', management))

    def test_launcher_prevents_duplicate_after_disable_or_move(self):
        disabled = self.base/'ACR-Disabled-Mods/Stages'
        disabled.mkdir(parents=True)
        (disabled/'pakchunk99-ContourMenuLidar50fc9107d53d_1_P.pak').touch()
        self.write(self.root/'Misc/pakchunk99-ContourPaintLidar50fc9107d53d_88_P', 'acr/Content/Other.uasset')
        self.assertEqual(set(self.findings()['labels']), {'LAUNCHER-MOVED-OPEN', 'LAUNCHER-DISABLED-OPEN'})

    def test_rescan_stops_if_mod_changed_after_review(self):
        d = worker.Driver.__new__(worker.Driver)
        d.game, d.mods, d.launcher, d.sm = self.game, self.dest, True, management
        d.install = SimpleNamespace(RECEIPT=self.base/'receipt')
        with patch.object(launcher_compat, 'process_closed'):
            d.check_mods()
            self.write(self.root/'Cars/PRIVATE', 'acr/Content/Data/Vehicles/Test.uasset')
            with self.assertRaises(stage_doctor.Issue) as raised:
                d.check_mods()
            self.assertEqual(raised.exception.code, 'LAUNCHER-CHANGED')
        self.assertFalse(self.dest.exists())

    def test_launcher_check_does_not_expose_process_output(self):
        with patch.dict('os.environ', SystemRoot='Windows'), patch.object(
                launcher_compat.subprocess, 'CREATE_NO_WINDOW', 0, create=True), patch.object(
                launcher_compat.subprocess, 'run', return_value=SimpleNamespace(
                    returncode=0, stdout=b'"AcrLauncher.exe","PRIVATE"')):
            with self.assertRaises(stage_doctor.Issue) as error:
                launcher_compat.process_closed()
            self.assertEqual(error.exception.code, 'LAUNCHER-RUNNING')
            self.assertNotIn('PRIVATE', str(error.exception))



class MenuAuditTests(unittest.TestCase):
    # Small synthetic Zen exports, complete IoStore indexes, no game data.
    def setUp(self):
        import menu_audit
        self.audit = menu_audit
        self.levels = list(menu_audit.LEVELS.values())
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.paths = menu_audit.PATHS
        stock = self.write('stock', [])
        from stagegen.extract.iostore import Container
        archive = Container(str(stock))
        self.game = SimpleNamespace(index={p:(archive, i) for p,i in archive.files.items()}, read=archive.read)

    def export(self, number, stages, broken, community=False):
        import struct
        names = ['/Game/'+self.paths[number][len('acr/Content/'):-7]]
        def fname(key):
            if key not in names:
                names.append(key)
            return struct.pack('<II', names.index(key), 0)
        def ref(field, key):
            return b'\x00\x05'+fname(field)+fname(key)
        rows = []
        for stage in ['TestStock']+stages:
            if number == 0 and broken == 'level-boundary' and stage != 'TestStock':
                # Row index 257 looks like a 0x0101 fragment just after the
                # previous world's object FName and empty subpath.
                names.extend('Pad'+str(i) for i in range(len(names), 257))
            key = fname(stage)
            variant = stage+'FullForward'
            fault = broken if stage == self.levels[0] else ''
            if number == 0:
                rows.append(key+b'\x00\x03'+fname('/Game/Levels/'+stage)+key+bytes(4))
            if number == 1:
                rows.append(key+b'\x00\x03'+ref('Levels', stage)+ref('TracksVariants', variant)
                            +ref('TracksLocations', self.audit.COMMUNITY_LOCATION
                                 if community and stage != 'TestStock' else 'Wales'))
            if number == 2:
                header = b'\x00\x03'
                if broken == 'short-header':
                    header = b'\x00\x2d' if stage == 'TestStock' else b'\x00\x2b'
                rows.append(fname(variant)+header+ref('Tracks', 'Wrong' if fault == 'variant' else stage))
            if number == 4:
                photo = 'Wrong' if fault == 'photo' else '/Game/Stagegen/'+stage+'/T_LoadingPhoto'
                rows.append(key+b'\x00\x05'+key+fname(photo)+fname('T_LoadingPhoto')+bytes(4))
        if number == 3:
            rows.append(fname('Wales')+b'\x00\x03'+b''.join(ref('Tracks', stage)
                        for stage in ['TestStock']+([] if community else stages)
                        if broken != 'wales' or stage != self.levels[0]))
            if community and stages:
                rows.append(fname(self.audit.COMMUNITY_LOCATION)+b'\x00\x03'+b''.join(
                    ref('Tracks', stage) for stage in stages))
        body = b'\x00\x01'+struct.pack('<I', len(rows))+b''.join(rows)
        batch = (struct.pack('<I', len(names))+bytes(12+8*len(names))
                 +b''.join(struct.pack('>H', len(name)) for name in names)+''.join(names).encode())
        header = 60+len(batch)
        return (struct.pack('<15I', 0, header+72, 0, 0, 0, 0, 0, header, header, header+72, 0, 0, 0, 0, 0)
                +batch+struct.pack('<QQ', 0, len(body))+bytes(56)+body)

    def write(self, stem, stages, broken='', indexes=range(5), compression=None, assets=False, community=False):
        from stagegen.build.iostore_write import ChunkIn, write_container
        chunks = [ChunkIn(bytes([i])*12, self.export(i, stages, broken, community), self.paths[i]) for i in indexes]
        if assets:
            for stage in stages:
                for asset in ('Levels/'+stage+'.umap', 'Stagegen/'+stage+'/T_LoadingPhoto.uasset'):
                    if broken != 'texture' or not asset.endswith('.uasset'):
                        chunks.append(ChunkIn(bytes([len(chunks)])*12, b'asset', 'acr/Content/'+asset))
        write_container(str(self.base/stem), 42, chunks, b'fixture', compression=compression)
        return self.base/(stem+'.utoc')

    def source(self, file, kind='launcher'):
        return self.audit.provider(file, kind, launcher_compat._index(file))

    def expect(self, code, call, *args):
        with self.assertRaises(stage_doctor.Issue) as raised:
            call(*args)
        self.assertEqual(raised.exception.code, code)

    def test_level_object_is_not_a_second_row_key(self):
        raw = self.export(0, ['Hill'], 'level-boundary')
        table = self.audit.decode(raw, self.paths[0])
        self.assertEqual([(key, len(row)) for key, row in table.rows], [('TestStock', 30), ('Hill', 30)])
        self.assertEqual(self.audit.name_at(table, table.rows[1][1], 10), '/Game/Levels/Hill')
        for offset in (4, 8, 10, 14, 18, 22, 26):
            corrupt = bytearray(raw)
            corrupt[-30+offset] ^= 0x80
            self.expect('MENU-READ', self.audit.decode, bytes(corrupt), self.paths[0])

    def test_same_index_coverage_different_combined_menus(self):
        owned = self.write('Local_1_P', self.levels, assets=True)
        for count, expected, method in ((len(self.levels), 'checked', None), (1, 'pending', 'gzip'),
                                        (len(self.levels), 'checked', 'zlib')):
            source = self.source(self.write('PRIVATE_9_P', self.levels[:count], compression=method))
            audit = self.audit.Audit(self.game, [source], True)
            audit.inspect([owned])
            self.assertEqual(audit.state, expected)
            self.assertEqual(audit.effective.status(self.levels[1]), 'absent' if count == 1 else 'linked')
            self.assertNotIn('PRIVATE', str(audit.notes))

    def test_standalone_vehicles_and_unrelated_basename_are_read_only(self):
        self.game.paks = self.base/'acr/Content/Paks'
        mods = self.game.paks/'~mods'
        mods.mkdir(parents=True)
        d = worker.Driver.__new__(worker.Driver)
        d.mods, d.game, d.sm, d.launcher = mods, self.game, management, False
        d.install = SimpleNamespace(RECEIPT=self.base/'receipt')
        for stem in (mods/'Vehicle_P', mods/'Team/Vehicle_P', self.game.paks/'Outside_999_P'):
            LauncherTests.write(stem, 'acr/Content/Vehicles/DT_Tracks.uasset')
        before = {p:p.read_bytes() for p in self.game.paks.rglob('*') if p.is_file()}
        report = stage_doctor.Report()
        d.check_mods(report=report)
        self.assertFalse(report.findings)
        self.assertEqual(report.menu_state, 'checked')
        self.assertEqual(before, {p:p.read_bytes() for p in self.game.paks.rglob('*') if p.is_file()})
        d.check_mods()
        LauncherTests.write(mods/'Team/Other_P', 'acr/Content/Other.uasset')
        self.expect('LAUNCHER-CHANGED', d.check_mods)

    def test_recheck_and_readback_compare_identities_instead_of_counts(self):
        original = self.audit.Audit(self.game, [], False)
        original.inspect([])
        changed = self.audit.Audit(self.game, [], False)
        changed.inspect([])
        changed.effective.links = {(kind, 'Other', value) for kind, key, value in changed.effective.links}
        driver = worker.Driver.__new__(worker.Driver)
        driver.check_mods = Mock()
        driver.menu = changed
        driver.expected_menu = driver.original_menu = (original.local.links, original.effective.links)
        self.expect('LAUNCHER-CHANGED', driver.recheck_menu)
        self.expect('MENU-LOSS', driver.verify_menu)

    def test_missing_data_is_not_reported_present_from_an_intact_index(self):
        local = self.write('Local_1_P', self.levels, assets=True)
        audit = self.audit.Audit(self.game, [], False)
        with self.assertRaises(stage_doctor.Issue) as caught:
            audit.inspect([local], incomplete={'gold-hill'})
        self.assertEqual(caught.exception.code, 'MENU-CONTENT')
        self.assertIn('gold-hill — menu linked, files incomplete', str(audit.notes))

    def test_separate_location_winner_and_tie(self):
        local = self.write('Local_1_P', self.levels, assets=True)
        wales = self.source(self.write('Wales_9_P', [], indexes=[3]))
        audit = self.audit.Audit(self.game, [wales], True)
        audit.inspect([local])
        self.assertEqual(audit.effective.status(self.levels[0]), 'Wales link broken')
        self.expect('MENU-TIE', self.audit.resolve, [wales, self.source(self.write('Tie_9_P', []))])

    def test_migrated_category_waits_for_launcher_and_preserves_stock(self):
        level = self.levels[0]
        legacy = self.write('Local_1_P', [level], assets=True)
        merged = self.source(self.write('Launch_9_P', [level]))
        audit = self.audit.Audit(self.game, [merged], True)
        audit.inspect([legacy])
        self.assertEqual(audit.state, 'checked')
        community = self.write('Local_2_P', [level], assets=True, community=True)
        audit.validate([community], level, False)
        audit.inspect([community])
        self.assertEqual(audit.state, 'pending')
        fresh = self.source(self.write('Launch_10_P', [level], community=True))
        audit = self.audit.Audit(self.game, [fresh], True)
        audit.inspect([community])
        self.assertEqual(audit.state, 'checked')
        self.assertEqual(audit.effective.locations['Wales'], ('TestStock',))
        self.assertEqual(audit.effective.locations[self.audit.COMMUNITY_LOCATION], (level,))
        self.assertIn('rally category: Contour Stages', str(audit.notes))

    def test_editor_stage_without_photo_can_only_be_preserved(self):
        other = self.levels[0]
        old = self.write('Local_1_P', [other], 'texture', indexes=range(4), assets=True)
        audit = self.audit.Audit(self.game, [], False)
        self.expect('MENU-CONTENT', audit.inspect, [old])
        audit = self.audit.Audit(self.game, [], False)
        audit.inspect([old], editor_levels={other})
        self.expect('MENU-LINK', audit.validate, [old], other, False)
        self.expect('MENU-LOSS', audit.validate, [], self.levels[1], True)
        audit.validate([old], self.levels[1], True)

    def test_bad_links_or_missing_texture_cannot_be_approved(self):
        audit = self.audit.Audit(self.game, [], False)
        audit.inspect([])
        for fault in ('variant', 'photo', 'wales', 'texture'):
            with self.subTest(fault=fault):
                file = self.write(fault+'_2_P', self.levels, broken=fault, assets=True)
                self.expect('MENU-CONTENT' if fault == 'texture' else 'MENU-LINK',
                            audit.validate, [file], self.levels[0], False)

    def test_external_owner_and_unreadable_candidate(self):
        file = self.write('Private_9_P', self.levels)
        for kind, code in [('unknown','MENU-OWNER'), ('mod','MENU-EXTERNAL')]:
            audit = self.audit.Audit(self.game, [self.source(file, kind)], False)
            self.expect(code, audit.inspect, [])
        audit = self.audit.Audit(self.game, [self.source(file)], True)
        file.with_suffix('.ucas').write_bytes(b'bad')
        self.expect('MENU-READ', audit.inspect, [])

    def test_readable_merge_reports_the_failing_source_separately(self):
        file = self.write('Private_9_P', ['TestRoad'], indexes=[0])
        creator = self.source(file, 'mod')
        output = self.source(self.write('AcrLauncherTables_101_P', ['TestRoad']))
        file.with_suffix('.ucas').write_bytes(b'bad')
        audit = self.audit.Audit(self.game, [creator, output], True)
        self.expect('MENU-INPUT-READ', audit.inspect, [])
        self.assertEqual(audit.state, 'unverified')
        self.assertFalse(audit.effective.broken_tracks())
        self.assertIn('Unreadable table — levels · input 1/1, mod, patch 9 · truncated payload', audit.notes)
        self.assertNotIn('Private', str(audit.notes))

    def test_source_layout_reports_the_failed_decoder_check(self):
        import struct
        from stagegen.build.iostore_write import ChunkIn, write_container

        path = self.paths[0]
        original = self.export(0, ['TestRoad'], '')
        header_size, = struct.unpack_from('<I', original, 4)
        exports, bundle = struct.unpack_from('<ii', original, 32)
        versioned = bytearray(original)
        struct.pack_into('<I', versioned, 0, 1)
        multi_export = bytearray(original[:bundle] + bytes(72) + original[bundle:])
        struct.pack_into('<I', multi_export, 4, header_size+72)
        struct.pack_into('<I', multi_export, 36, bundle+72)
        truncated = bytearray(original)
        struct.pack_into('<Q', truncated, exports+8, len(original))
        missing_count = bytearray(original)
        missing_count[header_size+2:] = bytes(len(original)-header_size-2)
        duplicate = self.export(0, ['TestRoad', 'TestRoad'], '')
        output = self.source(self.write('AcrLauncherTables_101_P', ['TestRoad']))
        for payload, reason in (
            (versioned, 'versioned Zen package'),
            (multi_export, 'Zen export count 2'),
            (truncated, 'cooked table export range'),
            (missing_count, 'levels row count or property header'),
            (duplicate, 'duplicate data table row keys'),
        ):
            with self.subTest(reason=reason):
                input_path = self.base/'Private_P'
                write_container(str(input_path), 42, [ChunkIn(bytes(12), bytes(payload), path)], b'fixture')
                creator = self.source(input_path.with_suffix('.utoc'), 'mod')
                audit = self.audit.Audit(self.game, [creator, output], True)
                self.expect('MENU-INPUT-READ', audit.inspect, [])
                self.assertFalse(audit.effective.broken_tracks())
                self.assertIn(f'Unreadable table — levels · input 1/1, mod, patch 0 · {reason}', audit.notes)
                self.assertNotIn('Private', str(audit.notes))

    def test_opening_report_lists_independent_source_failures_in_one_pass(self):
        first = self.write('FirstPrivate_P', ['TestRoad'], indexes=[0, 2])
        second = self.write('SecondPrivate_1_P', ['TestRoad'], indexes=[1])
        output = self.source(self.write('AcrLauncherTables_101_P', ['TestRoad']))
        sources = [self.source(first, 'mod'), self.source(second, 'mod'), output]
        for file in (first, second):
            file.with_suffix('.ucas').write_bytes(b'')

        audit = self.audit.Audit(self.game, sources, True)
        with self.assertRaises(stage_doctor.Issue) as raised:
            audit.inspect([], report_all_inputs=True)
        self.assertEqual(raised.exception.code, 'MENU-INPUT-READ')
        self.assertEqual(audit.state, 'unverified')
        self.assertIn('Unreadable table — levels · input 1/2, mod, patch 0 · truncated payload', audit.notes)
        self.assertIn('Unreadable table — variants · input 1/2, mod, patch 0 · truncated payload', audit.notes)
        self.assertIn('Unreadable table — tracks · input 2/2, mod, patch 1 · truncated payload', audit.notes)
        self.assertIn('Other stage inputs — 2 packages, 2 unreadable', audit.notes)
        self.assertNotIn('Private', str(audit.notes))

    def test_oodle_source_table_uses_the_bounded_portable_decoder(self):
        file = self.write('Private_P', ['TestRoad'], indexes=[0], compression='zlib')
        index = file.read_bytes()
        # Keep the fixture payload synthetic. Substitute the decoder but
        # exercise the actual IoStore compression dispatch and menu audit.
        self.assertEqual(index.count(b'Zlib'.ljust(32, b'\0')), 1)
        file.write_bytes(index.replace(b'Zlib'.ljust(32, b'\0'), b'Oodle'.ljust(32, b'\0')))
        creator = self.source(file, 'mod')
        output = self.source(self.write('AcrLauncherTables_101_P', ['TestRoad']))
        audit = self.audit.Audit(self.game, [creator, output], True)
        raw = self.export(0, ['TestRoad'], '')

        with patch('application.portable_decoder', return_value=raw) as decoder:
            audit.inspect([])
        decoder.assert_called_once_with(zlib.compress(raw), len(raw), timeout=self.audit.OODLE_TIMEOUT)
        self.assertEqual(audit.state, 'checked')
        self.assertIn('0 missing from predicted menu', str(audit.notes))

        for error, reason in (
            (ValueError('decoder detail'), 'Oodle block could not be decoded'),
            (subprocess.TimeoutExpired('local path', 10), 'Oodle decoder timed out'),
        ):
            audit = self.audit.Audit(self.game, [creator, output], True)
            with patch('application.portable_decoder', side_effect=error):
                self.expect('MENU-INPUT-READ', audit.inspect, [])
            self.assertIn(reason, str(audit.notes))
            self.assertNotIn('local path', str(audit.notes))

    def test_dynamic_output_must_win_every_contested_table(self):
        creator = self.source(self.write('Independent_999_P', ['TestRoad'], 'short-header'), 'mod')
        output = self.source(self.write('AcrLauncherTables_1000_P', ['TestRoad'], 'short-header'))
        audit = self.audit.Audit(self.game, [creator, output], True)
        audit.inspect([])
        self.assertEqual(audit.state, 'checked')
        self.assertFalse(audit.effective.broken_tracks())
        self.assertIn('TestRoadFullForward', audit.effective.variants)
        for missing in range(5):
            partial = self.source(self.write('Partial_1000_P', ['TestRoad'], indexes=set(range(5))-{missing}))
            self.expect('LAUNCHER-PRIORITY', self.audit.Audit(self.game, [creator, partial], True).inspect, [])
        tie = self.source(self.write('Tie_999_P', ['TestRoad']))
        self.expect('MENU-TIE', self.audit.Audit(self.game, [creator, tie], True).inspect, [])
        low = self.source(self.write('Low_9_P', ['TestRoad']))
        self.expect('LAUNCHER-PRIORITY', self.audit.Audit(self.game, [creator, low], True).inspect, [])

    def test_missing_creator_contribution_and_retained_reference_loss(self):
        original = self.source(self.write('Creator_2_P', ['Independent']), 'mod')
        stale = self.source(self.write('Out_9_P', []))
        audit = self.audit.Audit(self.game, [original, stale], True)
        audit.inspect([])
        self.assertEqual(audit.state, 'pending')
        self.assertIn('missing from predicted menu', str(audit.notes))
        audit = self.audit.Audit(self.game, [original], True)
        audit.inspect([])
        proposed = self.write('New_3_P', self.levels, assets=True)
        self.expect('MENU-LOSS', audit.validate, [proposed], self.levels[0], False)

    def test_complete_install_and_removal_with_stale_launcher_output(self):
        owned = self.write('Local_1_P', self.levels, assets=True)
        audit = self.audit.Audit(self.game, [], False)
        audit.inspect([])
        audit.validate([owned], self.levels[0], False)
        self.assertEqual(audit.state, 'reviewed')
        after = self.write('New_2_P', self.levels[1:], assets=True)
        merged = self.source(self.write('Launch_9_P', self.levels))
        audit = self.audit.Audit(self.game, [merged], True)
        audit.inspect([owned])
        audit.validate([after], self.levels[0], True)
        self.assertEqual(audit.state, 'reviewed')
        audit.inspect([after])
        self.assertEqual(audit.state, 'pending')


if __name__ == '__main__':
    unittest.main()
