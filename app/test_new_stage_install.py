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
        self.receipt = self.root/'owner.json'
        self.receipt.write_text(json.dumps({'destination':str(self.mods),'files':{},'created_directory':False}))
        self.key = 'lidar-0123456789ab'
        self.tables = {'/table/'+str(n) for n in range(4)}
        self.container_data = {}
        game = SimpleNamespace(paks=self.mods.parent,build='test-build',read=lambda path:b'stock'+path.encode())
        def container(file):
            rows = self.container_data[Path(file).stem]
            return SimpleNamespace(files=rows,read=lambda path:rows[path])
        self.patches = [patch.object(install,'DATA',self.data),patch.object(install,'RECEIPT',self.receipt),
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
        audit = {'new_stage':True,'stage':self.key,'level':level,'game_build':'test-build',
                 'revision':'revision','container_roles':roles,'files':files,'file_hashes':hashes,
                 'container_chunks':{s:{p:sha(r) for p,r in rows.items()} for s,rows in payloads.items()},
                 'providers':providers,'menu_tables_changed':4}
        (source/'audit.json').write_text(json.dumps(audit))
        (source/'project.trackpaint.json').write_text(json.dumps({'stage':self.key,'added':[]}))
        return source,world,painting,menu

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
