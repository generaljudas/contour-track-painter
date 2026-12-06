"""Replace rocky ground with blonde gravel and remove the suspected dark grass clump."""
import hashlib
import json
import struct
import time
from contextlib import ExitStack

from deployment import RECEIPT,digest,validate_root
from host import FORWARD,LOCAL,REMIX,StageFiles,load_reader,prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_package import FINAL as BASE
from switzerland_shrubland_world import LEVEL_NAME,OUTPUT
from elatia_witness_package import STEM as WITNESS
from elatia_soil_package import STEM as SOIL,MAT_SOURCE
from elatia_blonde_package import MAT_NAME,material,replace_materials

TARGET='elatia-blonde-grass'
STEM='pakchunk99-CreatorElatiaBlondeGrass_32_P'
NEW=tuple(STEM+x for x in ('.pak','.utoc','.ucas'))
SOURCE=LOCAL/'iteration'/TARGET/'deploy'
BACKUP=LOCAL/'iteration'/TARGET
CELLS=LOCAL/'iteration'/TARGET/'cells'
GRASS='/Game/Foliage/GroundCover/Greece/GrassClump/MI_GrassClump01'

def strip_grass(data,*,forward):
    from stagegen.extract.zen import Package
    from stagegen.extract.unversioned import Reader
    from stagegen.extract.splines import read_spline_points
    from stagegen.build.zen_write import rewrite_package
    from goldhill_scenery_cell_probe import strip_section
    from native import import_path
    pk=Package(data);name='MeshComponent' if forward else 'StaticMeshComponent0'
    owner='BC_StartSequenceTrigger_C' if forward else 'StaticMeshActor_'
    idx,=[i for i,e in enumerate(pk.exports) if e.name==name and 0<=e.outer<len(pk.exports)
          and pk.exports[e.outer].name.startswith(owner)]
    body=pk.export_bytes(pk.exports[idx]);r=Reader(body);r.header_full();r.i32();count_pos=r.p
    n=r.u32();parts=[strip_section(r) for _ in range(n)];sections_end=r.p
    if r.header()!=[0,1,2]:raise ValueError('Unexpected scenery bounds')
    r.raw(56);table_count=r.p;count=r.u32();refs=[r.i32() for _ in range(count)];tail=r.p
    if count!=n:raise ValueError('Material count mismatch')
    names=[import_path(pk,x) for x in refs];remove=[i for i,x in enumerate(names) if x==GRASS]
    if len(remove)>1 or (forward and any(i<4 for i in remove)):
        raise ValueError('Unexpected grass section layout')
    keep=[i for i in range(n) if i not in remove]
    if not keep:raise ValueError('Refusing to remove every visual section')
    rebuilt=(body[:count_pos]+struct.pack('<I',len(keep))+b''.join(body[parts[i][0]:parts[i][1]] for i in keep)+
             body[sections_end:table_count]+struct.pack('<I',len(keep))+
             b''.join(struct.pack('<i',refs[i]) for i in keep)+body[tail:])
    result=rewrite_package(pk,{idx:rebuilt});check=Package(result)
    saved=check.export_bytes(check.exports[idx]);rr=Reader(saved);rr.header_full();rr.i32();nn=rr.u32()
    newparts=[strip_section(rr) for _ in range(nn)]
    if nn!=len(keep) or any(body[parts[i][0]:parts[i][1]]!=saved[a:b]
                             for i,(a,b,_) in zip(keep,newparts,strict=True)):
        raise ValueError('An unrelated visual section changed')
    if any(check.export_bytes(e)!=pk.export_bytes(pk.exports[i]) for i,e in enumerate(check.exports) if i!=idx):
        raise ValueError('An unrelated export changed')
    if forward:
        for name in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline'):
            if read_spline_points(pk,name)[1].tobytes()!=read_spline_points(check,name)[1].tobytes():
                raise ValueError('Gameplay spline changed')
    return result,len(remove)

def build():
    started=time.perf_counter();load_reader();prepare_decoder()
    from goldhill_bend_native import asset_file
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from stream_chunks import FileChunk
    game=StageFiles();mods=validate_root(game.paks/'~mods');owner=json.loads(RECEIPT.read_text())
    if str(mods)!=owner['destination'] or any((mods/n).exists() for n in NEW):raise ValueError('Unexpected installation')
    sources={n:Container(str(mods/(n+'.utoc'))) for n in (BASE,WITNESS,SOIL)}
    if any(n+'.utoc' not in owner['files'] for n in sources):raise ValueError('Expected installed providers')
    base,witness,soil=(sources[x] for x in (BASE,WITNESS,SOIL))
    forward=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    blob=material(game);new_forward,material_audit=replace_materials(soil.read(forward),game,blob)
    new_forward,forward_removed=strip_grass(new_forward,forward=True)
    records=[json.loads(p.read_text()) for p in sorted((OUTPUT/'cells').glob('section-*.json'))]
    if len(records)!=21:raise ValueError('Expected the 21 audited scenery sections')
    CELLS.mkdir(parents=True,exist_ok=True);SOURCE.mkdir(parents=True,exist_ok=True)
    targets={forward:new_forward};removed=forward_removed
    for record in records:
        path=f"acr/Content/Levels/{LEVEL_NAME}/_Generated_/{record['copy_id']}.umap"
        source=witness if path in witness.files else base
        original=source.read(path)
        if source is base and hashlib.sha256(original).hexdigest()!=record['sha256']:
            raise ValueError('Scenery source differs from audited cell')
        rewritten,count=strip_grass(original,forward=False)
        if count:
            dest=CELLS/f"section-{record['index']:03}.umap";dest.write_bytes(rewritten)
            targets[path]=dest;removed+=count
        print(f'Checked scenery section {record["index"]}; grass sections removed: {count}.',flush=True)
    if removed<2:raise ValueError('Expected grass clumps in multiple sections')
    providers={}
    for name,c in sources.items():
        paths=set(targets)&set(c.files);rows={}
        for path in sorted(paths):
            idx=c.files[path];rows[path]=dict(chunk_id=c.chunk_ids[idx].hex(),
                                            sha256=hashlib.sha256(c.read(path)).hexdigest())
        if rows:providers[name+'.utoc']=rows
    headers={}
    for name,c in sources.items():
        headers[name]=ch.parse(c.read_entry(c.chunk_index[container_header_chunk_id(c.container_id)])).entries
    template=asset_file(MAT_SOURCE);stock,stock_idx=game.index[template]
    stock_id=struct.unpack_from('<Q',stock.chunk_ids[stock_idx])[0]
    stock_header=ch.parse(game.read_entry(stock,stock.chunk_index[container_header_chunk_id(stock.container_id)])).entries
    mat_id=ch.package_id(MAT_NAME);mat_path=asset_file(MAT_NAME);mat=Package(blob)
    cid=name_hash(STEM);entries={};chunks=[]
    with ExitStack() as stack:
        for path,value in sorted(targets.items()):
            source=soil if path==forward else witness if path in witness.files else base
            index=source.files[path];chunk=source.chunk_ids[index];pid=struct.unpack_from('<Q',chunk)[0]
            if isinstance(value,bytes):data=value;pkg=Package(data)
            else:
                f=stack.enter_context(value.open('rb'));data=FileChunk(f,value.stat().st_size)
                import mmap
                with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
                    pkg=Package(mm);names=pkg.imported_package_names();pkgname=pkg.name;del pkg
            if isinstance(value,bytes):names=pkg.imported_package_names();pkgname=pkg.name
            if ch.package_id(pkgname)!=pid:raise ValueError('Package identity changed')
            source_name=SOIL if source is soil else WITNESS if source is witness else BASE
            entries[pid]=ch.StoreEntry([ch.package_id(x) for x in names],headers[source_name][pid].shader_maps)
            chunks.append(ChunkIn(chunk,data,path))
        entries[mat_id]=ch.StoreEntry([ch.package_id(x) for x in mat.imported_package_names()],stock_header[stock_id].shader_maps)
        chunks.append(ChunkIn(struct.pack('<Q',mat_id)+stock.chunk_ids[stock_idx][8:],blob,mat_path))
        chunks.append(ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries))))
        print('Writing full-route material and grass overlay.',flush=True)
        write_container(str(SOURCE/STEM),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    result=Container(str(SOURCE/(STEM+'.utoc')))
    if set(result.files)!=set(targets)|{mat_path}:raise ValueError('Overlay file list differs')
    for path,value in targets.items():
        actual=hashlib.sha256(result.read(path)).hexdigest()
        expected=hashlib.sha256(value).hexdigest() if isinstance(value,bytes) else digest(value)
        if actual!=expected:raise ValueError('Package readback differs: '+path)
    if result.read(mat_path)!=blob:raise ValueError('Material readback differs')
    retained={n:dict(bytes=(mods/n).stat().st_size,sha256=h) for n,h in owner['files'].items()}
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=game.build,destination=str(mods),actions=dict(remove={},install=incoming),retain=retained,
              packages=sorted(set(targets)|{mat_path}),allowed_overlay=dict(providers=providers),menu=dict(tables_changed=0))
    token=fingerprint(plan)[:16];save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    save(BACKUP/'build-audit.json',dict(plan=token,build=game.build,material=material_audit,
        suspected_grass_material=GRASS,removed_sections=removed,scenery_cells=len(targets)-1,
        seconds=round(time.perf_counter()-started,2),
        caveat='Offline only; identity of the dark grass, colour matching, visibility and performance require an in-game test.'))
    print(f'Prepared blonde ground and grass plan {token}; no game files changed.')

if __name__=='__main__':build()
