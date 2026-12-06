"""Read the active project menu and verify the local installation receipt."""
import json
import math
import struct
from datetime import datetime, timezone
from pathlib import Path

from deployment import RECEIPT, digest, validate_root
from host import ROOT, StageFiles, load_reader, prepare_decoder
from stage import save


REPORT = ROOT/'out/TrackRegister/installed.json'
DISTANCE_TEMPLATES = {'Wales':('WelesS4HafrenSouth',4.8), 'Sweden':('SwedenS1Vargasen',18.8)}


def display_name(row,track_key,suffix=''):
    from stagegen.build.tables import _fstring
    from stagegen.extract.unversioned import Reader

    field = _fstring('Stagegen')+_fstring('STAGEGEN_'+track_key+suffix)
    if row.count(field)!=1:
        raise ValueError('Expected one plain-text stage name for '+track_key+suffix)
    return Reader(row,row.index(field)+len(field)).fstring()


def read_rows(get_package):
    from stagegen.build import tables
    from stagegen.extract.zen import Package

    return tuple(tables.Table(Package(get_package(p))) for p in
                 (tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS))


def active_cards(stock,menu,archives):
    stock_levels,stock_tracks,stock_variants,_ = stock
    levels,tracks,variants,locations = menu
    stock_ids = {name for name,_ in stock_tracks.rows}
    base_levels = {name for name,_ in stock_levels.rows}
    cards = []
    for location,row in locations.rows:
        for key in locations.handles(row,'Tracks'):
            if key in stock_ids:
                continue
            data = tracks.row(key)
            level, = tracks.handles(data,'Levels')
            world = '/Game/Levels/'+level
            if levels.row(level)[10:26]!=levels.fname(world)+levels.fname(level):
                raise ValueError('The custom menu points at an unexpected world for '+key)
            package = 'acr/Content/Levels/'+level+'.umap'
            providers = [c for c,v in archives.items() if package in v.files]
            if not providers and level not in base_levels:
                raise ValueError('No inspected world supplies '+level)
            entries = []
            for variant in tracks.handles(data,'TracksVariants'):
                value = variants.row(variant)
                if variants.handles(value,'Tracks')!=[key] or not variant.startswith(key):
                    raise ValueError('Unexpected variant registration for '+variant)
                km = None
                suffix = variant.removeprefix(key)
                if location in DISTANCE_TEMPLATES and suffix in ('FullForward','FullReverse'):
                    donor,known_km = DISTANCE_TEMPLATES[location]
                    template = stock_variants.row(donor+suffix)
                    marker = struct.pack('<f',known_km)
                    if template.count(marker)!=1:
                        raise ValueError('The stock distance field changed for '+donor+suffix)
                    distance_offset = template.index(marker)-len(template)
                    entered = struct.unpack_from('<f',value,distance_offset)[0]
                    if not math.isfinite(entered) or not .001<entered<200:
                        raise ValueError('Invalid menu distance for '+variant)
                    km = round(entered,3)
                entries.append(dict(id=variant,display=display_name(value,key,'_'+suffix),menu_km=km,
                                    surfaces=list(dict.fromkeys(variants.handles(value,'SurfaceTypes'))),
                                    tyres=variants.handles(value,'TireCompoundsSets')))
            cards.append(dict(id=key,display=display_name(data,key),location=location,level=level,
                              provider_utocs=sorted(providers),variants=entries))
    if {x['id'] for x in cards}!={key for key,_ in tracks.rows}-stock_ids:
        raise ValueError('Orphaned or unregistered project track')
    return cards


def run():
    load_reader()
    prepare_decoder()
    from stagegen.build import tables
    from stagegen.extract.iostore import Container

    game = StageFiles()
    mods = validate_root(game.paks/'~mods')
    receipt = json.loads(RECEIPT.read_text())
    if Path(receipt['destination'])!=mods:
        raise ValueError('Ownership receipt points at a different installation')
    if RECEIPT.with_name('menu-swap-pending.json').exists():
        raise ValueError('Finish the pending working swap before auditing')
    owned = receipt['files']
    packages = {}
    for n,sha in owned.items():
        path = mods/n
        if Path(n).name!=n or path.is_symlink() or not path.is_file() or digest(path)!=sha:
            raise ValueError('File no longer matches the ownership receipt: '+n)
        if path.suffix=='.utoc':
            packages[n] = Container(str(path))
    unexpected = sorted(p.name for p in mods.iterdir() if p.is_file() and p.name not in owned)
    def find_menu(path):
        has = [c for c in packages.values() if path in c.files]
        if len(has)!=1:
            raise ValueError(f'Expected one project override for {path}, found {len(has)}')
        return has[0].read(path)
    stock = read_rows(game.read)
    installed = read_rows(find_menu)
    cards = active_cards(stock,installed,packages)
    by_level = {}
    for c in cards:
        by_level.setdefault(c['level'],[]).append(c['display'])
    stock_variant_edits = [key for key,raw in stock[2].rows if installed[2].row(key)!=raw]
    tables_in_use = {n:sorted(set(c.files)&{tables.T_LEVELS,tables.T_TRACKS,tables.T_VARIANTS,tables.T_LOCATIONS})
                     for n,c in packages.items()}
    if json.loads(RECEIPT.read_text())!=receipt or RECEIPT.with_name('menu-swap-pending.json').exists():
        raise ValueError('The installation changed during the audit')
    result = dict(build=game.build,utc=datetime.now(timezone.utc).isoformat(),files_verified=len(owned),
                  menu_archives={c:v for c,v in tables_in_use.items() if v},other_mod_files=unexpected,
                  stock_variant_edits=stock_variant_edits,cards=cards,
                  shared_levels={level:names for level,names in by_level.items() if len(names)>1},
                  bytes_by_utoc={n:sum((mods/Path(n).with_suffix(s)).stat().st_size
                                       for s in ('.utoc','.ucas','.pak')) for n in packages})
    save(REPORT,result)
    for c in cards:
        print(f"{c['location']:8} {c['display']} [{', '.join(str(a['menu_km']) for a in c['variants'])} km]")
    print(f"{len(cards)} custom cards, {sum(len(c['variants']) for c in cards)} variants. Verified {len(owned)} managed files.")
    print(REPORT)
