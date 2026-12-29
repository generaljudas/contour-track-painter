"""Optional terrain-aware landmark pass for a fresh Autofill, before manual save."""
from collections import Counter
from hashlib import sha256
from itertools import chain
import json
import math

import numpy as np
from scipy.spatial import cKDTree

from habitat import smooth, noise
import landmark_assets as assets
import power_lines
from power_layout import palettes
from landmark_layout import Box, compose
from landmark_sites import Survey


MODES = {'quiet': (1180.,410.),'varied': (545.,205.),'fields': (790.,310.)}
TYPES = {False: ('field','farm','hay','solar','house'), True: ('field','timber','hay','cabin','house')}


def options(spec, forest):
    if spec is None:
        return None
    if not isinstance(spec,dict) or spec.keys()-{'mode','seed','families'}:
        raise ValueError('Expected landmark mode, seed and optional families.')
    mode = spec.get('mode','quiet')
    seed = spec.get('seed',0)
    if not isinstance(mode,str) or mode not in MODES or type(seed)!=int or not 0<=seed<=4294967295:
        raise ValueError('Use quiet, varied or fields and a whole seed from 0 to 4294967295.')
    choices = ('field',) if mode=='fields' else TYPES[forest]
    kinds = spec.get('families',list(choices))
    if mode!='fields':
        choices += ('power',)  # Opt in. Existing seed-only requests keep the original families.
    if (not isinstance(kinds,list) or not kinds or not all(isinstance(k,str) and k in choices for k in kinds)
            or len(set(kinds))!=len(kinds)):
        raise ValueError('Choose distinct landmark families for this landscape from '+', '.join(choices)+'.')
    return dict(mode=mode,seed=seed,families=[k for k in choices if k in kinds])


def manual_inputs(rows):
    """Only the dimensions required to protect painted objects cross the worker boundary."""
    if not isinstance(rows,(list,tuple)):
        raise ValueError('Pass a list of hand-placed scenery for landmark clearance.')
    checked = []
    for p in rows:
        if (not isinstance(p,dict) or not isinstance(p.get('asset'),str) or not p['asset']
                or not all(type(p.get(k)) in (int,float) and lo<=p[k]<=hi
                           for k,lo,hi in (('x',-1e5,1e5),('y',-1e5,1e5),('scale',.05,10),('radius',.1,120)))):
            raise ValueError('Each protected item needs its asset, coordinates, scale and radius.')
        checked.append({k:p[k] for k in ('asset','x','y','scale','radius')})
    return checked


def supported(forest, library):
    grass = (assets.WILD if forest else assets.FIELD_GRASS) in library
    return {'field': grass,
            'power':bool(palettes(forest,library)),
            'hay': grass and (assets.HAY if forest else assets.BALE) in library,
            'farm': bool(library.intersection(assets.YARDS)),
            'solar': assets.PANEL in library,
            'timber': bool(library.intersection(assets.LOGS)),
            'cabin': bool(library.intersection({assets.CABIN,assets.HUT})),
            'house': (assets.HOUSE if forest else assets.RESIDENCE) in library}


def ranked(sites, kind, forest):
    """Score independent candidates, favoring deep fields, accessible shelves and gentle sites."""
    if not sites:
        return []
    offset = np.array([s.offset for s in sites])
    grade = np.array([s.grade for s in sites])
    depth = np.array([s.depth for s in sites])
    if kind in ('field','hay'):
        good = (grade<(.23 if kind=='field' else .14)) & (offset<62.)
        if kind=='hay':
            good &= (depth>=17.) & (offset>13.)
        score = (.18-grade)*3.+np.minimum(depth,54.)/28.-abs(offset-.62*depth)/14.
    elif kind=='power':
        good = (grade<.28) & (offset>=11.) & (offset<=35.)
        score = -.85*grade-abs(offset-(16. if forest else 19.))/16.
    else:
        limit = dict(timber=.16,cabin=.125,farm=.13,solar=.15,house=.055)[kind]
        minimum = dict(timber=9.,cabin=10.,farm=9.,solar=10.,house=21. if forest else 32.)[kind]
        good = (grade<limit)&(offset>=minimum)&(offset<= (68. if kind=='house' else 42.))
        score = -grade*(1.95/limit)-abs(offset-np.minimum(.64*depth,26.))/25.
    ids = np.flatnonzero(good)
    # Do not always exhaust the flattest station first.
    # Per-site priorities stay stable if an unrelated candidate or family is absent.
    shift = ('house','cabin','farm','solar','field','hay','timber','power').index(kind)*7
    draw = np.fromiter(((sites[j].key>>shift)&0xffff for j in ids),float,len(ids))
    weight = score[ids]+(draw/65535.-.5)*1.52
    return [sites[j] for j in ids[np.argsort(weight,kind='stable')[::-1]]]


def models_near(groups, site):
    """Avoid a recognisable building twice on the same bend or a short drive apart."""
    return {p['asset'] for group in groups
            if (abs(group.site.station-site.station)<1800. or
                np.linalg.norm(group.site.xy-site.xy)<400.)
            for p in group.pieces if p['asset'] in assets.BUILDINGS}


def plan(survey, settings, forest, library, progress, kept=()):
    """Choose a sparse mixture, with no minimum quota on unsuitable routes."""
    interval,gap = MODES[settings['mode']]
    rng = np.random.default_rng(survey.key ^ 0xAC710)
    number = max(1,min(48,int(survey.length/interval+rng.random())))
    choices = supported(forest,library)
    kinds = [k for k in settings['families'] if choices[k]]
    rejected = Counter()
    groups = list(kept)
    sites = survey.sites() if kinds else []
    pools = {k:ranked(sites,k,forest)[::-1] for k in kinds}
    taken = [(g.site,g.extent()) for g in groups]
    attempts = Counter()
    counts = Counter(g.kind for g in groups)
    limits = {'house':math.ceil(survey.length/6000), 'solar':math.ceil(survey.length/3900),
              'power':math.ceil(survey.length/(3000 if len(kinds)>1 else 1450))}
    weights = {'house':.42,'field':2.7,'hay':.98,'farm':1.42,'cabin':1.23,'timber':1.68,'solar':.76,'power':1.08}
    caps = {k:min(len(pools[k]),max(32,min(210,number*11))) for k in kinds}
    active = [k for k in kinds if caps[k] and counts[k]<limits.get(k,49)]
    while active and len(groups)<number:
        scores = np.array([weights[k]/(1.+.48*counts[k]) for k in active])
        kind = active[rng.choice(len(active),p=scores/scores.sum())]
        progress(f'Checking {kind} sites · {len(groups)} landmarks fitted.')
        # Give other families a turn when a bank is not suitable.
        for _ in range(12):
            if not pools[kind] or attempts[kind]>=caps[kind]:
                active.remove(kind)
                break
            site = pools[kind].pop()
            if any(abs(s.station-site.station)<gap or
                   np.linalg.norm(s.xy-site.xy)<reach+102. for s,reach in taken):
                rejected['spacing'] += 1
                continue
            attempts[kind] += 1
            allowed = library
            if kind in ('house','cabin','farm'):
                allowed = library-models_near(groups,site)
            group = compose(survey,site,kind,allowed,forest)
            if not group:
                rejected[kind] += 1
                continue
            reach = group.extent()
            # Long lines can reach beyond an ordinary site's reservation. Check
            # the actual span before clearing anything around an existing site.
            if group.line is not None and any(
                    np.linalg.norm(s.xy-site.xy)<other+reach+3. for s,other in taken):
                rejected['spacing'] += 1
                continue
            groups.append(group)
            taken.append((site,reach))
            counts[kind] += 1
            if counts[kind]>=limits.get(kind,49):
                active.remove(kind)
            break
    groups.sort(key=lambda g:g.site.station)
    return groups,dict(candidates=len(sites),attempts=dict(attempts),skipped=dict(rejected),
                       families=dict(counts),unavailable=[k for k in settings['families'] if not choices[k]])


def thin(group, q, paths, scale):
    """Only remove freshly generated growth. Keep a broken, tapering edge."""
    reach = np.array([assets.radius(path) for path in paths])*scale
    hard = group.distance(q)-reach
    remove = hard<.20
    woody = np.array(['/Trees/' in p or 'Willow' in p or 'Bush' in p or 'Shrub' in p or
                      '/Rocks/' in p or 'Outcrop' in p for p in paths])
    near = hard
    if group.access:
        mouth = group.access.query(q)[0]-reach-.65
        near = np.minimum(hard,mouth)
        # Keep a glimpse from the road through waist-high dry grass.
        tall = np.array([p==assets.FIELD_GRASS or 'HighGrass' in p for p in paths])
        remove |= tall & (mouth < .55)
    if group.line is not None:
        corridor = group.line.query(q)[0]-reach
        heights = np.array([assets.bounds(path)[1][2] for path in paths])*scale
        # Leave low cover in place. Use full crown radius under each span.
        remove |= (heights > 3.5) & (corridor < 1.)
    seed = group.site.key%104729
    rng = np.random.default_rng(seed+11)
    irregular = noise(q,6.4,seed)+.36*noise(q,2.5,seed+1)
    if group.patch:
        edge = group.patch.query(q)[0]
        near = np.minimum(near,edge-reach)
        # Cool the existing undergrowth inside a field. Preserve mixed borders.
        remove |= (~woody)&(rng.random(len(q))<.89*smooth((1.7-edge+irregular*.24)/1.3))
    width = 5. if group.kind=='solar' else 2.6
    remove |= woody & ((near<.45) | (rng.random(len(q))<smooth((width+.92*irregular-near)/width)))
    remove |= ~woody & (rng.random(len(q))<.85*smooth((1.15+.43*irregular-hard)/1.05))
    return remove


def prefix(forest, pavement, imperial, settings):
    if forest:
        from forest_fill import MARK
        mark = MARK+('munster-' if pavement else '')
    else:
        from habitat import MARK
        mark = MARK+('i-' if imperial else 's-')
    return mark+'site1-'+settings['mode'][0]+f"{settings['seed']:08x}-"


def blend(rows, groups, tag, pinned=None):
    """Site failure is a no-op. Unaffected IDs, objects and order are preserved."""
    if not groups:
        return rows,[]
    tree = cKDTree(np.asarray([(p['x'],p['y']) for p in rows]).reshape(-1,2))
    cleared = np.zeros(len(rows),bool)
    notes,added = [],[]
    for group in groups:
        site = group.site
        ids = np.asarray(tree.query_ball_point(site.xy,group.extent()+42.,return_sorted=True),dtype=int)
        count = 0
        if len(ids):
            scales = np.array([rows[i]['scale'] for i in ids])
            removed = thin(group,tree.data[ids],[rows[i]['asset'] for i in ids],scales)
            count = int(removed.sum())
            cleared[ids[removed]] = True
        prior = (pinned or {}).get(site.key)
        mark = prior or tag+group.kind+f'-{site.key:016x}-'
        items = [dict(item,id=mark+str(i)) for i,item in enumerate(chain(group.pieces,group.plants))]
        added.extend(items)
        notes.append(dict(group=mark,pinned=bool(prior),kind=group.kind,station_m=round(site.station,2),side=site.side,
                          x=float(site.xy[0]),y=float(site.xy[1]),area_m2=round(group.area,1),
                          reach_m=round(group.extent(),2),pieces=len(group.pieces),
                          planted=len(group.plants),cleared=count))
        if group.wires:
            notes[-1]['power'] = group.wires
    keep = [rows[i] for i in np.flatnonzero(~cleared)]
    return keep+added,notes


def placement_digest(rows):
    """Compare generated site IDs and poses across a survey preview and a real fill."""
    keys = ('id','asset','x','y','angle','scale','radius')
    serial = [[p[k] for k in keys] for p in rows]
    return sha256(json.dumps(serial,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def enrich(track, result, settings, *, forest=False, pavement=False, imperial=False, manual_items=(),
           verge=None, progress=lambda *_:None, kept=None, proposals=None):
    """Public composition hook for a complete, fresh foliage pass. No save or game writes."""
    settings = options(settings,forest)
    if settings is None:
        return result
    from project import catalog
    from road_appearance import validate_width
    from imported_track import is_imported
    if (not is_imported(track.key) or track.info.get('test_window') or (pavement and not forest)
            or (forest and imperial)):
        raise ValueError('Landmarks need a full surveyed route and one matching ecosystem.')
    tag = prefix(forest,pavement,imperial,settings)
    rows = result['placements']
    base = 'welsh-forest-' if forest else 'greece-soft-fill-'
    if not rows or any(not p['id'].startswith(base) or assets.generated(p) for p in rows):
        raise ValueError('Apply landmarks to a fresh matching fill before mixing in the painting.')
    if verge is None:
        verge = 0. if pavement else 1.2 if forest else 5.5
    validate_width(verge)
    progress('Measuring clear ground, road returns and hand-placed objects.')
    installed = catalog()
    palette = assets.available(forest,power='power' in settings['families'])
    library = {p for p in palette if installed.get(p,{}).get('available',False)}
    discs = assets.manual_discs(manual_inputs(manual_items),installed)
    survey = Survey(track,discs,settings['seed'],verge)
    saved = kept or {}
    groups,report = plan(survey,settings,forest,library,progress,saved.values())
    progress('Blending the edges of the new clearings.')
    pinned = {g.site.key:key for key,g in saved.items()}
    planted,notes = blend(rows,groups,tag,pinned)
    if proposals is not None:
        proposals.update((note['group'],group) for note,group in zip(notes,groups,strict=True))
    count = sum(n['planted']+n['pieces'] for n in notes)
    report.update(settings=settings,sites=notes,added=count,
                  placement_digest=placement_digest(planted[-count:] if count else []),
                  cleared=sum(n['cleared'] for n in notes),missing=sorted(palette-library))
    stats = dict(result['stats'],landmarks=report,placed=len(planted),
                 asset_counts=dict(Counter(p['asset'] for p in planted)))
    return dict(result,placements=planted,stats=stats)


def clear_apron(placed, band):
    """A background tree can reach inside the survey. Keep the user's saved props clear."""
    boxes = [Box.of(p) for p in placed if p.get('asset') in assets.HARD and assets.generated(p)]
    if not boxes or not band:
        return band
    tree = cKDTree([(p['x'],p['y']) for p in band])
    keep = np.ones(len(band),bool)
    for box in boxes:
        ids = np.asarray(tree.query_ball_point(box.centre,np.linalg.norm(box.half)+42.),dtype=int)
        if len(ids):
            radius = [assets.radius(band[j]['asset'])*band[j]['scale'] for j in ids]
            keep[ids] &= box.distance(tree.data[ids])>np.asarray(radius)+.4
    if any(p.get('asset') in assets.POLES for p in placed):
        for _, poles in power_lines.connected(placed):
            for a,b in zip(poles,poles[1:]):
                line = np.linspace([a['x'],a['y']],[b['x'],b['y']],101)
                ids = np.asarray(tree.query_ball_point(line[50],np.linalg.norm(line[50]-line[0])+45.),dtype=int)
                if len(ids):
                    radii = np.array([assets.radius(band[j]['asset'])*band[j]['scale'] for j in ids])
                    keep[ids] &= cKDTree(line).query(tree.data[ids])[0] > radii + 3.
    return [band[i] for i in np.flatnonzero(keep)]
