"""Open the checked collection without using an installation or an earlier cook."""
import gzip
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
import uuid

ROOT = Path(__file__).parent / 'sample-data' / 'showcases'
DENSE = dict(density='dense', tape=True, officials=True)
RETIRED_REVERSE_KEY = 'lidar-2c4a17187f5a'


def retired_survey(track):
    source = getattr(track, 'metadata', {}).get('source', {})
    return (isinstance(source, dict) and source.get('showcase') == 'north-wales-reverse'
            and track.hash == '40d82969f6d09ea162dac78321167059bac938403e1631d938f77045375ddaa4')


@lru_cache(1)
def catalog():
    return json.loads((ROOT / 'catalog.json').read_bytes())


def installation_status():
    """An unavailable local registry leaves installation status unknown."""
    from stage_management import registry
    try:
        stages = registry()['stages']
        return {key: row.get('state') == 'installed' for key, row in stages.items()}
    except (OSError, ValueError, KeyError, AttributeError):
        return None


def refresh_official_road(track):
    """Read the new road for a known locked edition without overwriting saved surveys."""
    source = track.metadata.get('source')
    if not isinstance(source, dict) or not source.get('showcase'):
        return
    for row in catalog():
        if (track.key == row['key'] and source['showcase'] == row['id']
                and track.hash == row.get('previous', {}).get('road_sha256')):
            from project import fingerprint
            road = _read(row['survey'])['road']
            if fingerprint(road) != row['road_sha256']:
                raise ValueError('Mismatched showcase road.')
            track.road, track.hash = road, row['road_sha256']
            return


def identify(track):
    """Route-specific writers are allowed only for a known, unmodified survey."""
    source = getattr(track, 'metadata', {}).get('source', {})
    key = source.get('showcase') if isinstance(source, dict) else None
    if not key:
        return None
    for row in catalog():
        if row['id'] == key and row['road_sha256'] == track.hash:
            return row
        prior = row.get('previous', {})
        if (row['id'] == key and track.hash == prior.get('road_sha256')
                and track.key != row['key']):
            edition = prior['interim'] if source.get('showcase_edition') == prior['interim']['scene_sha256'] else prior
            return dict(row, previous=edition, authored=prior['authored'], road_sha256=track.hash,
                        survey=prior['survey'], distance_km=edition['distance_km'])
    # The retired showcase's saved surveys can still be opened from existing drafts.
    if retired_survey(track):
        return None
    raise ValueError('This showcase survey has changed. Open a fresh copy from New Track.')


def _read(spec):
    name = spec['file']
    size = spec['bytes']
    if Path(name).name != name or not 0 < size <= 256 * 1024**2:
        raise ValueError('Invalid showcase index.')
    raw = (b''.join((ROOT / (name+'.'+str(i))).read_bytes() for i in range(spec['parts']))
           if 'parts' in spec else (ROOT / name).read_bytes())
    if hashlib.sha256(raw).hexdigest() != spec['sha256']:
        raise ValueError('Damaged showcase file. Extract the complete Contour package again.')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
        data = stream.read(size + 1)
    if len(data) != size:
        raise ValueError('Unexpected showcase size.')
    return json.loads(data)


@lru_cache(3)
def layout(identity):
    row, = (r for r in catalog() if r['id'] == identity)
    return _read(row['layout'])


def placements(row, recipe):
    # Forward and Reverse share a base painting. The Forward artist
    # removed, moved and added props. Retain the original brush order and IDs.
    base = _read(row['placements'])
    omitted = set(recipe.get('omit', []))
    changes = dict(recipe.get('overrides', []))
    replaced = {p[0] for p in changes.values()}
    keep = (p for p in base if p[0] not in omitted and p[0] not in replaced)
    for index in range(row['authored']):
        values = changes[index] if index in changes else next(keep, None)
        if not values:
            raise ValueError('Incomplete showcase painting.')
        ident, asset, x, y, scale, angle, radius = values
        yield dict(id=ident, asset=asset, x=x, y=y, scale=scale, angle=angle, radius=radius)
    if next(keep, None) is not None:
        raise ValueError('Unexpected extra showcase placements.')


def scene_hash(added):
    h = hashlib.sha256()
    for p in added:
        values = [p['id'], p['asset'], *(float(p[k]) for k in ('x', 'y', 'scale', 'angle', 'radius'))]
        h.update(json.dumps(values, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode())
    return h.hexdigest()


def curated(row, doc):
    return (row and doc.get('stage_dressing') == DENSE and len(doc['added']) == row['authored']
            and not doc['removed'] and scene_hash(doc['added']) == row['scene_sha256'])


def layout_edits(row, placed, recipe=None):
    """A removal or spinning a round plant creates no new exclusion zones.

    Called for an editable Dense copy only. Keep the official identity check
    strict, including every rotation, order and photo. Both planners model
    foliage as discs. Props such as the rally gantry have directional parts.
    """
    changed = {item['id']: item for item in placed}
    for old in placements(row, layout(row['id']) if recipe is None else recipe):
        current = changed.get(old['id'])
        if current is None:
            continue
        if (current == old or ('/Foliage/' in old['asset']
                              and all(current.get(k) == old[k] for k in ('asset', 'x', 'y', 'scale', 'radius')))):
            del changed[old['id']]
    return list(changed.values())


def previous_copy(row, track):
    return (row.get('previous') is not None and track.key != row['key']
            and track.metadata['source'].get('showcase_edition') != row['scene_sha256'])


def edition_layout(row, track):
    """Keep older editable copies on the layout on which they were painted."""
    if previous_copy(row, track):
        return _read(row['previous']['layout'])
    return layout(row['id'])


def _photo(row):
    from loading_photo import import_photo
    if 'photo' not in row:
        return None
    photo = ROOT / (row['photo']+'.png')
    if not photo.exists() or hashlib.sha256(photo.read_bytes()).hexdigest() != row['photo_sha256']:
        raise ValueError('The matching loading photo is missing or changed. Restore the full showcase collection.')
    return import_photo(photo)


def official(row, doc, *, previous=False):
    edition = row['previous'] if previous else row
    if len(doc['added']) != edition.get('authored', row['authored']):
        return False
    digest = scene_hash(doc['added'])
    if previous and 'interim' in edition and digest == edition['interim']['scene_sha256']:
        edition = edition['interim']
    recipe = _read(edition['layout']) if previous else layout(row['id'])
    return (doc.get('far_away') == recipe['background']
            and doc.get('road_texture_width_m') == recipe['width']
            and doc.get('loading_photo') == _photo(row)
            and doc.get('pace_note_edits') == recipe.get('pace_note_edits')
            and doc.get('stage_dressing') == (None if row.get('practice') else DENSE)
            and not doc.get('test_window')
            and not doc['removed']
            and digest == edition['scene_sha256'])


def open_project(identity, *, editable):
    """Create a draft once. Never assign the official identity to an edited copy."""
    from imported_track import _store, root
    import drafts
    import project
    import project_store
    from stage_management import registry

    row = next((r for r in catalog() if r['id'] == identity), None)
    if row is None or type(editable) is not bool:
        raise ValueError('Choose a showcase and how to open it.')
    key = 'lidar-' + uuid.uuid4().hex[:12] if editable else row['key']
    exists = (root()/key).exists()
    upgrade = None
    if exists:
        if not editable and identify(project.track(key)) == row:
            current = project_store.get(key)
            saved = next((item for item in drafts.listing(key) if item['revision'] == current['revision']), None)
            if official(row, current['project']):
                if saved:
                    return dict(stage=key, draft=saved)
                upgrade = current, None
            elif row.get('previous') and official(row, current['project'], previous=True):
                upgrade = current, saved
        if upgrade is None:
            raise ValueError('A different project already uses this identity. Open an editable copy instead.')
    elif registry()['stages'].get(key, {}).get('state') == 'installed':
        raise ValueError('This showcase belongs to another workspace. Open it there or make an editable copy.')
    recipe = layout(identity)
    frame = _photo(row)
    added = list(placements(row, recipe))
    if scene_hash(added) != row['scene_sha256']:
        raise ValueError('Showcase placement order or transforms changed.')
    title = row['title'] + (' - Copy' if editable else '')
    if not exists:
        survey = _read(row['survey'])
        if project.fingerprint(survey['road']) != row['road_sha256']:
            raise ValueError('Mismatched showcase road.')
        survey['sample']['id'] = key
        survey['source'].update(showcase=identity, showcase_edition=row['scene_sha256'])
        _store(key, title + (' (Reverse)' if row['reverse'] else ''), 'full',
               dict(sample=survey['sample'], road=survey['road'], source_metadata=survey['source']))
    doc = project.blank(key)
    before = upgrade[0]['revision'] if upgrade else project.fingerprint(doc)
    doc.update(added=added, removed=recipe['removed'], far_away=recipe['background'],
               road_texture_width_m=recipe['width'])
    if frame:
        doc['loading_photo'] = frame
    if 'pace_note_edits' in recipe:
        doc['pace_note_edits'] = recipe['pace_note_edits']
    if row.get('practice'):
        doc.pop('stage_dressing', None)
    else:
        doc['stage_dressing'] = DENSE.copy()
    saved = upgrade[1] if upgrade else None
    result = (drafts.replace(doc, before, saved['id'], saved['revision']) if saved
              else drafts.create(doc, before, title))
    return dict(stage=key, draft=result['draft'])
