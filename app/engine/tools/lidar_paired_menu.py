"""Build the three diagnostic Wales entries against the installed LiDAR menu."""
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from deployment import FULL_SURVEY_MENU, digest
from host import LOCAL, ROOT, SOURCE, discover, load_reader
from menu_swap import require_file
from remixer_nine import write_menu_archive

OUTPUT = ROOT/'out/LidarGoldHillPaired'
MENU_STEM = 'pakchunk99-CreatorGoldHillPairedMenu_9_P'
NINE = 'CreatorNineHafren'
GOLD = 'CreatorRallyGravelB'
NINE_ALIAS = 'CreatorGoldHillNineControl'
STOCK_CLONE = 'CreatorGoldHillHostControl'
GOLD_CONTROL = 'CreatorGoldHillStockLayers'
NINE_TITLE = 'Control A - Driven Hafren Nine'
CLONE_TITLE = 'Control B - Clean Hafren South'
GOLD_TITLE = 'Gold Hill - Stock Streaming Test'


def replace_one(row, before, after):
    if row.count(before) != 1:
        raise ValueError('Expected exactly one matching field in the source row')
    row[:] = row.replace(before, after)


def clone_forward(tabs, source, name, old_title, title, private_level, old_variant_title=None):
    from stagegen.build.tables import _fstring

    levels, tracks, variants, locations = tabs
    fwd = name+'FullForward'
    source_fwd = source+'FullForward'
    if source_fwd not in tracks.handles(tracks.row(source), 'TracksVariants'):
        raise ValueError(f'Missing donor Forward variant for {source}')
    if tracks.handles(tracks.row(source), 'Levels') != [source]:
        raise ValueError(f'Unexpected donor level for {source}')

    def change_handle(tab, row, key, old, new):
        field = b'\x00\x05'+tab.fname(key)
        replace_one(row, field+tab.fname(old), field+tab.fname(new))

    def change_text(row, key_suffix, display_suffix, source_title):
        # Restrict edits to the exact native text namespace, key and string.
        def field(stage, label):
            return b''.join(_fstring(s) for s in ('Stagegen', 'STAGEGEN_'+stage+key_suffix, label+display_suffix))
        replace_one(row, field(source, source_title), field(name, title))

    if private_level:
        levels.copy_row(source, name, {'/Game/Levels/'+source:'/Game/Levels/'+name, source:name})
    track = tracks.copy_row(source, name, {})
    tracks.keep_handles(track, 'TracksVariants', {source_fwd})
    change_handle(tracks, track, 'TracksVariants', source_fwd, fwd)
    if private_level:
        change_handle(tracks, track, 'Levels', source, name)
    change_text(track, '', '', old_title)
    variant = variants.copy_row(source_fwd, fwd, {})
    change_handle(variants, variant, 'Tracks', source, name)
    for key in ('_FullForward_SHORT','_FullForward'):
        change_text(variant, key, ' (Forward)', old_variant_title or old_title)
    locations.append_handle(locations.row('Wales'), 'Tracks', name, source)


def build_menu():
    load_reader()
    from stagegen.build import tables
    from stagegen.build.tables import _fstring
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package

    build, paks = discover()
    plan = json.loads((LOCAL/'lidar-full-swap-plan.json').read_text())
    mods = paks/'~mods'
    if plan['plan_id'] != 'cc30a2cb0d218952' or build != plan['build'] or mods != Path(plan['destination']):
        raise ValueError('Expected the approved four-stage base menu and matching installed build')
    for suffix in ('.pak','.utoc','.ucas'):
        file = FULL_SURVEY_MENU+suffix
        require_file(mods/file,plan['actions']['install'][file])
    control = Container(str(mods/(FULL_SURVEY_MENU+'.utoc')))
    paths = (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS)
    original = [tables.Table(Package(control.read(p))) for p in paths]
    tabs = [tables.Table(Package(control.read(p))) for p in paths]
    levels,tracks,variants,locations = tabs
    existing = {k for t in tabs for k,_ in t.rows}
    additions = [NINE_ALIAS, STOCK_CLONE, GOLD_CONTROL]
    if any(key in existing for key in [*additions,*(n+'FullForward' for n in additions)]):
        raise ValueError('Diagnostic keys already exist in the base menu')
    clone_forward(tabs,NINE,NINE_ALIAS,'Hafren Nine - Switchback Run',NINE_TITLE,False)
    tables._add_stage(*tabs,SOURCE,STOCK_CLONE,CLONE_TITLE)
    tracks.keep_handles(tracks.row(STOCK_CLONE),'TracksVariants',{STOCK_CLONE+'FullForward'})
    variants.rows = [(k,r) for k,r in variants.rows if k != STOCK_CLONE+'FullReverse']
    clone_forward(tabs,GOLD,GOLD_CONTROL,'Gold Hill Divide',GOLD_TITLE,True)
    output = OUTPUT/'deploy'
    output.mkdir(parents=True,exist_ok=True)
    game = SimpleNamespace(index={p:(control,control.files[p]) for p in paths})
    with TemporaryDirectory(dir=OUTPUT) as temp:
        candidate = Path(temp)
        menu = write_menu_archive(game,{p:t.build() for p,t in zip(paths,tabs)},candidate,MENU_STEM)
        checked = [tables.Table(Package(menu.read(p))) for p in paths]
        lv,tr,va,lo = checked
        # Every retained row must compare byte-for-byte including the part of
        # Wales outside its updated Tracks array.
        expected_wales = tables.Table(Package(control.read(tables.T_LOCATIONS)))
        prior_wales = expected_wales.handles(expected_wales.row('Wales'),'Tracks')
        for key in additions:
            expected_wales.append_handle(expected_wales.row('Wales'),'Tracks',key,SOURCE)
        for p,src,dst,newkeys in zip(paths,original,checked,([STOCK_CLONE,GOLD_CONTROL],additions,
                                                   [n+'FullForward' for n in additions],[])):
            if [k for k,_ in dst.rows] != [k for k,_ in src.rows]+newkeys:
                raise ValueError('Unexpected row order in '+p)
            for key,row in src.rows:
                expected = expected_wales.row(key) if dst is lo and key=='Wales' else row
                if dst.row(key) != expected:
                    raise ValueError(f'Retained row changed in {p}, {key}')
        if lo.handles(lo.row('Wales'),'Tracks')!=prior_wales+additions:
            raise ValueError('Unexpected Wales stage order')
        report = []
        stock_fwd, = [v for v in tr.handles(tr.row(SOURCE),'TracksVariants') if v.endswith('FullForward')]
        stock_var = va.row(stock_fwd)
        if stock_var.count(struct.pack('<f',4.8))!=1:
            raise ValueError('Changed stock menu distance field')
        # Data following the total distance is of fixed length in these donor
        # rows. The two FText values before it vary in length after naming.
        length_offset = stock_var.index(struct.pack('<f',4.8))-len(stock_var)
        def timed(row):
            return struct.unpack_from('<f',row,len(row)+length_offset)[0]
        for k,target,src,display in ((NINE_ALIAS,NINE,NINE+'FullForward',NINE_TITLE),
                (STOCK_CLONE,STOCK_CLONE,stock_fwd,CLONE_TITLE),(GOLD_CONTROL,GOLD_CONTROL,GOLD+'FullForward',GOLD_TITLE)):
            vkey = k+'FullForward'
            variant = va.row(vkey)
            donor = va.row(src)
            pkg = '/Game/Levels/'+target
            assets = (lv.fname(pkg),lv.fname(target))
            if (lv.row(target)[10:26]!=b''.join(assets) or tr.handles(tr.row(k),'Levels')!=[target]
                    or tr.handles(tr.row(k),'TracksLocations')!=['Wales']
                    or tr.handles(tr.row(k),'TracksVariants')!=[vkey] or va.handles(variant,'Tracks')!=[k]
                    or _fstring(display) not in tr.row(k) or variant.count(_fstring(display+' (Forward)'))!=2):
                raise ValueError(f'Failed forward control chain for {k}')
            for handle in ('DataLayers','TireCompoundsSets','SurfaceTypes','WeatherTrackConfigs','AITrackVariantsCarsData'):
                if va.handles(variant,handle)!=va.handles(donor,handle):
                    raise ValueError(f'Donor {handle} changed in {vkey}')
            if timed(variant)!=timed(donor) or variant[length_offset:]!=donor[length_offset:]:
                raise ValueError(f'Donor distance or gameplay fields changed in {vkey}')
            report.append(dict(track=k,name=display,variant=vkey,world=pkg+'.'+target,
                               source_variant=src,menu_km=timed(variant),layers=va.handles(variant,'DataLayers')))
        for suffix in ('.pak','.ucas','.utoc'):
            (candidate/(MENU_STEM+suffix)).replace(output/(MENU_STEM+suffix))
    result=dict(build=build,base_menu_sha256=digest(mods/(FULL_SURVEY_MENU+'.utoc')),prior_wales=prior_wales,
                prior_rows_verified=[len(t.rows) for t in original],new=report,
                menu_sha256={p.name:digest(p) for p in output.glob(MENU_STEM+'.*')},game_test='pending')
    (OUTPUT/'menu-readback.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    return result


if __name__=='__main__':
    print(json.dumps(build_menu()['new'],indent=2))
