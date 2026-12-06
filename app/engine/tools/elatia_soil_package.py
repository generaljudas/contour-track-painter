"""Replace the rocky ground material with a simple native-textured Greek soil."""
import hashlib
import json
import struct
import time
from types import SimpleNamespace

from deployment import RECEIPT,digest,validate_root
from host import FORWARD,LOCAL,REMIX,StageFiles,load_reader,prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_package import FINAL as BASE
from switzerland_shrubland_world import LEVEL_NAME
from elatia_witness_package import STEM as WITNESS

TARGET='elatia-soil'
STEM='pakchunk99-CreatorElatiaSoil_30_P'
NEW=tuple(STEM+x for x in ('.pak','.utoc','.ucas'))
SOURCE=LOCAL/'iteration'/TARGET/'deploy'
BACKUP=LOCAL/'iteration'/TARGET
MAT_SOURCE='/Game/Props/Rocks/MI_WalesGravelScatter'
MAT_NAME='/Game/Stagegen/CreatorSwitzerlandShrubland/Art/MI_ElatiaSoilSimple'
TEXTURES=['/Game/Environments/GreeceShared/GravelTextures/T_DirtGround_01_'+x for x in ('BC','N','L')]

def material(game):
    from goldhill_bend_native import asset_file
    from native import import_path
    from stagegen.build.rename import rename_package
    from stagegen.extract.zen import Package
    source=Package(game.read(asset_file(MAT_SOURCE)))
    old=['/Game/Props/Rocks/Stones_and_Pebbles_Pack_'+x for x in ('BaseColor','Normal','L')]
    paths=dict(zip([MAT_SOURCE,*old],[MAT_NAME,*TEXTURES],strict=True))
    names={**paths,**{a.rsplit('/',1)[1]:b.rsplit('/',1)[1] for a,b in paths.items()}}
    renamed=Package(rename_package(source.d,lambda s:names.get(s,s)));raw=bytearray(renamed.d)
    for i,ref in enumerate(source.imports):
        if ref>>62!=2:continue
        old_path=import_path(source,-i-1)
        if old_path not in old:continue
        texture=Package(game.read(asset_file(paths[old_path])))
        export,=[e for e in texture.exports if e.name==texture.name.split('/')[-1] and e.public_hash]
        struct.pack_into('<Q',raw,renamed.imported_hashes_off+8*(ref&0xffffffff),export.public_hash)
    result=Package(bytes(raw))
    if set(result.imported_package_names())!=set(TEXTURES)|{'/Game/Materials/General/Masters/M_Simple'}:
        raise ValueError('Soil material dependencies did not resolve')
    return result.d

def replace_ground(data,game,soil):
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.splines import read_spline_points
    from stagegen.build.zen_write import rewrite_package
    from goldhill_scenery_cell_probe import strip_section
    from goldhill_bend_native import with_dependencies,asset_file
    from native import add_materials,import_path
    old=Package(data);idx,=[i for i,e in enumerate(old.exports) if e.name=='MeshComponent' and
                           old.exports[e.outer].name.startswith('BC_StartSequenceTrigger_C')]
    before=old.export_bytes(old.exports[idx]);r=Reader(before);r.header_full();r.i32()
    n=r.u32();pieces=[strip_section(r) for _ in range(n)]
    if r.header()!=[0,1,2]:raise ValueError('Unexpected component bounds')
    r.raw(56);count=r.u32();table=r.p;refs=[r.i32() for _ in range(count)]
    if count!=n or import_path(old,refs[2])!='/Game/Props/Rocks/MI_GreElaGravelScatter':
        raise ValueError('Expected the driver-tested rocky terrain material')
    resolver=SimpleNamespace(read=lambda p:soil if p==asset_file(MAT_NAME) else game.read(p))
    pk,added=add_materials(old,resolver,[MAT_NAME]);pk=with_dependencies(pk,{idx:[added[MAT_NAME]]})
    body=bytearray(before);struct.pack_into('<i',body,table+8,added[MAT_NAME])
    result=rewrite_package(pk,{idx:bytes(body)});check=Package(result)
    after=check.export_bytes(check.exports[idx]);rr=Reader(after);rr.header_full();rr.i32();n2=rr.u32()
    sections=[strip_section(rr) for _ in range(n2)]
    if n!=n2 or any(before[a:b]!=after[c:d] for (a,b,_),(c,d,_) in zip(pieces,sections,strict=True)):
        raise ValueError('Visual geometry or vegetation changed')
    if any(check.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(check.exports) if i!=idx):
        raise ValueError('Unexpected gameplay export changed')
    hashes={}
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        a=read_spline_points(old,name)[1].tobytes();b=read_spline_points(check,name)[1].tobytes()
        if a!=b:raise ValueError('Gameplay spline changed')
        hashes[name]=hashlib.sha256(a).hexdigest()
    return result,dict(section=2,previous='/Game/Props/Rocks/MI_GreElaGravelScatter',material=MAT_NAME,
                       textures=TEXTURES,geometry_and_vegetation_sections_unchanged=True,
                       other_exports_unchanged=True,spline_hashes=hashes)

def build():
    started=time.perf_counter();load_reader();prepare_decoder()
    from goldhill_bend_native import asset_file
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    game=StageFiles();mods=validate_root(game.paks/'~mods');owner=json.loads(RECEIPT.read_text())
    if str(mods)!=owner['destination'] or any((mods/n).exists() for n in NEW):raise ValueError('Unexpected installation')
    providers={}
    forward=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    sources={n:Container(str(mods/(n+'.utoc'))) for n in (BASE,WITNESS)}
    if any(n+'.utoc' not in owner['files'] for n in sources):raise ValueError('Expected installed base and witness')
    for name,c in sources.items():
        idx=c.files[forward];providers[name+'.utoc']={forward:dict(chunk_id=c.chunk_ids[idx].hex(),
                                     sha256=hashlib.sha256(c.read(forward)).hexdigest())}
    witness=sources[WITNESS];idx=witness.files[forward];chunk=witness.chunk_ids[idx]
    soil=material(game);new_forward,audit=replace_ground(witness.read(forward),game,soil)
    header=ch.parse(witness.read_entry(witness.chunk_index[container_header_chunk_id(witness.container_id)])).entries
    pid=struct.unpack_from('<Q',chunk)[0];pk=Package(new_forward)
    template_path=asset_file(MAT_SOURCE);stock,stock_idx=game.index[template_path]
    stock_id=struct.unpack_from('<Q',stock.chunk_ids[stock_idx])[0]
    stock_header=ch.parse(game.read_entry(stock,stock.chunk_index[container_header_chunk_id(stock.container_id)])).entries
    soil_id=ch.package_id(MAT_NAME);soilpath=asset_file(MAT_NAME);soilpk=Package(soil)
    entries={pid:ch.StoreEntry([ch.package_id(x) for x in pk.imported_package_names()],header[pid].shader_maps),
             soil_id:ch.StoreEntry([ch.package_id(x) for x in soilpk.imported_package_names()],stock_header[stock_id].shader_maps)}
    cid=name_hash(STEM);chunks=[ChunkIn(chunk,new_forward,forward),
        ChunkIn(struct.pack('<Q',soil_id)+stock.chunk_ids[stock_idx][8:],soil,soilpath),
        ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries)))]
    SOURCE.mkdir(parents=True,exist_ok=True)
    write_container(str(SOURCE/STEM),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    result=Container(str(SOURCE/(STEM+'.utoc')))
    if set(result.files)!={forward,soilpath} or result.read(forward)!=new_forward or result.read(soilpath)!=soil:
        raise ValueError('Package readback failed')
    retained={n:dict(bytes=(mods/n).stat().st_size,sha256=h) for n,h in owner['files'].items()}
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),actions=dict(remove={},install=incoming),retain=retained,
              packages=[forward,soilpath],allowed_overlay=dict(providers=providers),menu=dict(tables_changed=0))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    save(BACKUP/'build-audit.json',dict(plan=token,build=game.build,details=audit,seconds=round(time.perf_counter()-started,2),
         limitation='Offline only; soil appearance, visual gaps and performance require in-game testing.'))
    print(f'Prepared soil comparison plan {token}; no game files changed.')

if __name__=='__main__':build()
