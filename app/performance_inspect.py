"""Read-only cost inventory of a saved Contour painting, not a frame-rate prediction."""
from collections import Counter
from project import track, catalog, validate
from assets import native_mesh
from native_foliage import MESH, BASELINE_MESHES, EXTRA_MESHES
from build_modes import native_settings

def inspect(doc):
    t=validate(doc);assets=catalog();counts=Counter(p['asset'] for p in doc['added']);rows=[]
    full_baseline = native_settings(t.key).get('include_baseline',False)
    supported = BASELINE_MESHES | EXTRA_MESHES if full_baseline else {MESH}
    imported=bool(t.info.get('new_stage'))
    if imported:supported={p for p in counts if assets[p]['group']!='Terrain'}
    for path,count in sorted(counts.items(),key=lambda x:-x[1]):
        category=assets[path]['group'];triangles=None;error=None
        if category!='Terrain':
            try:triangles=sum(len(section['faces']) for section in native_mesh(path)['sections'])
            except Exception as exc:error=str(exc)
        rows.append(dict(asset=path,name=assets[path]['name'],category=category,count=count,
            build_representation=('unreadable mesh; build stops' if error else 'native shared mesh') if path in supported else ('terrain paint' if category=='Terrain' else
                'unsupported foliage; build stops' if full_baseline and category in ('Trees','Grass','Bushes') else 'baked geometry'),
            source_triangles_per_instance=triangles,source_triangles_total=triangles*count if triangles is not None else None,
            inspection_error=error))
    baseline=Counter(p['mesh'] for p in t.instances.values())
    baseline_assets=Counter(t.paths[p['mesh']] for p in t.instances.values())
    baseline_unknown=set(baseline_assets)-BASELINE_MESHES if full_baseline else set(baseline_assets)
    return dict(stage=t.key,route_length_m=float(t.station[-1]),painted=len(doc['added']),removed=len(doc['removed']),
        baseline_count=len(t.instances),baseline_by_mesh=dict(baseline),painted_assets=rows,
        baseline_by_asset=dict(baseline_assets),planned_full_baseline_conversion=full_baseline,
        unaccounted_baseline_assets=sorted(baseline_unknown),
        planned_baseline_native=len(t.instances)-len(doc['removed']) if full_baseline and not baseline_unknown else 0,
        notes=['This describes the next default build, not the installed track.',
               'Ajo converts all supported original scenery and painted foliage; unexpected foliage stops the build.'
               if full_baseline else 'Imported LiDAR stage starts without authored baseline scenery; supported painting uses native grouping.' if imported else 'The underlying baseline remains baked for this stage.',
               'Whole-stage checks include original cell geometry, native placement IDs and retained host streaming cells.',
               'Triangle counts are scene totals before streaming and culling, not measured GPU work or FPS.',
               'New baseline mesh variants still require appearance and performance validation in ACR.'])
