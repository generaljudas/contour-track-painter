import ctypes
import json
import tempfile
import time
from pathlib import Path

from host import LOCAL
from scene import fingerprint,scatter


def peak_mib():
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[
            (name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize','QuotaPeakPagedPoolUsage',
                'QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage','QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage')]
    data=Counters()
    data.cb=ctypes.sizeof(data)
    ok=ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(data),data.cb)
    if not ok:
        raise OSError('GetProcessMemoryInfo failed')
    return round(data.PeakWorkingSetSize/2**20,1)


def variants(road,env,out):
    from native import build
    road_hash=fingerprint(road)
    results={}
    with tempfile.TemporaryDirectory(dir=LOCAL,prefix='scenery-check-') as temp:
        for name,settings in [('bare',dict(env,density=dict.fromkeys(env['density'],0))),
                              ('forest',env),('other-seed',dict(env,seed=env['seed']+1))]:
            t=time.perf_counter()
            placements=scatter(road,settings)
            scatter_ms=(time.perf_counter()-t)*1000
            t=time.perf_counter()
            report=build(road,placements,Path(temp))
            elapsed=time.perf_counter()-t
            results[name]=dict(seed=settings['seed'],instances=len(placements),triangles=report['visual_triangles'],
                baked=report['baked_sha256'],visual_road=report['visual_road_sha256'],placements=fingerprint(placements),
                scatter_ms=round(scatter_ms,1),pack_and_readback_s=round(elapsed,2),process_peak_working_set_MiB=peak_mib(),
                bytes=sum((Path(temp)/n).stat().st_size for n in report['files']))
    for field in ('baked','visual_road'):
        if len({v[field] for v in results.values()})!=1:
            raise ValueError('Native protected geometry changed: '+field)
    if fingerprint(road)!=road_hash or len({v['placements'] for v in results.values()})!=3:
        raise ValueError('Invalid environment experiment')
    (out/'scene-experiment.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))
