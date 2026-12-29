"""Write a self-contained comparison from the public CSV files."""
import argparse
import json
from pathlib import Path
from verify import HERE, read, run


def build(destination):
    run()
    data={k:read(k) for k in ('bands','views','inventory','packing','fields','sites','footprints','networks')}
    data['worlds']=[dict(key=r['key'],name=r['world'],source=r['source'],km=r['km'])
                    for r in read('../worlds')]
    source=json.dumps(data,ensure_ascii=True,allow_nan=False).replace('<',r'\u003c')
    template=(HERE/'explore.html.in').read_text(encoding='utf-8')
    with destination.open('x',encoding='utf-8') as f:
        f.write(template.replace('/*DATA*/{}',source))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    build(parser.parse_args().output)
