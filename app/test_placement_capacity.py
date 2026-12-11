"""Large paintings retain validation, revision and collaboration behavior."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import collaboration
import painter
import project
import project_store


class PlacementCapacityTests(unittest.TestCase):
    def test_more_than_100000_placements_save_reload_and_blend(self):
        stage = 'elatia'
        route = SimpleNamespace(key=stage, revision='revision', instances={}, info={})
        asset = '/Game/Test/SM_Grass'
        doc = dict(format='elatia-painter/1', stage=stage, revision=route.revision,
                   added=[dict(id=f'p{i}', asset=asset, x=0, y=1, angle=0, scale=1, radius=1)
                          for i in range(100001)], removed=[])
        with tempfile.TemporaryDirectory(prefix='contour-large-painting-') as directory, \
             patch.object(painter, 'DATA', Path(directory)), \
             patch.dict(painter.STAGES, {stage: ('test',)}), \
             patch.object(project, 'track', return_value=route), \
             patch.object(project, 'catalog', return_value={asset: {}}), \
             patch.object(collaboration, 'recover_pending'):
            initial = project_store.get(stage)
            saved = project_store.save(doc, initial['revision'])
            reopened = project_store.get(stage)
            self.assertEqual(len(reopened['project']['added']), 100001)
            self.assertEqual(reopened['revision'], saved['revision'])
            with self.assertRaisesRegex(ValueError, 'REVISION_CONFLICT'):
                project_store.save(doc, initial['revision'])
            base = dict(doc, added=[])
            incoming = dict(doc, added=[dict(doc['added'][-1], id='new')])
            combined = collaboration.merge(base, reopened['project'], incoming)
            self.assertEqual(len(combined['project']['added']), 100002)
            self.assertEqual(combined['summary']['added'], 1)
            # The existing duplicate-ID safety check remains active above the old limit.
            invalid = dict(doc, added=doc['added'] + [doc['added'][0]])
            with self.assertRaisesRegex(ValueError, 'duplicate placement'):
                project.validate(invalid)
            with self.assertRaisesRegex(ValueError, 'duplicate placement IDs'):
                collaboration._project(invalid)


if __name__ == '__main__':
    unittest.main()
