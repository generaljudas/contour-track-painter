import unittest
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from incremental_paint import _hide_slots, _write_uncompressed_chunk, deletion_plan, edit_plan, try_build


class IncrementalPaintTests(unittest.TestCase):
    def setUp(self):
        self.old = {'stage': 'lidar-123456789abc', 'added': [
            {'id': 'a', 'asset': '/Game/SM_Grass', 'x': 1},
            {'id': 'b', 'asset': '/Game/SM_Grass', 'x': 2},
            {'id': 'c', 'asset': '/Game/SM_Tree', 'x': 3}], 'removed': [], 'far_away': None}
        self.records = [{'copy_id': 'one', 'mesh': '/Game/SM_Grass', 'placement_ids': ['a', 'b']},
                        {'copy_id': 'two', 'mesh': '/Game/SM_Tree', 'placement_ids': ['c']}]

    def test_visual_dependencies(self):
        from visual_revision import plan
        sky = dict(preset='elatia_360')
        before = dict(self.old, far_away=sky)
        audit = dict(horizon=dict(variation=0, added_bytes=123, foreground_sections_sha256=['road']))
        def change(**values):
            return dict(before, far_away=dict(sky, **values))
        dynamic = change(lighting='dynamic')
        soft = change(lighting='soft')
        self.assertEqual(plan(before, dynamic, audit), ['sun'])
        self.assertEqual(plan(before, soft, audit), ['sun', 'dunes'])
        self.assertEqual(plan(before, change(variation=1), audit), ['dunes'])
        self.assertIsNone(plan(before, dict(soft, added=[]), audit))
        self.assertIsNone(plan(before, dict(soft, road_texture_width_m=2), audit))
        self.assertIsNone(plan(before, dict(soft, pace_note_edits=['different']), audit))
        self.assertIsNone(plan(before, dict(soft, far_away=None), audit))
        photo = dict(before, loading_photo=dict(name='same', png='one'))
        self.assertIsNone(plan(before, photo, audit))
        self.assertIsNone(plan(photo, before, audit))
        self.assertEqual(plan(photo, dict(photo, loading_photo=dict(name='same', png='two')), audit), ['photo'])
        audit['horizon'].update(dune_band_cells=3, precomputed_sun_shadows=False)
        self.assertIsNone(plan(dynamic, change(variation=2), audit))
        self.assertEqual(plan(dynamic, soft, audit), ['dunes'])
        self.assertEqual(plan(dynamic, before, audit), ['sun'])

    def test_deletion_only_and_unchanged_coverage(self):
        new = {**self.old, 'added': [self.old['added'][0], self.old['added'][2]]}
        self.assertEqual(deletion_plan(self.old, new, self.records), {'one': ['b']})
        for invalid in (
            {**new, 'far_away': {'preset': 'elatia_360'}},
            {**new, 'added': [{**self.old['added'][0], 'x': 9}, self.old['added'][2]]},
            {**new, 'added': [self.old['added'][2], self.old['added'][0]]},
            {**new, 'added': [self.old['added'][0], self.old['added'][0]]},
            {**new, 'added': [self.old['added'][0], {'id': 'z', 'asset': '/Game/SM_Grass'}]},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                deletion_plan(self.old, invalid, self.records)
        with self.assertRaises(ValueError):
            deletion_plan(self.old, new, self.records[:1])

    def test_repeated_partial_removals_keep_active_slot_id_order(self):
        matrix = np.zeros((4, 4, 4), dtype='<f8')
        matrix[:, 3, 3] = 1
        matrix[:3, :3, :3] = np.eye(3)
        matrix[:, 3, 0] = [11, 22, 33, 44]
        once, ids = _hide_slots(matrix, ['a', 'b', 'c'], ['b'], 1)
        self.assertEqual(ids, ['a', 'c'])
        self.assertTrue(np.all(once[1, :3, :3] == 0))
        self.assertTrue(np.array_equal(once[:, 3, :], matrix[:, 3, :]))
        twice, ids = _hide_slots(once, ids, ['c'], 2)
        self.assertEqual(ids, ['a'])
        self.assertTrue(np.all(twice[2, :3, :3] == 0))
        self.assertTrue(np.array_equal(twice[0], matrix[0]))
        with self.assertRaises(ValueError):
            _hide_slots(once, ['a', 'c'], ['c'], 1)

    def test_removing_a_static_structure_requires_a_full_cook(self):
        building = dict(id='house', asset='/Game/Props/SM_House', x=4)
        house_cell = dict(copy_id='house-cell', mesh=building['asset'], placement_ids=['house'],
                          component='StaticMeshComponent')
        previous = {**self.old, 'added': [*self.old['added'], building]}
        records = [*self.records, house_cell]
        with self.assertRaisesRegex(ValueError, 'full painting build'):
            deletion_plan(previous, self.old, records)
        retained_house = {**previous, 'added': previous['added'][1:]}
        self.assertEqual(deletion_plan(previous, retained_house, records), {'one': ['a']})

    def test_small_edit_retires_moved_and_deleted_slots_only(self):
        moved = {**self.old['added'][1], 'x': 9}
        added = {'id':'d', 'asset':'/Game/SM_Tree', 'x': 7}
        snapshot = {**self.old, 'added':[self.old['added'][0], moved, added]}
        assets = {p['asset']:{'group':'Grass'} for p in self.old['added']}
        with patch('project.catalog', return_value=assets):
            self.assertEqual(edit_plan(self.old, snapshot, self.records),
                             ({'one':['b'], 'two':['c']}, [moved, added]))
            self.assertEqual(edit_plan(self.old, {**self.old, 'added':self.old['added']+[added]}, self.records),
                             ({}, [added]))
            with self.assertRaises(ValueError):
                edit_plan(self.old, {**snapshot, 'road_texture_width_m': 10}, self.records)
            with self.assertRaises(ValueError):
                edit_plan(self.old, snapshot, self.records[:1])
            assets[added['asset']]['group'] = 'Terrain'
            with self.assertRaises(ValueError):
                edit_plan(self.old, snapshot, self.records)

    def test_chunk_patcher_rejects_spill_and_negative_offsets(self):
        import io
        block = SimpleNamespace(method=0, csize=8, usize=8, offset=0)
        archive = SimpleNamespace(offlen=[(0, 8)], block_size=8, blocks=[block])
        for relative, data in [(-1, b'x'), (7, b'xx'), (9, b'')]:
            with self.subTest(relative=relative, data=data), self.assertRaises(ValueError):
                _write_uncompressed_chunk(archive, io.BytesIO(b'12345678'), 0, relative, data)
        output = io.BytesIO(b'12345678')
        _write_uncompressed_chunk(archive, output, 0, 2, b'xy')
        self.assertEqual(output.getvalue(), b'12xy5678')

    def test_current_registered_parent_checked_before_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            prior = workspace / 'builds' / 'prior'
            prior.mkdir(parents=True)
            mods = workspace / 'game' / '~mods'
            mods.mkdir(parents=True)
            owner_path = workspace / 'engine-state' / 'installed.json'
            old = {**self.old, 'revision': 'same'}
            new = {**old, 'added': [old['added'][0], old['added'][2]]}
            stems = {'world': 'world', 'paint': 'paint'}
            files = {stem + ext: {'sha256':'hash', 'bytes':1} for stem in stems for ext in ('.pak','.utoc','.ucas')}
            row = {'source':str(prior), 'workspace':str(workspace), 'owner':str(owner_path),
                   'destination':str(mods), 'build':'1', 'stage':old['stage'], 'state':'installed', 'files':files}
            audit = {'stage':old['stage'], 'revision':'same', 'records':self.records, 'container_roles':stems}
            owner = {'destination':str(mods), 'files':{k:'hash' for k in files}}
            receipt = {'state':'installed', 'stage':old['stage'], 'plan_id':'plan'}
            values = {'audit.json':audit, 'project.trackpaint.json':old, 'installed.json':owner,
                      'installation.json':receipt, 'install-plan.json':{'plan_id':'plan'}}
            def fake_read(path):
                return values[Path(path).name]
            with patch('stage_management.registry', return_value={'stages':{old['stage']:row}}), \
                 patch('stage_management.read', side_effect=fake_read), \
                 patch('stage_management.require') as require, \
                 patch('deployment.validate_root', return_value=mods), \
                 patch('project.game', return_value=SimpleNamespace(paks=mods.parent, build='1')), \
                 patch('project.track', return_value=SimpleNamespace(revision='same', road={'station':[0., 2000.]})), \
                 patch('build_modes.next_stem', return_value='new'), \
                 patch('incremental_paint.build_deletion_revision', return_value={'ok':True}) as build:
                from replay_cameras import VERSION
                from new_stage_cook import writers
                from scene import fingerprint
                audit.update(writers=writers(), photo_sha256=fingerprint(None))
                audit['native_world'] = {'start_approach': {'drive_to_line_m': 35.}}
                self.assertIsNone(try_build(new, workspace/'out'))
                build.assert_not_called()
                audit['replay_cameras'] = {'version': VERSION - 1}
                self.assertIsNone(try_build(new, workspace/'out'))
                build.assert_not_called()
                audit['replay_cameras'] = {'version': VERSION}
                native = audit.pop('native_world')
                self.assertIsNone(try_build(new, workspace/'out'))
                build.assert_not_called()
                audit['native_world'] = native
                old['far_away'] = new['far_away'] = {'preset':'elatia_360'}
                audit['ground_style'] = {'style':'greece-gravel-v1', 'material':'gravel'}
                audit['horizon'] = {'preset':'elatia_360', 'material':'sand'}
                self.assertIsNone(try_build(new, workspace/'out'))
                self.assertIsNone(try_build({**new, 'added':new['added']+[{'id':'d','asset':'tree'}]}, workspace/'out'))
                audit['ground_style'] = {'style':'continuous-dirt-v1', 'material':'soil'}
                self.assertIsNone(try_build(new, workspace/'out'))
                build.assert_not_called()
                audit['horizon']['material'] = 'soil'
                self.assertEqual(try_build(new, workspace/'out'), {'ok':True})
                self.assertEqual(require.call_count, len(files))
                audit['writers']['world'] -= 1
                self.assertIsNone(try_build(new, workspace/'out'))
                audit['writers'] = writers()
                photo = {'name':'ridge.png', 'png':'first'}
                audit['photo_sha256'] = fingerprint(photo)
                old['loading_photo'] = photo
                new['loading_photo'] = dict(photo, png='second')
                self.assertIsNone(try_build(new, workspace/'out'))
                new['loading_photo'] = None
                self.assertIsNone(try_build(new, workspace/'out'))
                del old['loading_photo'], new['loading_photo']
                audit['photo_sha256'] = fingerprint(None)
                build.assert_called_once()
                old['far_away'] = new['far_away'] = None
                audit.update(ground_style={'style':'wales-fresh-v2'}, horizon=None)
                self.assertEqual(try_build(new, workspace/'out'), {'ok':True})
                from stage_dressing import defaults, VERSION as dressing_version
                old['stage_dressing'] = new['stage_dressing'] = defaults()
                self.assertIsNone(try_build(new, workspace/'out'))
                audit['stage_dressing'] = {'version':dressing_version, 'settings':defaults()}
                self.assertEqual(try_build(new, workspace/'out'), {'ok':True})
                self.assertIsNone(try_build({**new, 'stage_dressing':None}, workspace/'out'))
                self.assertIsNone(try_build({**new, 'added':[dict(p,x=9) for p in new['added']]},workspace/'out'))
                audit['stage_dressing']['version'] = dressing_version - 1
                self.assertIsNone(try_build(new, workspace/'out'))
                audit['crowd_manifest_sha256'] = 'a' * 64
                with self.assertRaisesRegex(ValueError, 'original builder'):
                    try_build(new, workspace/'out')
                del audit['crowd_manifest_sha256']
                audit['stage_dressing']['version'] = dressing_version
                # The preview and incremental cook must make the same decision
                # about the same new placements in a verified installed parent.
                from incremental_paint import select_parent
                import hashlib
                audit['stage_dressing']['cells'] = [{'copy_id':'crowd'}]
                audit['project_sha256'] = fingerprint(old)
                (prior/'audit.json').write_bytes(b'parent')
                plan = dict(painting_revision=fingerprint(old), audit_sha256=hashlib.sha256(b'parent').hexdigest())
                receipt['plan_id'] = plan['plan_id'] = fingerprint(plan)[:16]
                values['install-plan.json'] = plan
                tree = dict(old['added'][2], id='tree2', x=15)
                edit = dict(old, added=old['added']+[tree])
                with patch('project.catalog', return_value={tree['asset']:{'group':'Trees'}}), \
                     patch('dressing_layout.installed_layout', return_value={'people':[]}) as layout, \
                     patch('incremental_paint.build_edit_revision', return_value={'ok':True}) as encode:
                    def quiet(_):
                        pass
                    with patch('incremental_paint.build_visual_revision', return_value={'fast':True}) as fast:
                        old['far_away'] = {'preset':'elatia_360'}
                        audit.update(ground_style={'style':'continuous-dirt-v1', 'material':'soil'},
                                     horizon=dict(material='soil', preset='elatia_360', variation=0))
                        audit['project_sha256'] = fingerprint(old)
                        visual_plan = dict(painting_revision=fingerprint(old), audit_sha256=plan['audit_sha256'])
                        receipt['plan_id'] = visual_plan['plan_id'] = fingerprint(visual_plan)[:16]
                        values['install-plan.json'] = visual_plan
                        sun = dict(old, far_away=dict(old['far_away'], lighting='dynamic'))
                        self.assertEqual(try_build(sun, workspace/'out'), {'fast':True})
                        self.assertEqual(fast.call_args.args[-2], ['sun'])
                        encode.assert_not_called()
                        long_route = SimpleNamespace(revision='same', road={'station':[0., 4064.]})
                        with patch('project.track', return_value=long_route):
                            self.assertIsNone(try_build(sun, workspace/'out'))
                            fast.assert_called_once()
                        audit['horizon']['dune_band_cells'] = 2
                        with self.assertRaisesRegex(ValueError, 'foliage band'):
                            try_build(dict(sun, far_away=dict(sun['far_away'], variation=1)), workspace/'out')
                        old['far_away'] = None
                        audit.update(ground_style={'style':'wales-fresh-v2'}, horizon=None, project_sha256=fingerprint(old))
                        values['install-plan.json'] = plan
                        receipt['plan_id'] = plan['plan_id']
                    self.assertEqual(select_parent(old, quiet, preview=True)['layout'], {'people':[]})
                    self.assertEqual(try_build(old, workspace/'out'), {'ok':True})
                    layout.assert_called_with(prior, audit, [])
                    self.assertEqual(select_parent(edit, quiet, preview=True)['layout'], {'people':[]})
                    layout.assert_called_with(prior, audit, [tree])
                    require.reset_mock()
                    self.assertEqual(try_build(edit, workspace/'out'), {'ok':True})
                    self.assertEqual(require.call_count, len(files))
                    self.assertEqual(encode.call_args.args[-2], ({}, [tree]))
                    layout.return_value = None
                    self.assertIsNone(select_parent(edit, quiet, preview=True))
                    self.assertIsNone(try_build(edit, workspace/'out'))
                    encode.assert_called_once()
                    (prior/'audit.json').write_bytes(b'changed')
                    with self.assertRaisesRegex(ValueError, 'audit changed'):
                        try_build(edit, workspace/'out')
                receipt['state'] = 'restored'
                with self.assertRaises(ValueError):
                    try_build(new, workspace/'out')


if __name__ == '__main__':
    unittest.main()
