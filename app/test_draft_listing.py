"""Draft browsing must scale with summaries, even with a cold survey cache."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import automation
import drafts
import imported_track
import painter
import project
import showcases


class DraftListingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.dict(os.environ, CONTOUR_DATA=str(root)))
        self.enterContext(patch.object(painter, 'DATA', root))
        self.enterContext(patch.object(drafts, 'DATA', root))
        self.enterContext(patch.dict(project.STAGES, clear=True))
        self.addCleanup(project.track.cache_clear)

    def test_manage_tracks_is_reversible_and_preserves_installations(self):
        keys = ['lidar-0123456789ab', 'lidar-123456789abc']
        project.STAGES.update({k: ('Same name',) for k in keys})
        self.enterContext(patch.object(project, 'refresh_stages'))
        self.enterContext(patch('workflow._idle'))
        draft = drafts._checkpoint(dict(stage=keys[0], added=[], removed=[]), 'My road')
        job = 'a'*32
        source = str(painter.DATA/'builds'/(keys[0]+'-'+job))
        row = dict(title='Installed title', state='installed', source=source)
        self.enterContext(patch('stage_management.registry', return_value={'stages':{keys[0]: row}}))
        painter.write_atomic(painter.DATA/'workflows'/(job+'.json'), painter.packed(
            dict(id=job, stage=keys[0], status='installed', folder=source, plan=dict(stage=keys[0]),
                 draft_id=draft['id'], revision=draft['revision'])))
        browse = lambda: automation.dispatch('stage.browse', dict(manage=True))
        self.assertEqual(browse()[0]['installation']['draft'], draft['id'])
        self.assertFalse(browse()[1]['installation']['installed'])
        with patch('stage_protection.policies', return_value={keys[1]: dict(editor_stage=keys[1])}):
            with self.assertRaises(ValueError):
                automation.dispatch('stage.archive', dict(stages=keys, deleted=True))
        self.assertFalse(any(r['deleted'] for r in browse()))
        automation.dispatch('stage.archive', dict(stages=keys, deleted=True))
        self.assertEqual(automation.dispatch('stage.browse'), [])
        self.assertEqual(automation.dispatch('draft.browse'), [])
        self.assertTrue(all(r['deleted'] for r in browse()))
        self.assertTrue(drafts.path(keys[0], draft['id']).exists())
        self.assertEqual(row['state'], 'installed')
        automation.dispatch('stage.archive', dict(stages=[keys[0]], deleted=False))
        self.assertEqual(automation.dispatch('stage.browse')[0]['id'], keys[0])
        self.assertEqual(automation.dispatch('draft.browse', dict(include_official=True))[0]['installation']['draft'], draft['id'])
        for invalid in (['../test'], [keys[0], keys[0]], [], [keys[1]]):
            with self.assertRaises(ValueError):
                automation.dispatch('stage.archive', dict(stages=invalid, deleted=True))

    def test_start_screen_uses_registry_even_when_painting_or_survey_cannot_open(self):
        project.STAGES.update({'saved': ('Hills',), 'new': ('Valley',)})
        project.STAGES[showcases.RETIRED_REVERSE_KEY] = ('Retired',)
        for row in showcases.catalog():
            project.STAGES[row['key']] = ('Official',)
        painting = painter.project_path('saved')
        painting.parent.mkdir()
        painting.write_bytes(b'invalid')
        with (patch.object(automation, 'track', side_effect=AssertionError('loaded survey')),
              patch.object(automation, 'get', side_effect=AssertionError('loaded painting')),
              patch.object(automation, 'catalog', side_effect=AssertionError('loaded assets'))):
            self.assertEqual(automation.dispatch('stage.browse'), [
                dict(id='saved', name='Hills', modified=painting.stat().st_mtime),
                dict(id='new', name='Valley', modified=None),
            ])
        self.assertFalse(painter.project_path('new').exists())

    def test_browse_reads_a_bounded_prefix_and_skips_hidden_and_deleted_drafts(self):
        key = 'lidar-0123456789ab'
        hidden = [showcases.RETIRED_REVERSE_KEY, *(r['key'] for r in showcases.catalog())]
        for stage in [key, *hidden]:
            folder = imported_track.root() / stage
            folder.mkdir(parents=True)
            metadata = dict(format='contour-lidar-stage/1', key=stage, level='ContourLidar'+stage[6:],
                            name='Forest', mode='full', source={})
            (folder/'stage.json').write_bytes(painter.packed(metadata))
            (folder/'road.json').touch()
        doc = dict(stage=key, added=[{'id': str(i)} for i in range(5000)], removed=[])
        imported_track.refresh(project.STAGES)
        contents = {}
        def capture(path, payload):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            contents[path] = payload

        with patch.object(drafts, 'write_atomic', capture):
            first = drafts._checkpoint(doc, 'Older')
            latest = drafts._checkpoint(doc, 'Bend ,"project":{ 🌲')
        old = drafts.path(key, first['id'])
        deleted = old.parent/'.trash'/old.name
        deleted.parent.mkdir()
        old.rename(deleted)
        contents[deleted] = contents.pop(old)
        for stage in hidden:
            folder = drafts.folder(stage)
            folder.mkdir(parents=True)
            (folder/'invalid.json').write_bytes(b'inaccessible')

        class BoundedReader(io.BytesIO):
            def read(self, size=-1):
                if size < 0 or self.tell() + size > 4096:
                    raise AssertionError('Listing read the painting body')
                return super().read(size)

        opened = []
        original = Path.open
        def guard(path, *args, **kwargs):
            if path in contents:
                opened.append(path)
                return BoundedReader(contents[path])
            return original(path, *args, **kwargs)

        # Discover projects created since startup, without warming the route cache.
        project.STAGES.clear()
        with (patch.object(Path, 'open', guard),
              patch.object(project, 'Track', side_effect=AssertionError('Loaded survey'))):
            self.assertEqual(automation.dispatch('draft.browse'), [dict(latest, route='Forest')])
            self.assertEqual(opened, [drafts.path(key, latest['id'])])
            self.assertEqual(drafts.listing(key), [latest])
            self.assertEqual(drafts.trashed(key), [first])

    def test_recovery_listing_during_registry_refresh(self):
        key = imported_track.create_sample()['stage']
        missing = 'lidar-111111111111'
        project.STAGES[missing] = ('Missing',)
        read = Path.read_bytes
        calls = []

        def concurrent_read(path):
            if path.name == 'stage.json':
                calls.append(drafts.trashed(key))
            return read(path)

        with patch.object(Path, 'read_bytes', concurrent_read):
            self.assertEqual(drafts.browse(), [])
        self.assertEqual(calls, [[]])
        self.assertNotIn(missing, project.STAGES)

    def test_protected_cards_use_reserved_ids_and_read_the_registry_once(self):
        current, *other = showcases.catalog()
        official = [current['key'], *(row['key'] for row in other)]
        copy = 'lidar-0123456789ab'
        stages = [*official, showcases.RETIRED_REVERSE_KEY, copy]
        for key in stages:
            project.STAGES[key] = ('Forest',)
            drafts._checkpoint(dict(stage=key, added=[], removed=[]), 'Painting')
        installed = {'stages': {current['key']: {'state': 'installed'}}}
        with (patch.object(project, 'refresh_stages'),
              patch.object(project, 'Track', side_effect=AssertionError('Loaded survey')),
              patch('stage_management.registry', return_value=installed) as registry):
            self.assertEqual([r['stage'] for r in drafts.browse()], [copy])
            registry.assert_not_called()
            rows = automation.dispatch('draft.browse', {'include_official': True})
            registry.assert_called_once_with()
            self.assertEqual([r['stage'] for r in rows], [*official, copy])
            self.assertTrue(rows[0]['official'])
            self.assertEqual(rows[0]['showcase'], current['id'])
            self.assertTrue(rows[0]['installed'])
            self.assertTrue(all(row['official'] and not row['installed'] for row in rows[1:-1]))
            self.assertNotIn('official', rows[-1])
            registry.side_effect = OSError('Registry unavailable')
            self.assertIsNone(drafts.browse(include_official=True)[0]['installed'])

    def test_existing_formats_sort_limit_and_bad_headers(self):
        stage = 'lidar-123456789abc'
        project.STAGES[stage] = ('Forest',)
        folder = drafts.folder(stage)
        folder.mkdir(parents=True)
        old = dict(id='a', created_at='2020', name='Old')
        new = dict(id='b', created_at='2021', name='New', extra=True)
        (folder/'a.json').write_text(json.dumps(dict(old, project={}), indent=2))
        (folder/'b.json').write_bytes(painter.packed(dict(project={}, **new)))
        self.assertEqual(drafts.listing(stage), [new, old])
        self.assertEqual(drafts.listing(stage, 1), [new])
        (folder/'a.json').write_bytes(b'{"bad":,"project":{}}')
        with self.assertRaises(json.JSONDecodeError):
            drafts.listing(stage)

    def test_delete_and_recover_draft_with_unsupported_background(self):
        key = imported_track.create_sample()['stage']
        doc = project.blank(key)
        current = drafts.create(doc, drafts.fingerprint(doc), 'Keep')['draft']
        legacy = dict(doc, far_away=dict(preset='elatia_360', variation=4, lighting='soft'))
        row = drafts._checkpoint(legacy, 'Older background')
        params = dict(stage=key, id=row['id'])
        file = drafts.path(key, row['id'])
        original = file.read_bytes()
        with self.assertRaisesRegex(ValueError, 'background only needs its preset'):
            automation.dispatch('draft.get', params)
        self.assertEqual(automation.dispatch('draft.trash', params), row)
        self.assertEqual(drafts.listing(key), [current])
        self.assertEqual(drafts.trashed(key), [row])
        self.assertEqual(automation.dispatch('draft.untrash', params), row)
        self.assertEqual(file.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, 'background only needs its preset'):
            drafts.restore(key, row['id'], current['revision'])
        self.assertEqual(drafts.current(key), doc)

    def test_draft_moves_reject_mismatched_identity_stage_or_revision(self):
        key = 'lidar-123456789abc'
        project.STAGES[key] = ('Forest',)
        doc = dict(stage=key, added=[], removed=[])
        row = drafts._checkpoint(doc, 'Draft')
        file = drafts.path(key, row['id'])
        deleted = file.parent/'.trash'/file.name
        deleted.parent.mkdir()
        other = dict(doc, stage='lidar-111111111111')
        entry = dict(row, project=doc)
        for move, source, target in [(drafts.trash, file, deleted), (drafts.untrash, deleted, file)]:
            for bad in [dict(entry, id='0'*32), dict(entry, stage=other['stage']),
                        dict(entry, project=other, revision=drafts.fingerprint(other)),
                        dict(entry, revision='0'*64)]:
                source.write_bytes(painter.packed(bad))
                with self.assertRaisesRegex(ValueError, 'integrity'):
                    move(key, row['id'])
                self.assertTrue(source.exists())
                self.assertFalse(target.exists())
            source.unlink()

    def test_listing_never_substitutes_for_validation_or_revision_checks(self):
        key = imported_track.create_sample()['stage']
        doc = project.blank(key)
        first = drafts.create(doc, drafts.fingerprint(doc), 'Before')['draft']
        changed = dict(doc, road_texture_width_m=4)
        saved = drafts.replace(changed, first['revision'], first['id'], first['revision'])
        self.assertEqual(drafts.trashed(key)[0]['revision'], first['revision'])
        self.assertEqual(drafts.listing(key), [saved['draft']])
        with self.assertRaisesRegex(ValueError, 'REVISION_CONFLICT'):
            drafts.replace(doc, saved['revision'], first['id'], first['revision'])
        renamed = drafts.rename(key, first['id'], 'After')
        self.assertEqual(drafts.browse()[0]['name'], 'After')
        drafts.trash(key, first['id'])
        self.assertEqual(drafts.browse(), [])
        drafts.untrash(key, first['id'])
        self.assertEqual(drafts.listing(key), [renamed])
        file = drafts.path(key, first['id'])
        file.write_bytes(painter.packed(dict(renamed, project=doc)))
        self.assertEqual(drafts.listing(key), [renamed])
        with self.assertRaisesRegex(ValueError, 'integrity'):
            drafts.restore(key, first['id'], saved['revision'])
        self.assertEqual(drafts.current(key), changed)
