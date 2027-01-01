"""Workspace isolation, restart, versioning and deletion without any game files."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import drafts
import painter
import project
from automation import dispatch


class WizardMemory(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        for module in (drafts, painter):
            self.enterContext(patch.object(module, 'DATA', self.data))
        self.enterContext(patch.dict(project.STAGES, {'road-a': (), 'road-b': ()}))

    def sketch(self, **args):
        entry = dispatch('sketch.save', dict(name='Same name', sketch=json.dumps(
            dict(format='contour-sketch/1', path=[[0, 0], [200, 0]])), **args))
        return dict(sketch=entry['id'], revision=entry['revision'])

    def read(self, scope):
        return dispatch('wizard.memory.get', dict(scope=scope))

    def save(self, scope, value, expected=''):
        return dispatch('wizard.memory.save', dict(scope=scope, expected=expected,
                        records=[dict(preference=value)] if value else []))

    def test_same_name_rename_revision_and_clear(self):
        a, b = self.sketch(), self.sketch()
        first = self.save(a, 'flowing')
        second = self.save(b, 'tight')
        self.assertEqual(self.read(a), first)
        self.assertEqual(self.read(b), second)
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.save(a, 'wrong')
        newer = self.sketch(id=a['sketch'], expected_revision=a['revision'], style='desert')
        with self.assertRaisesRegex(ValueError, 'changed'):
            self.read(a)
        self.assertFalse(self.read(newer)['records'])
        current = self.save(newer, 'open')
        self.save(newer, None, current['version'])
        self.assertFalse(self.read(newer)['records'])
        self.assertEqual(self.read(b), second)

    def test_stage_and_sibling_drafts(self):
        stage = dict(stage='road-a')
        a, b = [dict(stage='road-a', draft=i*32) for i in 'ab']
        for scope in (a, b):
            path = drafts.path(scope['stage'], scope['draft'])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}')
        self.save(stage, 'stage')
        self.save(a, 'forest')
        self.save(b, 'desert')
        for scope, text in [(a, 'forest'), (b, 'desert'), (a, 'forest'), (stage, 'stage')]:
            self.assertEqual(self.read(scope)['records'][0]['preference'], text)
        self.assertFalse(self.read(dict(stage='road-b'))['records'])
        with self.assertRaises(ValueError):
            self.read(dict(stage='road-b', draft=a['draft']))

    def test_corner_measurements_allow_revisions_but_no_programs(self):
        scope = self.sketch()
        corner = dict(number=4, goal=dict(percent=9, camber=0), dimension='percent',
                      before=115, after=125, peak=484, bankBefore=1.6,
                      widthBefore=7, widthAfter=7, heightAfter=15.4)
        record = dict(request='Just a lift there', corner=corner)
        saved = dispatch('wizard.memory.save', dict(scope=scope, expected='', records=[record]))
        self.assertEqual(self.read(scope)['records'], [record])
        for change in [dict(number=-1), dict(dimension='actions'), dict(after='125'),
                       dict(goal=dict(percent=9, op='roadEdit')), dict(goal=dict(percent=True))]:
            invalid = dict(record, corner={**corner, **change})
            with self.assertRaisesRegex(ValueError, 'corner'):
                dispatch('wizard.memory.save', dict(scope=scope, expected=saved['version'],
                                                   records=[invalid]))
        self.assertEqual(self.read(scope), saved)

    def test_invalid_scope_size_and_file_swap(self):
        for scope in [dict(stage='../bad'), dict(stage='road-a', draft='../bad'),
                      dict(sketch='../bad', revision=''), dict(stage='road-a', path='user')]:
            with self.assertRaises(ValueError):
                self.save(scope, 'ignored')
        a, b = self.sketch(), self.sketch()
        with self.assertRaises(ValueError):
            self.save(a, 'X'*50000)
        self.save(a, 'secret')
        folder = self.data/'wizard-memory'
        (folder/('sketch-'+b['sketch']+'.json')).write_bytes((folder/('sketch-'+a['sketch']+'.json')).read_bytes())
        self.assertFalse(self.read(b)['records'])

    def test_many_preferences_do_not_use_edit_slots(self):
        scope = self.sketch()
        records = [dict(request=str(n)) for n in range(24)]
        records.extend(dict(preference=f'Turn {n} should flow') for n in range(1, 101))
        dispatch('wizard.memory.save', dict(scope=scope, expected='', records=records))
        self.assertEqual(self.read(scope)['records'], records)
