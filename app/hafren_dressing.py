"""Known stock-prop poses for the surveyed Hafren showcase."""
from functools import lru_cache
import json
from pathlib import Path


@lru_cache(1)
def _layout():
    return json.loads((Path(__file__).parent / 'sample-data' / 'hafren-rally-dressing.json').read_bytes())


@lru_cache(4)
def _survey_poses(track):
    from collaboration import fingerprint
    layout = _layout()
    return layout['poses'] if fingerprint(track.road) == layout['road_sha256'] else {}


def poses(track):
    from showcases import identify, edition_layout
    row = identify(track)
    if row:
        return {pose['placement']['id']: pose for pose in edition_layout(row, track).get('events', {}).values()}
    return _survey_poses(track) if track.key == 'lidar-78cf56c6ab53' else {}
