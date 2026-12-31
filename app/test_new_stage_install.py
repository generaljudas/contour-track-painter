"""Exercise reviewed terrain reuse, painting replacement and rollback locally."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import new_stage_install as install


def sha(data):
    return hashlib.sha256(data).hexdigest()


class InstallTests(unittest.TestCase):
    def test_unchanged_dressing_requires_identical_draft_and_all_chunks(self):
        snapshot = dict(stage=self.key, added=[], stage_dressing={'density':'auto'})
        revision = install.fingerprint(snapshot)
        before = dict(stage=self.key, level='Example', project_sha256=revision,
                      stage_dressing=snapshot['stage_dressing'], records=[],
                      container_roles={'world':'world','paint':'paint'},
                      file_hashes={'world'+ext:'same' for ext in install.EXTENSIONS},
                      container_chunks={'world':{'terrain':'same'}, 'paint':{'crowd':'same'}})
        after = dict(before, incremental_parent_revision=revision,
                     incremental_deletion={'removed_ids':0})
        install._incremental_ground_unchanged(before, after, snapshot=snapshot)
        for invalid in (None, dict(snapshot, added=[{'id':'different'}])):
            with self.assertRaisesRegex(ValueError, 'no verified'):
                install._incremental_ground_unchanged(before, after, snapshot=invalid)
        after['container_chunks'] = dict(before['container_chunks'], paint={'crowd':'different'})
        with self.assertRaisesRegex(ValueError, 'unexpected painting'):
            install._incremental_ground_unchanged(before, after, snapshot=snapshot)

    def test_quick_drive_descriptor_uses_installed_menu_and_draft_title(self):
        import os
        menu='pakchunk99-ContourMenuLidar0123456789ab_97_P.utoc'
        raw=b'menu';(self.mods/menu).write_bytes(raw)
        plan={'stage':self.key,'title':'taking the reigns','build':'test-build','length_km':0.069,
              'level':'ContourLidar0123456789ab','container_roles':{Path(menu).stem:'menu'},
              'actions':{'install':{menu:{'bytes':len(raw),'sha256':sha(raw)}}},'retain':{}}
        with patch.dict(os.environ,{'LOCALAPPDATA':str(self.root/'appdata')}):
            install._quick_drive_descriptor(plan,self.mods,self.data)
        descriptor=json.loads((self.root/'appdata'/'CreatorRallyQuickDrive'/'catalogs'/
                               ('contour-'+self.key+'.json')).read_text())
        self.assertEqual(descriptor['stages'][0]['name'],'taking the reigns (Forward)')
        self.assertEqual(descriptor['stages'][0]['id'],'ContourLidar0123456789abFullForward')
        self.assertEqual(descriptor['stages'][0]['length_km'],0.069)
        self.assertEqual(descriptor['sha256'],sha(raw))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.mods = self.root/'game'/'~mods'
        self.mods.mkdir(parents=True)
        self.data = self.root/'local'
        (self.data/'builds').mkdir(parents=True)
        self.receipt = self.data/'engine-state/installed.json'
        self.receipt.parent.mkdir()
        self.receipt.write_text(json.dumps({'destination':str(self.mods),'files':{},'created_directory':False}))
        self.key = 'lidar-0123456789ab'
        self.tables = {'/table/'+str(n) for n in range(4)}
        self.container_data = {}
        game = SimpleNamespace(paks=self.mods.parent,build='test-build',read=lambda path:b'stock'+path.encode())
        def container(file):
            rows = self.container_data[Path(file).stem]
            return SimpleNamespace(files=rows,read=lambda path:rows[path])
        self.game = game
        self.patches = [patch.dict(os.environ, {'LOCALAPPDATA': str(self.root/'appdata')}),
                        patch.object(install,'DATA',self.data),patch.object(install,'RECEIPT',self.receipt),
                        patch.object(install,'game',lambda:game),patch.object(install,'validate_root',lambda p:p),
                        patch.object(install,'closed',lambda:None),patch.object(install,'_container',container),
                        patch.object(install,'_menu_paths',lambda:self.tables)]
        for item in self.patches:item.start()

    def tearDown(self):
        for item in reversed(self.patches):item.stop()
        self.temp.cleanup()

    def build(self,version,paint=b'paint',installed_menu=None):
        source = self.data/'builds'/('draft-'+str(version))
        source.mkdir()
        identity = self.key[6:]
        world = 'pakchunk99-ContourLidarWorld'+identity+'11223344_9_P'
        painting = 'pakchunk99-ContourPaintLidar'+identity+'_'+str(version)+'_P'
        menu = 'pakchunk99-ContourMenuLidar'+identity+'_'+str(version)+'_P'
        roles = {world:'world',painting:'paint',menu:'menu'}
        level = 'ContourLidar'+identity
        payloads = {world:{'/'+level:b'base'},painting:{'/'+level:paint,'/'+level+'/foliage':paint},
                    menu:{path:identity.encode()+path.encode() for path in self.tables}}
        self.container_data.update(payloads)
        files, hashes = [],{}
        for stem,role in roles.items():
            for ext in install.EXTENSIONS:
                name = stem+ext
                # Cached world is byte-identical across builds.
                raw = (stem+ext).encode()+ (paint if role=='paint' else b'')
                (source/name).write_bytes(raw)
                files.append(name);hashes[name]=sha(raw)
        providers = []
        for path in self.tables:
            previous = self.container_data[installed_menu][path] if installed_menu else b'stock'+path.encode()
            providers.append({'path':path,'source':installed_menu+'.utoc' if installed_menu else 'stock.utoc',
                              'source_mode':'managed_menu' if installed_menu else 'stock',
                              'prior_sha256':sha(previous)})
        audit = {'new_stage':True,'stage':self.key,'level':level,'game_build':self.game.build,
                 'revision':'revision','container_roles':roles,'files':files,'file_hashes':hashes,
                 'container_chunks':{s:{p:sha(r) for p,r in rows.items()} for s,rows in payloads.items()},
                 'providers':providers,'menu_tables_changed':4}
        (source/'audit.json').write_text(json.dumps(audit))
        (source/'project.trackpaint.json').write_text(json.dumps({'stage':self.key,'added':[]}))
        return source,world,painting,menu

    def test_first_draft_bank_requires_matching_snapshot_and_includes_menu(self):
        source, *_ = self.build(82)
        audit = install.read(source/'audit.json')
        doc = install.read(source/'project.trackpaint.json')
        doc['draft_camber'] = [dict(at=150, length=80, degrees=4)]
        audit['project_sha256'] = install.fingerprint(doc)
        (source/'original-scenery.zip').write_bytes(b'scenery')
        original = {}
        for role in ('world', 'paint', 'collision'):
            (source/('original-'+role+'.bin')).write_bytes(role.encode())
            original[role] = sha(role.encode())
        audit['camber'] = dict(draft_revision=audit['project_sha256'], edits=doc['draft_camber'],
                               original=original, scenery=dict(sha256=sha(b'scenery')))
        (source/'audit.json').write_text(json.dumps(audit))
        with self.assertRaisesRegex(ValueError, 'saved draft'):
            install.prepare(source)
        (source/'project.trackpaint.json').write_text(json.dumps(doc))
        plan = install.prepare(source)
        self.assertEqual(plan['camber_edits'], doc['draft_camber'])
        self.assertEqual(len(plan['actions']['install']), 9)
        install.apply(source/'install-plan.json', plan['plan_id'])
        self.assertEqual(len(list(self.mods.iterdir())), 9)

    def test_repeat_reuses_world_skips_unchanged_menu_and_rolls_back(self):
        first,world,painting,menu = self.build(82)
        plan = install.prepare(first)
        self.assertEqual(len(plan['actions']['install']),9)
        self.assertEqual(plan['actions']['remove'],{})
        self.assertEqual(list(self.mods.iterdir()),[]) # Preparing has no game writes.
        install.apply(first/'install-plan.json',plan['plan_id'])
        second,world2,painting2,menu2 = self.build(83,b'new-paint',menu)
        plan2 = install.prepare(second)
        self.assertEqual(plan2['menu_tables_changed'],0)
        self.assertEqual(set(plan2['actions']['install']),{painting2+e for e in install.EXTENSIONS})
        self.assertEqual(set(plan2['actions']['remove']),{painting+e for e in install.EXTENSIONS})
        self.assertTrue((second/'backup'/(painting+'.ucas')).is_file())
        install.apply(second/'install-plan.json',plan2['plan_id'])
        self.assertTrue((self.mods/(world+'.ucas')).is_file())
        self.assertTrue((self.mods/(menu+'.ucas')).is_file())
        self.assertFalse((self.mods/(painting+'.ucas')).exists())
        install.restore(second/'install-plan.json',plan2['plan_id'])
        self.assertTrue((self.mods/(painting+'.ucas')).is_file())
        self.assertFalse((self.mods/(painting2+'.ucas')).exists())

    def test_camber_recovery_requires_both_surfaces_and_original_scenery(self):
        from stage_version import verify_recovery
        originals = {label:sha(label.encode()) for label in ('world', 'paint', 'collision')}
        audit = dict(camber=dict(original=originals, scenery=dict(sha256=sha(b'cells'))))
        for key in originals:
            (self.data/('original-'+key+'.bin')).write_bytes(key.encode())
        archive = self.data/'original-scenery.zip'
        archive.write_bytes(b'cells')
        verify_recovery(self.data, audit)
        archive.write_bytes(b'stale')
        with self.assertRaisesRegex(ValueError, 'recovery'):
            verify_recovery(self.data, audit)

    def test_stage_version_follows_content_and_rejects_snapshot_drift(self):
        self.game.build = '26756580'
        first, _, _, menu = self.build(82)
        plan = install.prepare(first)
        version = plan['stage_version']
        self.assertEqual(install.apply(first/'install-plan.json', plan['plan_id'])['stage_version'], version)
        from stage_version import verify_active
        self.assertEqual(verify_active(self.key)['version'], version)
        second, *_ = self.build(83, b'new-paint', menu)
        next_plan = install.prepare(second)
        self.assertNotEqual(version['content'], next_plan['stage_version']['content'])
        (second/'project.trackpaint.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'stage version'):
            install.apply(second/'install-plan.json', next_plan['plan_id'])
        private = next(n for n in plan['actions']['install'] if 'PaintLidar' in n)
        (self.mods/private).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'changed'):
            verify_active(self.key)

    def test_paint_clone_updates_one_cell_retains_world_menu_and_recovers(self):
        """A full cloned paint archive can change a cell without remounting world/menu."""
        import stage_management as manager
        self.game.build = '26756580'
        first, world, old_paint, menu = self.build(82)
        level='ContourLidar'+self.key[6:]
        main='acr/Content/Levels/'+level+'.umap'
        prefix='acr/Content/Levels/'+level+'/_Generated_/'
        target=prefix+'target.umap'
        other=prefix+'other.umap'
        before_chunks={main:b'main-streaming',target:b'visible-slots',other:b'unchanged-slots'}
        self.container_data[old_paint]=before_chunks
        old_audit=install.read(first/'audit.json')
        old_audit['title']='Stable stage title'
        old_audit['records']=[{'copy_id':'target','mesh':'mesh-a','instances':2,'hidden_slots':0,'placement_ids':['a','b']},
                              {'copy_id':'other','mesh':'mesh-b','instances':1,'hidden_slots':0,'placement_ids':['c']}]
        old_audit['container_chunks'][old_paint]={p:sha(v) for p,v in before_chunks.items()}
        (first/'audit.json').write_text(json.dumps(old_audit))
        old_plan=install.prepare(first)
        result=install.apply(first/'install-plan.json',old_plan['plan_id'])
        self.assertNotIn('stage_management_error',result)
        original_owner=install.read(self.receipt)['files']
        original_registry=manager.registry()['stages'][self.key]
        catalog=install._catalog_path(self.key)
        original_catalog=catalog.read_bytes()
        world_before={world+e:(self.mods/(world+e)).read_bytes() for e in install.EXTENSIONS}
        menu_before={menu+e:(self.mods/(menu+e)).read_bytes() for e in install.EXTENSIONS}

        second, _, new_paint, new_menu = self.build(83,b'cloned-paint',menu)
        after_chunks={**before_chunks,target:b'zero-scale-slots'}
        self.container_data[new_paint]=after_chunks
        new_audit=install.read(second/'audit.json')
        new_audit['title']='Stable stage title'
        new_audit['records']=[{'copy_id':'target','mesh':'mesh-a','instances':1,'hidden_slots':1,'placement_ids':['a']},
                              {'copy_id':'other','mesh':'mesh-b','instances':1,'hidden_slots':0,'placement_ids':['c']}]
        new_audit['container_roles'].pop(new_menu)
        new_audit['container_chunks'].pop(new_menu)
        new_audit['container_chunks'][new_paint]={p:sha(v) for p,v in after_chunks.items()}
        new_audit['files']=[n for n in new_audit['files'] if not n.startswith(new_menu)]
        new_audit['file_hashes']={n:h for n,h in new_audit['file_hashes'].items() if not n.startswith(new_menu)}
        new_audit['menu_tables_changed']=0
        new_audit.update(incremental_parent_source=str(first.resolve()),
                         incremental_parent_plan_id=old_plan['plan_id'],
                         incremental_parent_revision=old_plan['painting_revision'])
        bad={**new_audit,'incremental_parent_revision':'stale-parent'}
        (second/'audit.json').write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError,'parent installation changed'):
            install.prepare(second)
        bad={**new_audit};bad.pop('incremental_parent_revision')
        (second/'audit.json').write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError,'parent is incomplete'):
            install.prepare(second)
        bad={**new_audit,'road_appearance':[{'changed':True}]}
        (second/'audit.json').write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError,'road or ground settings'):
            install.prepare(second)
        bad={**new_audit,'container_chunks':{**new_audit['container_chunks'],new_paint:{**new_audit['container_chunks'][new_paint],other:sha(b'unexpected-change')}}}
        (second/'audit.json').write_text(json.dumps(bad))
        # The archive audit also catches the tampered package inventory.
        with self.assertRaisesRegex(ValueError,'Built package changed'):
            install.prepare(second)
        (second/'audit.json').write_text(json.dumps(new_audit))
        plan=install.prepare(second)
        self.assertEqual(set(plan['actions']['install']),{new_paint+e for e in install.EXTENSIONS})
        self.assertEqual(set(plan['actions']['remove']),{old_paint+e for e in install.EXTENSIONS})
        self.assertTrue(all(n in plan['retain'] for n in [*world_before,*menu_before]))
        self.assertEqual(before_chunks[main],after_chunks[main])
        self.assertEqual(before_chunks[other],after_chunks[other])
        self.assertNotEqual(before_chunks[target],after_chunks[target])

        # A same-stage change after review is detected before any swap.
        victim=self.mods/(old_paint+'.ucas'); original=victim.read_bytes();victim.write_bytes(b'edited after review')
        with self.assertRaises(ValueError):install.apply(second/'install-plan.json',plan['plan_id'])
        self.assertFalse((self.mods/(new_paint+'.ucas')).exists())
        victim.write_bytes(original)
        with patch.object(install,'closed',side_effect=ValueError('Close ACR')):
            with self.assertRaisesRegex(ValueError,'Close ACR'):install.apply(second/'install-plan.json',plan['plan_id'])
        self.assertFalse((self.mods/(new_paint+'.ucas')).exists())

        result=install.apply(second/'install-plan.json',plan['plan_id'])
        self.assertNotIn('stage_management_error',result)
        self.assertFalse((self.mods/(old_paint+'.ucas')).exists())
        self.assertTrue((self.mods/(new_paint+'.ucas')).exists())
        self.assertEqual(world_before,{n:(self.mods/n).read_bytes() for n in world_before})
        self.assertEqual(menu_before,{n:(self.mods/n).read_bytes() for n in menu_before})
        self.assertEqual(catalog.read_bytes(),original_catalog)
        row=manager.registry()['stages'][self.key]
        self.assertTrue(all(new_paint+e in row['files'] for e in install.EXTENSIONS))
        self.assertFalse(any(old_paint+e in row['files'] for e in install.EXTENSIONS))
        # The stage-management path must own the replacement and remove/recover
        # it without leaving the old paint or damaging the retained source draft.
        current_owner=install.read(self.receipt)['files']
        current_registry=manager.registry()['stages'][self.key]
        def menu_snapshot(mods, *, ignore=()):
            return {p.name:{'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
                    for p in mods.iterdir() if p.is_file() and '-ContourMenu' in p.name and p.name not in ignore}
        def remove_stage(game, level_name, directory, stem):
            directory.mkdir(parents=True)
            for ext in install.EXTENSIONS:(directory/(stem+ext)).write_bytes(b'other-stage-menu'+ext.encode())
            return {'files':[stem+ext for ext in install.EXTENSIONS],
                    'row_audit':[{'removed_rows':[level_name],'retained_rows':1}], 'variant_worlds':{}}
        with patch.object(manager,'game_context',lambda:(self.game,self.mods)), \
             patch.object(manager,'game_closed',lambda:None), \
             patch.object(manager,'operations_root',lambda:self.data/'stage-management'), \
             patch.object(manager,'_menu_snapshot',menu_snapshot), \
             patch.object(manager,'_superseded_menus',lambda mods,snapshot:snapshot), \
             patch.object(manager,'_verify_private_packages',lambda *args:None), \
             patch.object(manager.shutil,'disk_usage',return_value=SimpleNamespace(total=100*1024**3,free=90*1024**3,used=10*1024**3)), \
             patch('stage_management_menu.remove_stage',remove_stage):
            removal=manager.prepare(self.key)
            self.assertEqual(set(removal['remove']),{stem+e for stem in (world,new_paint,menu) for e in install.EXTENSIONS})
            self.assertEqual(set(menu_snapshot(self.mods)), set(menu_before))
            manager.apply(removal['id'],removal['id'])
            self.assertFalse((self.mods/(new_paint+'.ucas')).exists())
            self.assertTrue((second/'project.trackpaint.json').exists())
            manager.restore(removal['id'],removal['id'])
            self.assertEqual(install.read(self.receipt)['files'],current_owner)
            self.assertEqual(manager.registry()['stages'][self.key],current_registry)
            self.assertTrue((self.mods/(new_paint+'.ucas')).exists())
        install.restore(second/'install-plan.json',plan['plan_id'])
        self.assertEqual(install.read(self.receipt)['files'],original_owner)
        self.assertEqual(manager.registry()['stages'][self.key],original_registry)
        self.assertEqual(catalog.read_bytes(),original_catalog)

    def registered_build(self, version, previous_menu=None, legacy=False, editor=False):
        self.game.build = '26756580'
        folder, _, _, menu = self.build(version, str(version).encode(), previous_menu)
        if editor:
            folder = folder.rename(folder.with_name(self.key + '-' + format(version, '032x')))
        audit = install.read(folder/'audit.json')
        audit['title'] = 'Draft '+str(version)
        # Give each revision a distinct menu and a distinct catalog entry.
        for path in self.tables:
            raw = (path+str(version)).encode()
            self.container_data[menu][path] = raw
            audit['container_chunks'][menu][path] = sha(raw)
        (folder/'audit.json').write_text(json.dumps(audit))
        plan = install.prepare(folder)
        if legacy:
            plan.pop('previous_metadata')
            plan.pop('plan_id')
            plan['plan_id'] = install.fingerprint(plan)[:16]
            (folder/'install-plan.json').write_text(json.dumps(plan))
        result = install.apply(folder/'install-plan.json', plan['plan_id'])
        self.last_result = result
        self.assertNotIn('stage_management_error', result)
        return folder/'install-plan.json', plan['plan_id'], menu

    def editor_start(self):
        first, _, menu = self.registered_build(82, editor=True)
        self.assertEqual(self.last_result['cleanup']['builds'], 0)
        return first.parent, menu

    def test_retention_keeps_active_build_and_pending_draft_only(self):
        from stage_version import verify_active
        first, menu = self.editor_start()
        pending, *_ = self.build(91)
        draft = self.data/'drafts'/'sample.json'
        draft.parent.mkdir()
        draft.write_bytes(b'author')
        size = sum(f.stat().st_size for f in first.iterdir())
        second, code, menu = self.registered_build(83, menu, editor=True)
        self.assertEqual(self.last_result['cleanup']['builds'], 1)
        self.assertGreater(self.last_result['cleanup']['bytes'], size)
        self.assertFalse(first.exists())
        self.assertFalse((second.parent/'backup').exists())
        self.assertTrue((pending/'project.trackpaint.json').exists())
        self.assertEqual(draft.read_bytes(), b'author')
        self.assertEqual(verify_active(self.key)['plan_id'], code)
        with self.assertRaisesRegex(ValueError, 'GitHub Releases'):
            install.restore(second, code)
        self.assertEqual(verify_active(self.key)['plan_id'], code)
        third, _, menu = self.registered_build(84, menu, editor=True)
        fourth, code, _ = self.registered_build(85, menu, editor=True)
        self.assertFalse(second.exists())
        self.assertFalse(third.exists())
        self.assertEqual(set((self.data/'builds').iterdir()), {fourth.parent, pending})
        self.assertFalse((fourth.parent/'backup').exists())
        self.assertEqual(verify_active(self.key)['plan_id'], code)

    def test_retention_leaves_changed_packages_and_unknown_files_alone(self):
        from stage_version import verify_active
        first, menu = self.editor_start()
        package = next(first.glob('*.ucas'))
        package.write_bytes(b'edited')
        second, approval, menu = self.registered_build(83, menu, editor=True)
        self.assertEqual(self.last_result['cleanup']['skipped'], 1)
        self.assertEqual(verify_active(self.key)['plan_id'], approval)
        self.assertEqual(package.read_bytes(), b'edited')
        (second.parent/'notes.txt').write_bytes(b'keep')
        self.registered_build(84, menu, editor=True)
        self.assertEqual(self.last_result['cleanup']['skipped'], 2)
        self.assertEqual((second.parent/'notes.txt').read_bytes(), b'keep')

    def test_retention_never_follows_links_or_other_registry_references(self):
        first, menu = self.editor_start()
        other = self.root/'other'
        other.hardlink_to(next(first.glob('*.ucas')))
        second, _, _ = self.registered_build(83, menu, editor=True)
        self.assertEqual(self.last_result['cleanup']['skipped'], 1)
        self.assertTrue(first.exists())
        other.unlink()
        data = install.management.registry()
        data['stages']['lidar-ffffffffffff'] = dict(source=str(first))
        with patch.object(install.management, 'registry', return_value=data):
            from build_retention import retire
            self.assertEqual(retire(install.read(second), second.parent)['builds'], 0)
        self.assertTrue(first.exists())

    def test_retention_keeps_protected_plans_and_stage_manager_recovery(self):
        from build_retention import retire
        first, menu = self.editor_start()
        plan = (first/'install-plan.json').read_bytes()
        op = self.data/'stage-management'/('a'*24)
        op.mkdir(parents=True)
        (op/'plan.json').write_text(json.dumps(dict(source=str(first))))
        second, _, _ = self.registered_build(83, menu, editor=True)
        self.assertEqual(self.last_result['cleanup']['builds'], 0)
        self.assertTrue((first/'installation.json').exists())
        pin = {self.key:dict(plan_id=json.loads(plan)['plan_id'])}
        with patch('stage_protection.policies',return_value=pin), patch.object(install.management,'operation_directories',return_value=[]):
            self.assertEqual(retire(install.read(second), second.parent)['builds'], 1)
            self.assertEqual(retire(install.read(second), second.parent)['bytes'], 0)
        self.assertEqual([p.name for p in first.iterdir()], ['install-plan.json'])
        self.assertEqual((first/'install-plan.json').read_bytes(), plan)

    def test_changed_rollback_folder_blocks_cleanup_after_commit(self):
        from build_retention import retire
        first, menu = self.editor_start()
        with patch('build_retention.retire', return_value={}):
            second, _, _ = self.registered_build(83, menu, editor=True)
        backup = second.parent/'backup'
        item = next(backup.glob('*.ucas'))
        original = item.read_bytes()
        item.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError, 'rollback package'):
            retire(install.read(second), second.parent)
        self.assertTrue(first.exists())
        item.write_bytes(original)
        (backup/'extra.txt').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'rollback folder'):
            retire(install.read(second), second.parent)
        self.assertTrue(first.exists())
        self.assertTrue(item.exists())

    def test_failed_registration_does_not_start_cleanup(self):
        first, menu = self.editor_start()
        folder, *_ = self.build(84, b'new', menu)
        plan = install.prepare(folder)
        with patch.object(install.management, 'register_installation_locked', side_effect=OSError('busy')), \
             patch('build_retention.retire') as cleanup:
            result = install.apply(folder/'install-plan.json', plan['plan_id'])
        cleanup.assert_not_called()
        self.assertIn('stage_management_error', result)
        self.assertTrue(first.exists())

    def test_cleanup_failure_cannot_reverse_a_committed_install(self):
        from stage_version import verify_active
        first, menu = self.editor_start()
        with patch('build_retention.retire', side_effect=PermissionError('file busy')):
            _, approval, _ = self.registered_build(84, menu, editor=True)
        self.assertEqual(self.last_result['cleanup_error'], 'file busy')
        self.assertEqual(self.last_result['state'], 'installed')
        self.assertEqual(verify_active(self.key)['plan_id'], approval)
        self.assertTrue(first.exists())

    def test_broken_history_cannot_select_deletion_targets(self):
        first, menu = self.editor_start()
        with patch('build_retention.retire', return_value={}):
            second, _, menu = self.registered_build(83, menu, editor=True)
        original = second.read_bytes()
        second.write_text(json.dumps(dict(json.loads(original), source=str(first))))
        self.registered_build(84, menu, editor=True)
        self.assertIn('cleanup_error', self.last_result)
        self.assertTrue(first.exists())

    def test_rollback_restores_prior_catalog_registry_and_stage_files(self):
        import stage_management as manager
        from automation import dispatch
        first, first_id, first_menu = self.registered_build(82)
        catalog = install._catalog_path(self.key)
        first_catalog = catalog.read_bytes()
        first_row = manager.registry()['stages'][self.key]
        first_owner = install.read(self.receipt)['files']
        second, second_id, _ = self.registered_build(83, first_menu)
        self.assertNotEqual(catalog.read_bytes(), first_catalog)
        self.assertEqual(manager.registry()['stages'][self.key]['title'], 'Draft 83')
        unrelated = dict(first_row, stage='lidar-ffffffffffff', title='Other stage')
        data = manager.registry()
        data['stages'][unrelated['stage']] = unrelated
        manager.atomic(manager.registry_path(), manager.packed(data))

        with patch.object(manager, 'atomic', side_effect=OSError('interrupted registry write')):
            with self.assertRaisesRegex(OSError, 'interrupted'):
                dispatch('install.restore', dict(file=str(second), approval=second_id))
        self.assertEqual(install.read(self.receipt)['files'], first_owner)
        dispatch('install.restore', dict(file=str(second), approval=second_id))
        self.assertEqual(catalog.read_bytes(), first_catalog)
        self.assertEqual(manager.registry()['stages'][self.key], first_row)
        self.assertEqual(install.read(second.parent/'installation.json')['state'], 'restored')
        dispatch('install.restore', dict(file=str(first), approval=first_id))
        self.assertEqual(manager.registry()['stages'], {unrelated['stage']:unrelated})
        self.assertFalse(catalog.exists())
        self.assertEqual(list(self.mods.iterdir()), [])

    def test_preview_23_rollback_repairs_already_reverted_files(self):
        import stage_management as manager
        first, first_id, old_menu = self.registered_build(82, legacy=True)
        old_catalog = install.read(install._catalog_path(self.key))
        second, second_id, _ = self.registered_build(83, old_menu, legacy=True)
        # Simulate the old API completing both its package swap and receipt.
        plan = install.read(second)
        install.switch(self.mods, plan['actions']['install'], plan['actions']['remove'],
                       second.parent, second.parent/'backup', self.receipt, False, plan['retain'])
        (second.parent/'installation.json').write_text(json.dumps(
            dict(plan_id=second_id, stage=self.key, state='restored')))
        install.restore(second, second_id)
        self.assertEqual(manager.registry()['stages'][self.key]['source'], str(first.parent))
        self.assertEqual(install.read(install._catalog_path(self.key)), old_catalog)
        install.restore(first, first_id)
        self.assertNotIn(self.key, manager.registry()['stages'])
        self.assertFalse(install._catalog_path(self.key).exists())

    def test_changed_catalog_blocks_rollback_before_file_swap(self):
        first, approval, _ = self.registered_build(82)
        catalog = install._catalog_path(self.key)
        catalog.write_text(json.dumps({'edited':'independently'}))
        installed = install.read(self.receipt)
        with self.assertRaisesRegex(ValueError, 'catalog changed'):
            install.restore(first, approval)
        self.assertEqual(install.read(self.receipt), installed)
        self.assertEqual(install.read(catalog), {'edited':'independently'})

    def test_paint_update_keeps_superseded_menu_for_launcher_catalog(self):
        first, _, old_paint, menu = self.build(82)
        plan = install.prepare(first)
        install.apply(first/'install-plan.json', plan['plan_id'])
        superseded = menu.replace('_82_P', '_80_P')
        owner = json.loads(self.receipt.read_bytes())
        for ext in install.EXTENSIONS:
            raw = (self.mods/(menu+ext)).read_bytes()
            (self.mods/(superseded+ext)).write_bytes(raw)
            owner['files'][superseded+ext] = sha(raw)
        self.receipt.write_text(json.dumps(owner))
        self.container_data[superseded] = self.container_data[menu]
        second, _, _, _ = self.build(83, b'new-paint', menu)
        update = install.prepare(second)
        self.assertEqual(set(update['actions']['remove']), {old_paint+e for e in install.EXTENSIONS})
        self.assertTrue(all(superseded+e in update['retain'] for e in install.EXTENSIONS))

    def test_second_stage_keeps_first_launcher_menu_provider(self):
        first, _, _, menu = self.build(82)
        audit = json.loads((first/'audit.json').read_bytes())
        audit['title'] = 'First starter'
        audit['timing_gates_m'] = [50, 75, 100, 119]
        (first/'audit.json').write_text(json.dumps(audit))
        with patch.dict(os.environ, {'LOCALAPPDATA': str(self.root/'appdata')}):
            plan = install.prepare(first)
            install.apply(first/'install-plan.json', plan['plan_id'])
            catalog = self.root/'appdata/CreatorRallyQuickDrive/catalogs'/('contour-'+self.key+'.json')
            descriptor = json.loads(catalog.read_bytes())
            self.assertEqual(descriptor['stages'][0]['length_km'],0.069)
            self.key = 'lidar-fedcba987654'
            second, _, _, second_menu = self.build(83, installed_menu=menu)
            audit = json.loads((second/'audit.json').read_bytes())
            audit['title'] = 'Second starter'
            (second/'audit.json').write_text(json.dumps(audit))
            plan2 = install.prepare(second)
            self.assertFalse(plan2['actions']['remove'])
            install.apply(second/'install-plan.json', plan2['plan_id'])
            self.assertEqual(json.loads(catalog.read_bytes()), descriptor)
            self.assertEqual(sha((self.mods/descriptor['provider']).read_bytes()), descriptor['sha256'])
            self.assertTrue((self.mods/(second_menu+'.utoc')).is_file())

    def test_category_change_retires_old_menu_and_rebinds_catalog_transactionally(self):
        first, _, _, old_menu = self.build(82)
        audit = install.read(first/'audit.json')
        audit['title'] = 'First stage'
        (first/'audit.json').write_bytes(install.packed(audit))
        old_plan = install.prepare(first)
        install.apply(first/'install-plan.json', old_plan['plan_id'])
        first_catalog = install._catalog_path(self.key)
        original = first_catalog.read_bytes()
        level = 'ContourLidar'+self.key[6:]
        retired = {old_menu+ext: old_plan['actions']['install'][old_menu+ext]
                   for ext in install.EXTENSIONS}
        self.key = 'lidar-fedcba987654'
        second, _, _, new_menu = self.build(83, installed_menu=old_menu)
        audit = install.read(second/'audit.json')
        audit.update(title='Second stage', compact_menu=True)
        (second/'audit.json').write_bytes(install.packed(audit))

        def rebind(plan, source, menus, provider):
            return install.management._catalog_changes(
                plan['build'], plan['level'], menus, provider,
                plan['actions']['install'][provider]['sha256'],
                {level+'FullForward': [level]}, remove=False)

        with patch.object(install.management, '_menu_snapshot', return_value=retired), patch.object(
                install.management, '_superseded_menus', return_value=retired), patch.object(
                install, '_catalog_rebindings', side_effect=rebind):
            plan = install.prepare(second)
        self.assertEqual(plan['actions']['remove'], retired)
        self.assertEqual(first_catalog.read_bytes(), original)
        first_catalog.write_text('{"changed":true}')
        with self.assertRaisesRegex(ValueError, 'launcher entries changed'):
            install.apply(second/'install-plan.json', plan['plan_id'])
        first_catalog.write_bytes(original)
        install.apply(second/'install-plan.json', plan['plan_id'])
        actual = install.read(first_catalog)
        self.assertEqual(actual['provider'], new_menu+'.utoc')
        self.assertEqual(actual['stages'], json.loads(original)['stages'])
        self.assertFalse((self.mods/(old_menu+'.utoc')).exists())
        install.restore(second/'install-plan.json', plan['plan_id'])
        self.assertEqual(first_catalog.read_bytes(), original)
        self.assertTrue((self.mods/(old_menu+'.utoc')).is_file())

    def test_modified_active_menu_blocks_approved_install(self):
        first,world,painting,menu = self.build(82)
        plan = install.prepare(first)
        install.apply(first/'install-plan.json',plan['plan_id'])
        second,_,_,_ = self.build(83,b'next',menu)
        plan2 = install.prepare(second)
        prior_files = sorted(p.name for p in self.mods.iterdir())
        self.container_data[menu][next(iter(self.tables))] = b'changed-after-approval'
        with self.assertRaisesRegex(ValueError,'active menu changed'):
            install.apply(second/'install-plan.json',plan2['plan_id'])
        self.assertEqual(prior_files,sorted(p.name for p in self.mods.iterdir()))

    def test_scope_and_incomplete_trios_rejected(self):
        for name in ('../escape.pak','pakchunk99-ContourPaintLidar0123456789ab_82_P.pak'):
            with self.assertRaises(ValueError):install._complete([name])
        with self.assertRaises(ValueError):install._stem_role(self.key,'pakchunk99-ContourPaintAjo_82_P','paint')

    def daily(self):
        import new_stage_menu as menus
        toc = self.mods/menus.DAILY_LIST
        for ext in install.EXTENSIONS:
            toc.with_suffix(ext).write_bytes(b'list')
        base = patch.object(menus,'REMIX',self.root)
        base.start()
        self.addCleanup(base.stop)
        empty = menus.REMIX/'stagegen/build/empty_mod.pak'
        empty.parent.mkdir(parents=True)
        empty.write_bytes(toc.with_suffix('.pak').read_bytes())
        files = {p:i for i,p in enumerate(menus.TABLE_PATHS)}
        header = menus.container_header_chunk_id(7)
        archive = SimpleNamespace(files=files, container_id=7, chunk_ids=list(range(5)), chunk_index={header:4})
        original = install._container
        mock = patch.object(install, '_container', lambda file: archive if file == toc else original(file))
        mock.start()
        self.addCleanup(mock.stop)
        return toc,archive

    def test_daily_rebuild_keeps_ownership_checks_approval_and_rollback_separate(self):
        import new_stage_menu as menus
        toc, archive = self.daily()
        self.assertEqual(menus.menu_priority(self.mods), 81)
        source, _, _, menu = self.build(81)
        plan = install.prepare(source)
        self.assertEqual(len(plan['merged_menu_files']), 3)
        self.assertEqual(plan['daily_refresh'], {})
        self.assertFalse(set(plan['merged_menu_files']) & (set(plan['retain']) | set(plan['actions']['install'])))
        toc.with_suffix('.ucas').write_bytes(b'refresh during review')
        with self.assertRaisesRegex(ValueError,'combined stage list changed'):
            install.apply(source/'install-plan.json',plan['plan_id'])
        self.assertFalse((self.mods/(menu+'.utoc')).exists())
        plan = install.prepare(source)
        install.apply(source/'install-plan.json',plan['plan_id'])
        self.assertEqual(menus.menu_priority(self.mods), 82)
        self.assertNotIn(toc.name,json.loads(self.receipt.read_bytes())['files'])
        toc.with_suffix('.ucas').write_bytes(b'new daily output')
        install.restore(source/'install-plan.json',plan['plan_id'])
        self.assertEqual(toc.with_suffix('.ucas').read_bytes(),b'new daily output')
        self.assertFalse((self.mods/(menu+'.utoc')).exists())

    def test_daily_name_is_not_enough_to_allow_an_override(self):
        import new_stage_menu as menus
        toc,archive = self.daily()
        self.assertFalse(menus.merged_list(self.mods/'other_999_P.utoc', archive))
        with self.assertRaisesRegex(ValueError, 'below the combined'):
            install.prepare(self.build(1000)[0])
        archive.files['unrelated.umap']=5
        archive.chunk_ids.append(5)
        with self.assertRaisesRegex(ValueError,'Unexpected content'):
            install._merged_files(self.mods)
        del archive.files['unrelated.umap']
        with self.assertRaisesRegex(ValueError,'Unexpected content'):
            install._merged_files(self.mods)
        archive.chunk_ids.pop()
        toc.with_suffix('.pak').write_bytes(b'not empty')
        with self.assertRaisesRegex(ValueError,'Unexpected content'):
            install._merged_files(self.mods)
        toc.with_suffix('.ucas').unlink()
        with self.assertRaisesRegex(ValueError,'ordinary installed file'):
            install._merged_files(self.mods)

    def test_only_run_the_reviewed_daily_client_and_check_for_the_stage(self):
        import workflow
        exe = str(self.root/'ACR-Daily.exe')
        client = dict(exe=exe, sha256='reviewed')
        plan = dict(daily_refresh=client, destination=str(self.mods), level='MyTrack')
        with patch.object(install,'daily_client',return_value=client) as detect, patch.object(
                workflow.subprocess, 'run') as run, patch.object(workflow,'_lists_stage',return_value=True) as verify:
            detect.return_value = dict(client,sha256='replaced')
            self.assertIn('Open ACR Daily',workflow.refresh_daily(plan))
            run.assert_not_called()
            detect.return_value = client
            run.return_value.returncode = 3
            self.assertIn('busy',workflow.refresh_daily(plan))
            self.assertEqual(run.call_args.args[0],[exe,'--rebuild-lists'])
            verify.assert_not_called()
            run.return_value.returncode = 0
            self.assertEqual(workflow.refresh_daily(plan),'ACR Daily lists this stage.')
            verify.return_value = False
            self.assertIn('did not list',workflow.refresh_daily(plan))
            legacy = self.mods/'AcrLauncher Merged Tables'/'AcrLauncherTables_1000_P.utoc'
            legacy.parent.mkdir()
            legacy.touch()
            verify.side_effect = [True,False]
            self.assertIn('higher-priority',workflow.refresh_daily(plan))

    def test_multiple_external_contour_menus_are_checked_and_preserved(self):
        stems=['pakchunk99-ContourMenuLidar111111111111_93_P',
               'pakchunk99-ContourMenuLidar222222222222_94_P']
        for stem in stems:
            self.container_data[stem]={path:b'table' for path in self.tables}
            for ext in install.EXTENSIONS:
                (self.mods/(stem+ext)).write_bytes((stem+ext).encode())
        owner={'files':{}}
        records=install._external_menu_files(self.mods, [], owner)
        self.assertEqual(set(records),{stem+ext for stem in stems for ext in install.EXTENSIONS})
        (self.mods/(stems[0]+'.ucas')).write_bytes(b'changed')
        self.assertNotEqual(records,install._external_menu_files(self.mods, [], owner))
        self.container_data[stems[0]]['/other']=b'unrelated'
        with self.assertRaisesRegex(ValueError,'unexpected packages'):
            install._external_menu_files(self.mods, [], owner)


if __name__=='__main__':unittest.main()
