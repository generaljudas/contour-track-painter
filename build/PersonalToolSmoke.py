"""Use two bundled surveys and a synthetic asset. Never load a real game or workspace."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def run(folder):
    for key in list(os.environ):
        if key.startswith(('ACR_', 'CONTOUR_')):
            del os.environ[key]
    os.environ.update(LOCALAPPDATA=str(folder/'profile'), CONTOUR_DATA=str(folder/'work'),
                      CONTOUR_GAME_ROOT=str(folder/'no-game'))
    sys.path.insert(0, str(ROOT/'app'))
    import project
    import imported_track
    import drafts
    from project_store import current
    from scene import fingerprint

    asset = dict(path='/Fixture/Tree', group='Trees', name='Tree', source='TestTree')
    with patch.object(project, 'catalog', return_value={asset['path']: asset}):
        for name in ('hafren-ridge', 'north-wales-run'):
            stage = imported_track.create_starter(name)['stage']
            track = project.track(stage)
            (folder/'survey.json').write_text(json.dumps(track.info), encoding='utf-8')
            (folder/'ground.bin').write_bytes(track.geometry)
            result = subprocess.check_output(['node', 'build/PersonalToolSmoke.mjs', str(folder)], cwd=ROOT)
            rows = json.loads(result)
            doc = current(stage)
            expected = fingerprint(doc)
            doc['added'].extend(rows)
            receipt = drafts.create(doc, expected, 'Personal tool test')
            reopened = drafts.get(stage, receipt['draft']['id'])['project']
            if not rows or reopened != doc or current(stage) != doc:
                raise AssertionError('Personal placements failed draft round trip')
            scene = project.scene_export(reopened)
            if not {p['id'] for p in rows}.issubset({p['id'] for p in scene['instances']}):
                raise AssertionError('Scene export lost placements')
            print(name, len(rows), 'placements saved, reopened and fitted to the survey')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='contour-tool-') as directory:
        run(Path(directory))
