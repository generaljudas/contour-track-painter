"""Align visible Elatia shoulder and terrain with the native blonde gravel palette."""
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
from elatia_soil_package import STEM as SOIL,MAT_SOURCE

TARGET='elatia-blonde'
STEM='pakchunk99-CreatorElatiaBlonde_31_P'
NEW=tuple(STEM+x for x in ('.pak','.utoc','.ucas'))
SOURCE=LOCAL/'iteration'/TARGET/'deploy'
BACKUP=LOCAL/'iteration'/TARGET
MAT_NAME='/Game/Stagegen/CreatorSwitzerlandShrubland/Art/MI_ElatiaBlondeSimple'
TEXTURES=['/Game/Environments/GreeceShared/GravelTextures/T_GreeceGravel1_'+x for x in ('C','N','L')]

def material(game):
    import elatia_soil_package as helper
    before_name,before_textures=helper.MAT_NAME,helper.TEXTURES
    try:
        helper.MAT_NAME,helper.TEXTURES=MAT_NAME,TEXTURES
        return helper.material(game)
    finally:
        helper.MAT_NAME,helper.TEXTURES=before_name,before_textures

def replace_materials(data,game,new_mat):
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
    n=r.u32();parts=[strip_section(r) for _ in range(n)]
    if r.header()!=[0,1,2]:raise ValueError('Unexpected bounds')
    r.raw(56);count=r.u32();table=r.p;refs=[r.i32() for _ in range(count)]
    names=[import_path(old,x) for x in refs]
    expected=['/Game/Props/Rocks/MI_GreElaGravelScatter',
              '/Game/Stagegen/CreatorSwitzerlandShrubland/Art/MI_ElatiaSoilSimple',
              '/Game/Environments/GreeceS3Elatia/TerrainMaterial/MI_ElatiaTerrainParent']
    if count!=n or names[1:4]!=expected:raise ValueError('Unexpected installed shoulder/terrain bindings')
    resolver=SimpleNamespace(read=lambda p:new_mat if p==asset_file(MAT_NAME) else game.read(p))
    pk,added=add_materials(old,resolver,[MAT_NAME]);pk=with_dependencies(pk,{idx:[added[MAT_NAME]]})
    changed=bytearray(before)
    for section in (1,2,3):struct.pack_into('<i',changed,table+4*section,added[MAT_NAME])
    result=rewrite_package(pk,{idx:bytes(changed)});check=Package(result)
    after=check.export_bytes(check.exports[idx]);rr=Reader(after);rr.header_full();rr.i32();n2=rr.u32()
    newer=[strip_section(rr) for _ in range(n2)]
    if n!=n2 or any(before[a:b]!=after[c:d] for (a,b,_),(c,d,_) in zip(parts,newer,strict=True)):
        raise ValueError('Visual geometry or baked first-section foliage changed')
    if any(check.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(check.exports) if i!=idx):
        raise ValueError('Unexpected gameplay export change')
    splines={}
    for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
        a=read_spline_points(old,name)[1].tobytes();b=read_spline_points(check,name)[1].tobytes()
        if a!=b:raise ValueError('Gameplay spline changed')
        splines[name]=hashlib.sha256(a).hexdigest()
    return result,dict(original_materials=names[:4],changed_sections=[1,2,3],new_material=MAT_NAME,
                       textures=TEXTURES,all_visual_section_bytes_unchanged=True,
                       other_exports_unchanged=True,spline_hashes=splines,
                       caveat='Shared material does not guarantee a seamless match; runtime rendering requires a game test.')

def build():
    started=time.perf_counter();load_reader();prepare_decoder()
    from goldhill_bend_native import asset_file
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    game=StageFiles();mods=validate_root(game.paks/'~mods');owner=json.loads(RECEIPT.read_text())
    if str(mods)!=owner['destination'] or any((mods/n).exists() for n in NEW):raise ValueError('Installation changed')
    forward=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    sources={n:Container(str(mods/(n+'.utoc'))) for n in (BASE,WITNESS,SOIL)}
    if any(n+'.utoc' not in owner['files'] for n in sources):raise ValueError('Expected installed providers')
    providers={}
    for name,c in sources.items():
        idx=c.files[forward];providers[name+'.utoc']={forward:dict(chunk_id=c.chunk_ids[idx].hex(),
                              sha256=hashlib.sha256(c.read(forward)).hexdigest())}
    prior=sources[SOIL];idx=prior.files[forward];chunk=prior.chunk_ids[idx]
    blob=material(game);forward_data,audit=replace_materials(prior.read(forward),game,blob)
    header=ch.parse(prior.read_entry(prior.chunk_index[container_header_chunk_id(prior.container_id)])).entries
    pid=struct.unpack_from('<Q',chunk)[0];pk=Package(forward_data)
    template=asset_file(MAT_SOURCE);stock,stock_idx=game.index[template]
    stock_id=struct.unpack_from('<Q',stock.chunk_ids[stock_idx])[0]
    stock_header=ch.parse(game.read_entry(stock,stock.chunk_index[container_header_chunk_id(stock.container_id)])).entries
    mat_id=ch.package_id(MAT_NAME);mat_path=asset_file(MAT_NAME);mat=Package(blob)
    entries={pid:ch.StoreEntry([ch.package_id(x) for x in pk.imported_package_names()],header[pid].shader_maps),
             mat_id:ch.StoreEntry([ch.package_id(x) for x in mat.imported_package_names()],stock_header[stock_id].shader_maps)}
    cid=name_hash(STEM);chunks=[ChunkIn(chunk,forward_data,forward),
        ChunkIn(struct.pack('<Q',mat_id)+stock.chunk_ids[stock_idx][8:],blob,mat_path),
        ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries)))]
    SOURCE.mkdir(parents=True,exist_ok=True)
    write_container(str(SOURCE/STEM),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    result=Container(str(SOURCE/(STEM+'.utoc')))
    if set(result.files)!={forward,mat_path} or result.read(forward)!=forward_data or result.read(mat_path)!=blob:
        raise ValueError('Package readback mismatch')
    retained={n:dict(bytes=(mods/n).stat().st_size,sha256=h) for n,h in owner['files'].items()}
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),actions=dict(remove={},install=incoming),retain=retained,
              packages=[forward,mat_path],allowed_overlay=dict(providers=providers),menu=dict(tables_changed=0))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    save(BACKUP/'build-audit.json',dict(plan=token,build=game.build,details=audit,
         seconds=round(time.perf_counter()-started,2),
         limitation='Offline only; visual blending, culling and performance are unverified.'))
    print(f'Prepared blonde terrain plan {token}; no game files changed.')

if __name__=='__main__':build()
