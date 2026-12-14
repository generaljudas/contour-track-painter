"""Storage and real installer transactions in an isolated temporary workspace."""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

fixture=tempfile.TemporaryDirectory(prefix='contour-workflow-test-')
os.environ['CONTOUR_DATA']=fixture.name
from project import APP, read, blank
from painter import DATA, packed
from project_store import get, save
from drafts import create, get as get_draft, restore, listing
from scene import fingerprint

# Other test modules can import painter before this fixture sets the environment.
# Patch every module that retains its own DATA binding to keep tests isolated.
import painter
import drafts
import build_modes
import install_plan
_data_patches = [patch.object(module,'DATA',Path(fixture.name))
                 for module in (painter,drafts,build_modes,install_plan)]
for _data_patch in _data_patches:
    _data_patch.start()
DATA = Path(fixture.name)

def tearDownModule():
    for data_patch in reversed(_data_patches):
        data_patch.stop()
    fixture.cleanup()

class DraftTests(unittest.TestCase):
    def test_permanently_delete_only_selected_recovery_draft(self):
        doc=blank('elatia');first=create(doc,get('elatia')['revision'],'Keep active')
        second=create(doc,first['revision'],'Remove recovery')
        other=create(doc,second['revision'],'Keep recovery')
        drafts.trash('elatia',second['draft']['id']);drafts.trash('elatia',other['draft']['id'])
        before=get('elatia')
        with self.assertRaises((FileNotFoundError,ValueError)):
            drafts.delete_trashed('elatia',first['draft']['id'])
        with self.assertRaises(ValueError):
            drafts.delete_trashed('elatia','../invalid')
        from automation import dispatch
        dispatch('draft.delete_trashed',{'stage':'elatia','id':second['draft']['id']})
        self.assertEqual(get('elatia'),before)
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],doc)
        self.assertNotIn(second['draft']['id'],[row['id'] for row in drafts.trashed('elatia')])
        self.assertIn(other['draft']['id'],[row['id'] for row in drafts.trashed('elatia')])
        with self.assertRaises(FileNotFoundError):drafts.untrash('elatia',second['draft']['id'])
        drafts.untrash('elatia',other['draft']['id'])

    def test_update_named_draft_keeps_previous_version_recoverable(self):
        a=blank('elatia');a['added']=[dict(id='update-1',asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03',x=0,y=0,angle=0,scale=1,radius=1)]
        first=create(a,get('elatia')['revision'],'Trees')
        b=copy.deepcopy(a);b['added'].append(dict(a['added'][0],id='update-2',x=2))
        with patch('workflow.listing',return_value=[{'draft_id':first['draft']['id'],'status':'building'}]):
            with self.assertRaisesRegex(ValueError,'build in progress'):
                drafts.replace(b,first['revision'],first['draft']['id'],first['draft']['revision'])
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],a)
        updated=drafts.replace(b,first['revision'],first['draft']['id'],first['draft']['revision'])
        self.assertEqual(updated['draft']['name'],'Trees')
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],b)
        self.assertEqual(get('elatia')['project'],b)
        archived=next(d for d in drafts.trashed('elatia') if d['id']==updated['recovery_id'])
        self.assertEqual(archived['revision'],first['revision'])
        self.assertEqual(len([d for d in listing('elatia') if d['name']=='Trees']),1)
        with self.assertRaisesRegex(ValueError,'REVISION_CONFLICT'):
            drafts.replace(a,first['revision'],first['draft']['id'],first['revision'])

    def test_overwrite_other_named_draft_uses_current_painting(self):
        a=blank('elatia');first=create(a,get('elatia')['revision'],'Older version')
        b=copy.deepcopy(a);b['added']=[dict(id='other-1',asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03',x=1,y=1,angle=0,scale=1,radius=1)]
        later=create(b,first['revision'],'Current version')
        result=drafts.replace(b,later['revision'],first['draft']['id'],first['draft']['revision'])
        self.assertEqual(result['draft']['name'],'Older version')
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],b)
        self.assertEqual(get('elatia')['project'],b)


    def test_z_delete_and_restore_preserves_current_painting(self):
        doc=blank('elatia');saved=create(doc,get('elatia')['revision'],'Recoverable draft')
        identity=saved['draft']['id'];before=get('elatia')
        drafts.trash('elatia',identity)
        self.assertFalse(any(d['id']==identity for d in listing('elatia')))
        self.assertTrue(any(d['id']==identity for d in drafts.trashed('elatia')))
        self.assertEqual(get('elatia'),before)
        drafts.untrash('elatia',identity)
        self.assertEqual(get_draft('elatia',identity)['project'],doc)
        self.assertFalse(any(d['id']==identity for d in drafts.trashed('elatia')))

    def test_immutable_checkpoint_conflicts_and_recovery(self):
        starting_drafts=len(listing('elatia'))
        a=blank('elatia');a['added']=[dict(id='test-1',asset='/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03',x=0,y=0,angle=0,scale=1,radius=9)]
        first=create(a,get('elatia')['revision'],'Foreground — é draft')
        renamed=drafts.rename('elatia',first['draft']['id'],'Trees by the bend')
        self.assertEqual(renamed['name'],'Trees by the bend')
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],a)
        self.assertEqual(renamed['revision'],first['draft']['revision'])
        with self.assertRaisesRegex(ValueError,'draft name'):
            drafts.rename('elatia',first['draft']['id'],'  ')
        b=copy.deepcopy(a);b['added'].append(dict(a['added'][0],id='test-2',x=1))
        second=save(b,first['revision'])
        self.assertEqual(get_draft('elatia',first['draft']['id'])['project'],a)
        with self.assertRaisesRegex(ValueError,'REVISION_CONFLICT'):create(a,first['revision'],'Stale draft')
        self.assertEqual(get('elatia')['project'],b)
        opened=restore('elatia',first['draft']['id'],second['revision'])
        self.assertEqual(get('elatia')['project'],a)
        self.assertTrue(any(d['id']==opened['recovery']['id'] for d in drafts.trashed('elatia')))
        self.assertEqual(len(listing('elatia')),starting_drafts+1)
        drafts.untrash('elatia',opened['recovery']['id'])
        self.assertEqual(get_draft('elatia',opened['recovery']['id'])['project'],b)

class InstallTests(unittest.TestCase):
    def test_replacement_rollback_and_wrong_approval(self):
        import install_plan as installer
        base=DATA/'transaction';mods=base/'Paks/~mods';mods.mkdir(parents=True)
        builds=DATA/'builds';old=builds/'old';new=builds/'new';old.mkdir(parents=True);new.mkdir()
        prefix='pakchunk99-ContourPaintElatia_';old_stem=prefix+'81_P';new_stem=prefix+'82_P'
        def put(folder,name,data):
            (folder/name).write_bytes(data);return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        outgoing={};incoming={}
        for ext in ('.pak','.utoc','.ucas'):
            name=old_stem+ext;outgoing[name]=put(old,name,('old'+ext).encode());put(mods,name,('old'+ext).encode())
            name=new_stem+ext;incoming[name]=put(new,name,('new'+ext).encode())
        retained={'unrelated.txt':put(mods,'unrelated.txt',b'untouched')}
        receipt=base/'receipt.json';receipt.write_bytes(packed(dict(destination=str(mods),files={n:r['sha256'] for n,r in (outgoing|retained).items()})))
        plan=dict(build='fixture',destination=str(mods),source=str(new),backup=str(old),stage='elatia',
                  representation='native-hism',actions=dict(remove=outgoing,install=incoming),retain=retained,providers=[],packages=[])
        approval=fingerprint(plan)[:16];plan=dict(plan_id=approval,**plan);file=new/'install-plan.json';file.write_bytes(packed(plan))
        class Game:pass
        game=Game();game.build='fixture';game.paks=mods.parent
        with patch.object(installer,'game',return_value=game),patch.object(installer,'validate_root',side_effect=lambda x:x),patch.object(installer,'closed'),patch.object(installer,'RECEIPT',receipt):
            with self.assertRaisesRegex(ValueError,'exact plan ID'):installer.apply(file,'wrong')
            self.assertTrue((mods/(old_stem+'.ucas')).exists())
            installer.apply(file,approval)
            self.assertFalse((mods/(old_stem+'.ucas')).exists());self.assertTrue((mods/(new_stem+'.ucas')).exists())
            installer.restore(file,approval)
        self.assertEqual((mods/(old_stem+'.ucas')).read_bytes(),b'old.ucas')
        self.assertFalse((mods/(new_stem+'.ucas')).exists());self.assertEqual((mods/'unrelated.txt').read_bytes(),b'untouched')
        self.assertEqual(read(receipt)['files'],{n:r['sha256'] for n,r in (outgoing|retained).items()})

if __name__=='__main__':
    try:unittest.main()
    finally:fixture.cleanup()
