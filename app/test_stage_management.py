"""Removal/recovery safety tests against synthetic game and authoring files."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import stage_management as manager
import project  # Configure the native engine before the fixtures patch deployment.


class StageManagementTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='contour-stage-management-test-')
        self.root = Path(self.temp.name)
        self.user = self.root / 'user/ContourTrackPainter'
        self.workspace = self.root / 'workspace'; self.workspace.mkdir()
        self.mods = self.root / 'game/acr/Content/Paks/~mods'; self.mods.mkdir(parents=True)
        self.registry = self.user / 'stage-installations.json'
        self.owner = self.workspace / 'engine-state/installed.json'; self.owner.parent.mkdir()
        self.operations = self.workspace / 'stage-management'
        self.a, self.b = 'lidar-111111111111', 'lidar-222222222222'
        self.menu = 'pakchunk99-ContourMenuLidar222222222222_90_P'
        self._trio(self.menu, b'menu A+B')
        self.old_menu = 'pakchunk99-ContourMenuLidar111111111111_89_P'
        self.old_files = self._trio(self.old_menu, b'earlier menu A')
        self.standalone = self._trio('pakchunk99-ContourLoadingScreens_83_P', b'loading table and textures')
        self.files = {}
        rows = {}
        for stage, title in ((self.a, 'Track A'), (self.b, 'Track B')):
            private = {}
            for stem in ('pakchunk99-ContourLidarWorld' + stage[6:] + 'aabbccdd_9_P',
                         'pakchunk99-ContourPaintLidar' + stage[6:] + '_82_P'):
                private.update(self._trio(stem, stage.encode()))
            self.files.update(private)
            source = self.workspace / 'builds' / stage; source.mkdir(parents=True)
            (source / 'installation.json').write_bytes(manager.packed(dict(state='installed', stage=stage)))
            rows[stage] = dict(stage=stage, level='ContourLidar' + stage[6:], title=title,
                               build='26756580', destination=str(self.mods), physical_destination=str(self.mods.resolve()),
                               workspace=str(self.workspace), owner=str(self.owner), source=str(source),
                               files=private, state='installed')
        self.owner.write_bytes(manager.packed(dict(destination=str(self.mods), files={
            name:record['sha256'] for name,record in self._snapshot().items()
            if name not in self.old_files and name not in self.standalone}, created_directory=False)))
        other = self.root / 'older workspace'
        self.other_owner = other / 'engine-state/installed.json'
        self.other_owner.parent.mkdir(parents=True)
        self.other_owner.write_bytes(manager.packed(dict(destination=str(self.mods), files={
            name:record['sha256'] for name,record in self.old_files.items()})))
        self.user.mkdir(parents=True)
        self.registry.write_bytes(manager.packed(dict(format=manager.FORMAT, stages=rows,
                                                      workspaces=[str(self.workspace), str(other)])))
        self.catalog = self.user.parent / 'CreatorRallyQuickDrive/catalogs/both.json'
        self.catalog.parent.mkdir(parents=True)
        self.catalog.write_bytes(manager.packed(dict(schema=1, build='26756580', provider=self.menu + '.utoc',
            sha256=self._snapshot()[self.menu + '.utoc']['sha256'], stages=[
                dict(world=rows[s]['level'], id=rows[s]['level']+'FullForward', name=rows[s]['title']) for s in (self.a,self.b)])))
        self.other_catalog = self.catalog.with_name('track-b.json')
        catalog = manager.read(self.catalog)
        catalog.update(provider=self.old_menu + '.utoc', sha256=self.old_files[self.old_menu + '.utoc']['sha256'],
                       stages=catalog['stages'][1:])
        self.other_catalog.write_bytes(manager.packed(catalog))
        lengths_path = self.catalog.parent.parent / 'stage-lengths.json'
        lengths_path.write_bytes(manager.packed({catalog['sha256']: {catalog['stages'][0]['id']: 6.75}}))
        self.draft = self.workspace / 'drafts/precious.json'; self.draft.parent.mkdir(); self.draft.write_bytes(b'keep this painting')
        self.game = SimpleNamespace(build='26756580', paks=self.mods.parent)
        self.patches = [patch.object(manager, 'profile', lambda:self.user),
                        patch.object(manager, 'operations_root', lambda:self.operations),
                        patch.object(manager, 'game_context', lambda:(self.game,self.mods)),
                        patch.object(manager, '_menu_snapshot', self._menus),
                        patch.object(manager, '_superseded_menus', self._eligible_menus),
                        patch('application.settings', lambda:{}),
                        patch.object(manager, '_verify_private_packages', lambda *args:None),
                        patch('deployment.closed', lambda:None),
                        patch('stage_management_menu.remove_stage', self._remove_menu)]
        for item in self.patches:item.start()

    def tearDown(self):
        for item in reversed(self.patches):item.stop()
        self.temp.cleanup()

    def _trio(self, stem, data):
        result = {}
        for ext in manager.EXTENSIONS:
            name = stem + ext; raw = data + ext.encode(); (self.mods/name).write_bytes(raw)
            result[name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        return result

    def _snapshot(self):
        return {f.name:dict(bytes=f.stat().st_size,sha256=manager.digest(f)) for f in self.mods.iterdir() if f.is_file()}

    def _menus(self, mods, *, ignore=()):
        return {n:r for n,r in self._snapshot().items()
                if Path(n).suffix in manager.EXTENSIONS and n not in ignore
                and ('-ContourMenu' in n or '-ContourLoadingScreens' in n)}

    def _eligible_menus(self, mods, snapshot):
        return {n:r for n,r in snapshot.items() if manager.MENU_FILE.fullmatch(n)}

    def _remove_menu(self, game, level, directory, stem):
        directory.mkdir(parents=True)
        for ext in manager.EXTENSIONS:(directory/(stem+ext)).write_bytes(b'menu only B'+ext.encode())
        other = 'ContourLidar' + (self.b if level.endswith(self.a[6:]) else self.a)[6:]
        return dict(files=[stem+ext for ext in manager.EXTENSIONS],
                    row_audit=[dict(removed_rows=[level],retained_rows=1)],
                    variant_worlds={other + 'FullForward': [other]})

    def plan(self):return manager.prepare(self.a)

    def test_driver_returns_to_stock_only_for_the_last_owned_set(self):
        # A foreign overlay and another installed stage require a replacement menu.
        first = manager.prepare(self.a, return_to_stock=True)
        self.assertEqual(len(first['install']), 3)
        manager.apply(first['id'], first['id'])
        for name in self.standalone:
            (self.mods/name).unlink()
        before = self._snapshot()
        last = manager.prepare(self.b, return_to_stock=True)
        self.assertEqual(last['install'], [])
        foreign = self.mods/'foreign.pak'
        foreign.write_bytes(b'unrelated')
        with self.assertRaisesRegex(ValueError, 'last installed set'):
            manager.apply(last['id'], last['id'])
        self.assertEqual(foreign.read_bytes(), b'unrelated')
        foreign.unlink()
        manager.apply(last['id'], last['id'])
        self.assertEqual(self._snapshot(), {})
        manager.restore(last['id'], last['id'])
        self.assertEqual(self._snapshot(), before)

    def test_driver_retains_checked_unrelated_files_on_final_removal(self):
        first = manager.prepare(self.a, return_to_stock=True)
        manager.apply(first['id'], first['id'])
        for name in self.standalone:
            (self.mods/name).unlink()
        car = self.mods/'vehicle.pak'
        car.write_bytes(b'unchanged')
        self.game.contour_unrelated = {car.name}
        last = manager.prepare(self.b, return_to_stock=True)
        self.assertEqual(last['install'], [])
        manager.apply(last['id'], last['id'])
        self.assertEqual(list(self.mods.iterdir()), [car])
        self.assertEqual(car.read_bytes(), b'unchanged')
        manager.restore(last['id'], last['id'])
        self.assertEqual(car.read_bytes(), b'unchanged')

    def test_uninstall_preserves_other_stage_drafts_and_other_catalog_entries(self):
        before=self._snapshot(); owner=self.owner.read_bytes(); registry=self.registry.read_bytes()
        plan=self.plan()
        self.assertEqual(before,self._snapshot());self.assertEqual(owner,self.owner.read_bytes())
        self.assertEqual(registry,self.registry.read_bytes())  # Review has no install-side effects.
        result=manager.apply(plan['id'],plan['id'])
        self.assertEqual(result['state'],'uninstalled')
        for name in manager.read(self.registry)['stages'][self.a]['files']:self.assertFalse((self.mods/name).exists())
        for name,record in manager.read(self.registry)['stages'][self.b]['files'].items():manager.require(self.mods/name,record)
        self.assertEqual(self.draft.read_bytes(),b'keep this painting')
        self.assertEqual(len(manager.read(self.catalog)['stages']),1)
        self.assertEqual(manager.read(self.catalog)['stages'][0]['world'],'ContourLidar'+self.b[6:])
        self.assertEqual(manager.listing()['stages'][0]['id'],self.b)
        self.assertTrue(Path(result['recovery']).is_dir())
        self.assertTrue(manager.listing()['has_backups'])
        self.assertEqual(set(self._eligible_menus(self.mods, self._menus(self.mods))), set(plan['install']))
        self.assertTrue(set(self.old_files) <= set(plan['remove']))
        for name, record in self.standalone.items():
            manager.require(self.mods / name, record)
        provider, = (name for name in plan['install'] if name.endswith('.utoc'))
        self.assertEqual(manager.read(self.catalog)['provider'], provider)
        survivor = manager.read(self.other_catalog)
        self.assertEqual(survivor['provider'], provider)
        self.assertEqual(survivor['sha256'], manager.digest(self.mods / provider))
        self.assertEqual(survivor['stages'][0]['length_km'], 6.75)
        self.assertEqual(manager.read(self.other_owner)['files'], {})
        self.assertTrue(set(plan['install']) <= manager.read(self.owner)['files'].keys())
        self.assertFalse(set(plan['remove']) & manager.read(self.owner)['files'].keys())

    def test_background_menu_accepts_only_known_tables(self):
        from new_stage_menu import TABLE_PATHS, BACKGROUND_TABLE, LOADING_TABLE, menu_inventory
        paths = [*TABLE_PATHS, BACKGROUND_TABLE]
        self.assertTrue(menu_inventory(paths))
        self.assertTrue(menu_inventory(paths + [LOADING_TABLE]))
        self.assertFalse(menu_inventory(paths + ['unrelated.uasset']))

    def test_permanent_removal_copies_only_incoming_menu(self):
        import shutil
        copy = shutil.copyfile
        before = self._snapshot()
        with patch('shutil.copyfile', wraps=copy) as copies:
            plan = manager.prepare(self.a, permanent=True)
            self.assertTrue(plan['permanent'])
            self.assertIsNone(plan['recovery'])
            self.assertFalse(copies.called)
            self.assertEqual(before, self._snapshot())
            self.assertFalse(manager.recovery_listing()['copies'])
            result = manager.apply(plan['id'], plan['id'])
            self.assertIsNone(result['recovery'])
            self.assertCountEqual([call.args[0].name for call in copies.call_args_list], plan['install'])
        self.assertFalse(manager.operation_directories())
        self.assertFalse(manager.listing()['has_backups'])
        self.assertEqual(set(self._snapshot()), (set(before) - set(plan['remove'])) | set(plan['install']))
        for name in before.keys() - set(plan['remove']):
            manager.require(self.mods/name, before[name])
        self.assertEqual(manager.read(self.catalog)['stages'][0]['world'], 'ContourLidar'+self.b[6:])
        self.assertEqual(self.draft.read_bytes(), b'keep this painting')

    def test_permanent_cancel_and_changed_stage(self):
        plan = manager.prepare(self.a, permanent=True)
        manager.discard(plan['id'])
        self.assertFalse(manager.operation_directories())
        plan = manager.prepare(self.a, permanent=True)
        (self.mods/next(iter(self.files))).write_bytes(b'changed')
        before = self._snapshot()
        with self.assertRaisesRegex(ValueError, 'changed'):
            manager.apply(plan['id'], plan['id'])
        self.assertEqual(self._snapshot(), before)

    def test_permanent_interruption_restores_renamed_originals(self):
        before = self._snapshot()
        registry = self.registry.read_bytes()
        plan = manager.prepare(self.a, permanent=True)
        identity = plan['id']
        with patch.object(manager, '_write_metadata', side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):
                manager.apply(identity, identity)
        self.assertEqual(manager.pending(), [identity])
        self.assertFalse(manager.recovery_listing()['copies'][0]['can_delete'])
        manager.recover(identity, identity)
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(self.registry.read_bytes(), registry)
        self.assertFalse(manager.operation_directories())

    def test_partial_rename_rolls_back(self):
        before = self._snapshot()
        identity = manager.prepare(self.a, permanent=True)['id']
        rename = Path.rename
        def fail_one(path, target):
            if path.name == self.menu + '.ucas':
                raise PermissionError('locked')
            return rename(path, target)
        with patch.object(Path, 'rename', fail_one), self.assertRaises(PermissionError):
            manager.apply(identity, identity)
        self.assertEqual(self._snapshot(), before)
        self.assertFalse(manager.operation_directories())

    def test_cleanup_interruption_resumes_only_verified_deletions(self):
        plan = manager.prepare(self.a, permanent=True)
        identity = plan['id']
        unlink = Path.unlink
        locked = manager._staged(self.mods, plan, self.menu + '.ucas')
        def fail_one(path, **kw):
            if path == locked:
                raise PermissionError('locked')
            return unlink(path, **kw)
        with patch.object(Path, 'unlink', fail_one), self.assertRaises(PermissionError):
            manager.apply(identity, identity)
        row, = manager.recovery_listing()['copies']
        self.assertEqual(row['state'], 'cleanup')
        self.assertFalse(row['can_delete'])
        with self.assertRaises(ValueError):
            manager.delete_copy(identity, identity)
        original = locked.read_bytes()
        locked.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'changed'):
            manager.recover(identity, identity)
        self.assertTrue(locked.exists())
        locked.write_bytes(original)
        self.assertEqual(manager.recover(identity, identity)['state'], 'uninstalled')
        self.assertFalse(manager.operation_directories())
        self.assertFalse(list(self.mods.glob('*.removing-*')))
        self.assertFalse(set(plan['remove']) & self._snapshot().keys())

    def test_changed_world_blocks_plan_without_game_changes(self):
        name=next(iter(self.files));(self.mods/name).write_bytes(b'modified')
        before=self._snapshot()
        with self.assertRaisesRegex(ValueError,'changed'):self.plan()
        self.assertEqual(before,self._snapshot())

    def test_cancel_discards_only_never_applied_generated_review(self):
        before=self._snapshot();plan=self.plan()
        manager.discard(plan['id'])
        self.assertFalse((self.operations/plan['id']).exists())
        self.assertEqual(before,self._snapshot());self.assertEqual(self.draft.read_bytes(),b'keep this painting')
        plan=self.plan();manager.apply(plan['id'],plan['id'])
        with self.assertRaisesRegex(ValueError,'cannot be discarded'):manager.discard(plan['id'])

    def test_completed_copy_can_be_listed_restored_and_deleted_without_losing_draft(self):
        before=self._snapshot()
        metadata={p:p.read_bytes() for p in (self.owner,self.other_owner,self.registry,self.catalog,self.other_catalog)}
        plan=self.plan();manager.apply(plan['id'],plan['id'])
        copy=manager.recovery_listing()['copies'][0]
        self.assertTrue(copy['can_restore']);self.assertTrue(copy['can_delete'])
        self.assertEqual(copy['state'],'complete');self.assertGreater(copy['bytes'],0)
        manager.restore(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot())
        for path,raw in metadata.items():self.assertEqual(path.read_bytes(),raw)
        self.assertEqual(manager.recovery_listing()['copies'][0]['state'],'restored')
        manager.delete_copy(plan['id'],plan['id'])
        self.assertEqual(manager.recovery_listing()['copies'],[])
        self.assertEqual(before,self._snapshot());self.assertEqual(self.draft.read_bytes(),b'keep this painting')

    def test_restore_changed_catalog_is_blocked_and_preserves_the_newer_record(self):
        plan=self.plan();manager.apply(plan['id'],plan['id'])
        self.catalog.write_bytes(b'{"newer":"user change"}');before=self._snapshot()
        self.assertFalse(manager.recovery_listing()['copies'][0]['can_restore'])
        with self.assertRaisesRegex(ValueError,'records changed'):manager.restore(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot());self.assertEqual(self.catalog.read_bytes(),b'{"newer":"user change"}')

    def test_multiple_removals_restore_in_reverse_order_without_losing_other_tracks(self):
        before=self._snapshot();first=self.plan();manager.apply(first['id'],first['id'])
        second=manager.prepare(self.b);manager.apply(second['id'],second['id'])
        with self.assertRaisesRegex(ValueError,'Later stage changes'):manager.restore(first['id'],first['id'])
        manager.restore(second['id'],second['id']);manager.restore(first['id'],first['id'])
        self.assertEqual(before,self._snapshot());self.assertEqual(len(manager.read(self.catalog)['stages']),2)

    def test_recovery_copy_deletion_rejects_pending_wrong_approval_and_unexpected_files(self):
        plan=self.plan();directory,full=manager._plan(plan['id'])
        with self.assertRaisesRegex(ValueError,'Confirm'):manager.delete_copy(plan['id'],'wrong')
        manager.atomic(directory/'journal.json',manager.packed(dict(state='applying',id=plan['id'])))
        with self.assertRaisesRegex(ValueError,'interrupted'):manager.delete_copy(plan['id'],plan['id'])
        (directory/'journal.json').unlink();(directory/'keep.txt').write_text('unrelated file')
        with self.assertRaisesRegex(ValueError,'unexpected files'):manager.delete_copy(plan['id'],plan['id'])
        self.assertTrue((directory/'keep.txt').exists())

    def test_interrupted_completed_restore_can_be_recovered(self):
        before=self._snapshot();plan=self.plan();manager.apply(plan['id'],plan['id'])
        original=manager.copy_atomic;calls=[]
        def fail_second(*args):
            calls.append(1)
            if len(calls)==2:raise OSError('restore copy interrupted')
            return original(*args)
        with patch.object(manager,'copy_atomic',side_effect=fail_second):
            with self.assertRaisesRegex(OSError,'interrupted'):manager.restore(plan['id'],plan['id'])
        self.assertEqual(manager.pending(),[plan['id']])
        manager.recover(plan['id'],plan['id']);self.assertEqual(before,self._snapshot())

    def test_changed_menu_after_review_blocks_apply(self):
        plan=self.plan();(self.mods/(self.menu+'.ucas')).write_bytes(b'newer menu')
        before=self._snapshot()
        with self.assertRaisesRegex(ValueError,'menu changed'):manager.apply(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot())

    def test_stale_provider_catalog_does_not_gain_a_valid_provider(self):
        descriptor = manager.read(self.other_catalog)
        descriptor['sha256'] = '0' * 64
        self.other_catalog.write_bytes(manager.packed(descriptor))
        plan = self.plan()
        manager.apply(plan['id'], plan['id'])
        self.assertEqual(manager.read(self.other_catalog), descriptor)

    def test_unverified_retained_catalog_variant_blocks_removal(self):
        descriptor = manager.read(self.other_catalog)
        descriptor['stages'][0]['id'] = 'UnknownVariant'
        self.other_catalog.write_bytes(manager.packed(descriptor))
        before = self._snapshot()
        with self.assertRaisesRegex(ValueError, 'cannot verify a launcher entry'):
            self.plan()
        self.assertEqual(self._snapshot(), before)

    def test_changed_catalog_after_review_is_preserved(self):
        plan=self.plan();self.catalog.write_bytes(b'{"user":"new change"}')
        before=self._snapshot()
        with self.assertRaisesRegex(ValueError,'records or launcher'):manager.apply(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot());self.assertEqual(self.catalog.read_bytes(),b'{"user":"new change"}')

    def test_game_running_refuses_plan_and_apply(self):
        plan=self.plan();before=self._snapshot()
        with patch('deployment.closed',side_effect=RuntimeError('Close ACR')):
            with self.assertRaisesRegex(RuntimeError,'Close ACR'):self.plan()
            with self.assertRaisesRegex(RuntimeError,'Close ACR'):manager.apply(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot())

    def test_wrong_approval_and_modified_plan_are_rejected(self):
        plan=self.plan()
        with self.assertRaisesRegex(ValueError,'Approve'):manager.apply(plan['id'],'no')
        file=self.operations/plan['id']/'plan.json';record=manager.read(file);record['title']='changed'
        file.write_bytes(manager.packed(record))
        with self.assertRaisesRegex(ValueError,'plan changed'):manager.apply(plan['id'],plan['id'])

    def test_failure_after_file_removal_rolls_back_all_state(self):
        plan=self.plan();before=self._snapshot();metadata={p:p.read_bytes() for p in (self.owner,self.registry,self.catalog)}
        original=manager._write_metadata
        def fail_once(changes,key):
            if key=='new':raise OSError('fixture failure after game files changed')
            return original(changes,key)
        with patch.object(manager,'_write_metadata',side_effect=fail_once):
            with self.assertRaisesRegex(OSError,'fixture failure'):manager.apply(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot())
        for path,raw in metadata.items():self.assertEqual(raw,path.read_bytes())
        self.assertEqual(manager.pending(),[])

    def test_partial_incoming_copy_never_becomes_a_game_container(self):
        plan=self.plan();before=self._snapshot();original=manager.shutil.copyfile
        def partial(source,target):
            if '.incoming-' in str(target):
                Path(target).write_bytes(b'partial');raise OSError('copy failed')
            return original(source,target)
        with patch.object(manager.shutil,'copyfile',side_effect=partial):
            with self.assertRaisesRegex(OSError,'copy failed'):manager.apply(plan['id'],plan['id'])
        self.assertEqual(before,self._snapshot())

    def test_explicit_recovery_restores_interrupted_removal(self):
        plan=self.plan();directory,full=manager._plan(plan['id']);before=self._snapshot()
        for name,record in full['install'].items():manager.copy_atomic(directory/'incoming'/name,self.mods/name,record)
        for name in (self.old_menu + '.utoc', self.old_menu + '.ucas'):
            (self.mods / name).unlink()
        (self.mods/next(iter(full['remove']))).unlink()
        manager.atomic(directory/'journal.json',manager.packed(dict(state='applying',id=plan['id'])))
        self.assertEqual(manager.pending(),[plan['id']])
        result=manager.recover(plan['id'],plan['id'])
        self.assertEqual(result['state'],'recovered');self.assertEqual(before,self._snapshot())

    def test_incomplete_or_unrelated_ownership_is_rejected(self):
        data=manager.read(self.registry);row=data['stages'][self.a];row['files']['stock.pak']=next(iter(row['files'].values()))
        self.registry.write_bytes(manager.packed(data));before=self._snapshot()
        with self.assertRaises(ValueError):self.plan()
        self.assertEqual(before,self._snapshot())

    def test_stock_or_path_identifiers_are_never_accepted(self):
        for value in ('WalesS4HafrenSouth','../lidar-111111111111','lidar-111111111111/other'):
            with self.assertRaises(ValueError):manager.prepare(value)
        self.assertFalse(manager.private_file(self.a,'../pakchunk99-ContourPaintLidar111111111111_82_P.pak'))


if __name__=='__main__':unittest.main()
