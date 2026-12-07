"""Exercise reviewed terrain reuse, painting replacement and rollback locally."""
import hashlib
import json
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
        plan={'stage':self.key,'title':'taking the reigns','build':'test-build',
              'level':'ContourLidar0123456789ab','container_roles':{Path(menu).stem:'menu'},
              'actions':{'install':{menu:{'bytes':len(raw),'sha256':sha(raw)}}},'retain':{}}
        with patch.dict(os.environ,{'LOCALAPPDATA':str(self.root/'appdata')}):
            install._quick_drive_descriptor(plan,self.mods,self.data)
        descriptor=json.loads((self.root/'appdata'/'CreatorRallyQuickDrive'/'catalogs'/
                               ('contour-'+self.key+'.json')).read_text())
        self.assertEqual(descriptor['stages'][0]['name'],'taking the reigns (Forward)')
        self.assertEqual(descriptor['stages'][0]['id'],'ContourLidar0123456789abFullForward')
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
        world = 'pakchunk99-ContourLidarWorld0123456789ab11223344_9_P'
        painting = 'pakchunk99-ContourPaintLidar0123456789ab_'+str(version)+'_P'
        menu = 'pakchunk99-ContourMenuLidar0123456789ab_'+str(version)+'_P'
        roles = {world:'world',painting:'paint',menu:'menu'}
        payloads = {world:{'/world':b'base'},painting:{'/world':paint,'/foliage':paint},
                    menu:{path:b'custom'+path.encode() for path in self.tables}}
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
            providers.append({'path':path,'source':installed_menu+'.utoc' if installed_menu else 'stock.utoc',
                              'source_mode':'managed_menu' if installed_menu else 'stock',
                              'prior_sha256':sha((b'custom' if installed_menu else b'stock')+path.encode())})
        audit = {'new_stage':True,'stage':self.key,'level':'ContourLidar0123456789ab','game_build':'test-build',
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
