"""Optional read-only mesh and in-memory native component probes. Run with Contour setup."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'app'))


def probe(names):
    import project
    import native_foliage
    from assets import mesh
    if project.game().build != '26756580':
        raise ValueError('Check ACR build before comparing the reference.')
    catalog = project.catalog()
    identity = dict(origin_ue_m=np.zeros(3), rotation=np.eye(3))
    sample = dict(position=np.zeros(3), axes=np.eye(3), scale=1.)
    for name in sorted(names):
        candidates = [p for p,a in catalog.items() if p.split('/')[-1]==name and
                      'Destructible' not in p and project.asset_available(a)]
        if len(candidates)!=1:
            raise ValueError('Expected one supported mesh for '+name)
        path = candidates[0]
        *_, points, faces = mesh(path)
        static = native_foliage.uses_static_mesh(path)
        encode = native_foliage.encode_structure if static else native_foliage.encode
        raw, _ = encode(sample if static else [sample], identity, 'ContourLidar000000000001', 1, path)
        if not raw:
            raise ValueError('Empty component for '+name)
        summary = dict(asset=name,group=catalog[path]['group'],writer='static' if static else 'instanced',
                       triangles=len(faces))
        m = points/100
        for i,label in enumerate('xyz'):
            summary[label+'_min']=round(float(m[:,i].min()),3)
            summary[label+'_max']=round(float(m[:,i].max()),3)
            summary[label+'_span']=round(float(np.ptp(m[:,i])),3)
        yield summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    with (HERE/'footprints.csv').open(encoding='utf-8',newline='') as f:
        names=[r['asset'] for r in csv.DictReader(f)]
    rows=list(probe(names))
    with args.output.open('x',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print('Measured and encoded',len(rows),'meshes in memory.')


if __name__=='__main__':
    main()
