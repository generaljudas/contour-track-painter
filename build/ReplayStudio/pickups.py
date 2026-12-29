"""Suggest short, separated replay pickups at visible source gaps. No recorder access."""
from reel import CAMERAS, number, parse, plan


def suggest(rows, world, *, duration=3., threshold=2., limit=12, cameras=None, rate=None):
    """Rank missing coverage in units of 60p frames once a take plays at real speed."""
    number(threshold, 1, 60, 'Gap in frames')
    number(limit, 1, 50, 'Maximum pickups')
    if not rows:
        raise ValueError('Open a nonempty review index.')
    if cameras and (len(set(cameras))!=len(cameras) or not set(cameras)<=set(CAMERAS)):
        raise ValueError('Choose distinct pickup camera names.')
    if rate is not None:
        number(rate,.1,2,'Pickup speed')
    candidates = []
    length = None
    ignored = []
    for row in rows:
        if row.get('world') and row['world'] != world:
            raise ValueError('The gallery includes another world. Select only the current replay.')
        c = row.get('clock')
        if not c or 'length' not in c:
            ignored.append(row['name'])
            continue
        if length is not None and abs(c['length']-length)>.03:
            raise ValueError('Mixed replay lengths. Make one gallery per replay.')
        length = c['length']
        number(duration,.5,length-.25,'Seconds per pickup')
        if c['p95_ms']>50:
            ignored.append(row['name'])
            continue
        for gap in row.get('coverage',row['intervals']):
            if 'replay' not in gap:
                continue
            size = gap['realtime_ms'] * .06
            mark = round(gap['replay']+gap['realtime_ms']/2000, 4)
            if size>threshold and 0<=mark<=length-.25:
                candidates.append((size, mark, row['name'], row.get('camera'), c['rate']))
    chosen = []
    for size, mark, name, camera, scale in sorted(candidates,key=lambda e:(-e[0],e[1],e[2])):
        if all(abs(mark-p['time'])>=duration*.66 for p in chosen):
            chosen.append(dict(time=mark,frames=round(size,2),take=name,camera=camera,rate=scale))
        if len(chosen)>=limit:
            break
    data = None
    if chosen:
        selected = []
        for n, p in enumerate(sorted(chosen,key=lambda row:row['time']),1):
            # Presets only. A prior custom rail cannot safely be inferred from a gap.
            views = cameras or ([p['camera']] if p['camera'] in CAMERAS else ['tv','trackside'])
            speed = rate or max(.1,min(.5,round(p['rate']*.5,3)))
            entry = plan(world,length,[p['time']],duration,views,speed)
            for shot in entry['shots']:
                shot['name'] = f"pickup-{n:02}-{shot['camera']}"
                selected.append(shot)
        data = dict(entry,shots=selected)
        parse(data)
    return dict(moments=chosen,unscored=ignored),data
