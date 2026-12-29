"""Cross-check the dated scenery patterns against the independent 26 December totals."""
import csv
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(name):
    with (HERE/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(name,*keys):
    records = read(name)
    index = {tuple(r[k] for k in keys):r for r in records}
    require(len(index)==len(records),name+' has duplicate keys')
    return index


def run():
    worlds = {r['key']:r for r in read('../worlds')}
    stock = {k for k,r in worlds.items() if r['source']=='ACR'}
    overlay = set(worlds)-stock
    bands = unique('bands','key','from_m')
    views = unique('views','key','radius_m')
    layouts = unique('packing','key','tile_m','capacity')
    require(len(worlds)==16 and len(bands)==80 and len(views)==32 and len(layouts)==30,'Table size')
    for key,world in worlds.items():
        rings = [bands[key,str(a)] for a in (0,40,100,360,1000)]
        require(sum(int(r['origins']) for r in rings)==int(world['live']), key+' live population')
        require(sum(int(r['limited']) for r in rings)==int(world['limited']),key+' end distances')
        for r in rings:
            require(0<=int(r['over15'])<=int(r['tall'])<=int(r['origins']),key+' height bands')
            require(0<=int(r['cheap_tall'])<=int(r['tall']),key+' last detail')
            require(0<=int(r['tall_last'])<=int(r['tall_first']),key+' triangles')
        for radius in ('100','360'):
            view = views[key,radius]
            for p in ('p50','p95'):
                for a,b in [('groups','raw_groups'),('remaining','raw'),('tall','tall_raw'),('tall','remaining')]:
                    require(0<=float(view[a+'_'+p])<=float(view[b+'_'+p]),key+' '+a+' '+p)
                require(0<=float(view['sectors_'+p])<=36,key+' directions')
            for col in [k for k in view if k.endswith('p50')]:
                require(float(view[col])<=float(view[col[:-2]+'95']),key+' percentile order')
        if key in overlay:
            for side,cap in ((0,0),(50,56),(50,224),(80,224),(128,224)):
                r = layouts[key,str(side),str(cap)]
                require(r['origins']==world['live'] and int(r['slots'])>=int(r['origins']),key+' capacity')
                if side:
                    require(float(r['span95_m'])<=side,key+' packing span')
                else:
                    require(r['groups']==world['groups'] and r['slots']==world['slots'],key+' packed control')
                    require(float(r['groups50'])>=float(views[key,'100']['raw_groups_p50']),
                            key+' control group boxes')
    require(sum(int(r['stations']) for (k,radius),r in views.items() if radius=='100')==1759,'Stations')
    inventory = unique('inventory','key')
    require({k for k, in inventory}==stock,'Root populations')
    require(sum(int(r['resolved']) for r in inventory.values())==20017,'Resolved roots')
    sites = unique('sites','key','family')
    for (key,family),r in sites.items():
        n = int(r['total'])
        require(key in stock and 0<int(r['islands'])<=n<=int(inventory[key,]['resolved']),key+' '+family)
        require(0<=int(r['within40'])<=int(r['within150'])<=n,key+' distance')
        require(0<=int(r['straight'] or 0)<=int(r['double'] or 0)<=n,key+' triplets')
    fields = unique('fields','key','asset')
    for (key,mesh),r in fields.items():
        require(key in worlds and 0<=int(r['open_tiles'])<=int(r['core'])<=int(r['occupied'])
                and int(r['max_tiles_0'])<=int(r['core']),key+' field coverage')
        require(float(r['offset10'])<=float(r['offset50'])<=float(r['offset90']),mesh+' offsets')
    shapes = unique('footprints','asset')
    for (asset,),r in shapes.items():
        for axis in 'xyz':
            lo,hi,span = [float(r[axis+'_'+k]) for k in ('min','max','span')]
            require(math.isfinite(span) and lo<hi and abs((hi-lo)-span)<.0011,asset+' geometry')
    require(len(fields)==21 and len(sites)==58 and len(shapes)==58,'Coverage changed')
    print('Verified landscape study across 16 builds, 1,759 stations, 58 mesh probes and 30 packing cases.')


if __name__=='__main__':
    run()
