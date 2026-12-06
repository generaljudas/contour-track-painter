"""Package the surveyed world and all validated spatial shrub cells locally."""
import hashlib
import json
import mmap
import struct
import time
from contextlib import ExitStack

from host import ROOT,FORWARD,REMIX,StageFiles,load_reader,prepare_decoder
from scene import fingerprint
from stage import save
from switzerland_shrubland_cell import CELLS,OUTPUT,SECTION_M
from switzerland_shrubland_world import LEVEL_NAME,WORLD

FINAL='pakchunk99-CreatorSwitzerlandShrublandFull_27_P'

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    load_reader();prepare_decoder()
    from stagegen.build import container_header as ch
    from stagegen.build.cityhash import name_hash
    from stagegen.build.iostore_write import ChunkIn,container_header_chunk_id,write_container
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from forest_streaming import asset_refs
    from stream_chunks import FileChunk
    import goldhill_full_baked_package as spatial
    started=time.perf_counter();game=StageFiles()
    scene=json.loads((OUTPUT/'scene.json').read_text());audit=json.loads((OUTPUT/'scene-audit.json').read_text())
    if game.build!=audit['build'] or fingerprint(scene['instances'])!=audit['scene_sha256']:
        raise ValueError('Scene or game build changed')
    records=[]
    for file in sorted(CELLS.glob('section-*.json')):
        r=json.loads(file.read_text());data=file.with_suffix('.umap')
        expected=[p for p in scene['instances'] if r['index']*SECTION_M<=p['station_m']<(r['index']+1)*SECTION_M
                  and not 140<=p['station_m']<340]
        if r['placements_sha256']!=fingerprint(expected) or r['road_sha256']!=scene['road_sha256'] or digest(data)!=r['sha256']:
            raise ValueError('Stale or altered cell '+str(r['index']))
        records.append(r)
    expected_count=sum(1 for p in scene['instances'] if not 140<=p['station_m']<340)
    if sum(r['placements'] for r in records)!=expected_count:
        raise ValueError('Not all route-wide scenery placements have cells')
    base=Container(str(OUTPUT/(WORLD+'.utoc')))
    main_path='acr/Content/Levels/'+LEVEL_NAME+'.umap'
    spatial.LEVEL=LEVEL_NAME
    main=spatial.spatial_main(base.read(main_path),records)
    main_pk=Package(main)
    for rec in records:
        exp,=[e for e in main_pk.exports if e.name=='WorldPartitionLevelStreaming_'+rec['copy_id']]
        path,world,_=asset_refs(main_pk,exp)
        if path!=f"/Game/Levels/{LEVEL_NAME}/_Generated_/{rec['copy_id']}" or world!=LEVEL_NAME:
            raise ValueError('Streaming reference is incorrect')
    hdr=ch.parse(base.read_entry(base.chunk_index[container_header_chunk_id(base.container_id)])).entries
    template=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/ATOSV3YI4UW334006ZRI2A6K4.umap'
    template_idx=base.files[template]
    template_pid=struct.unpack_from('<Q',base.chunk_ids[template_idx])[0]
    shaders=hdr[template_pid].shader_maps
    with ExitStack() as stack:
        cid=name_hash(FINAL);entries={};chunks=[]
        for path in sorted(base.files):
            idx=base.files[path];data=main if path==main_path else base.read(path)
            chunk=base.chunk_ids[idx];pid=struct.unpack_from('<Q',chunk)[0]
            if not path.endswith('.ubulk'):
                pk=Package(data);entries[pid]=ch.StoreEntry([ch.package_id(n) for n in pk.imported_package_names()],hdr[pid].shader_maps)
            chunks.append(ChunkIn(chunk,data,path))
        for r in records:
            f=stack.enter_context((CELLS/f"section-{r['index']:03}.umap").open('rb'))
            with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
                pk=Package(mm);name=pk.name;imports=pk.imported_package_names();del pk
            path=f"acr/Content/Levels/{LEVEL_NAME}/_Generated_/{r['copy_id']}.umap"
            if name!='/Game/'+path[len('acr/Content/'):-len('.umap')]:raise ValueError('Cell package identity differs')
            pid=ch.package_id(name)
            if pid in entries:raise ValueError('Cell package collision')
            entries[pid]=ch.StoreEntry([ch.package_id(n) for n in imports],shaders)
            chunks.append(ChunkIn(struct.pack('<Q',pid)+base.chunk_ids[template_idx][8:],FileChunk(f,r['bytes']),path))
        chunks.append(ChunkIn(container_header_chunk_id(cid),ch.build(ch.ContainerHeader(cid,entries))))
        print(f'Writing full shrubland world with {len(records)} streaming cells.',flush=True)
        write_container(str(OUTPUT/FINAL),cid,chunks,(REMIX/'stagegen/build/empty_mod.pak').read_bytes())
    result=Container(str(OUTPUT/(FINAL+'.utoc')))
    for r in records:
        p=f"acr/Content/Levels/{LEVEL_NAME}/_Generated_/{r['copy_id']}.umap"
        if hashlib.sha256(result.read(p)).hexdigest()!=r['sha256']:raise ValueError('Cell readback differs')
    forward=f'acr/Content/Levels/{LEVEL_NAME}/_Generated_/{FORWARD}.umap'
    if result.read(forward)!=base.read(forward):raise ValueError('Gameplay cell changed')
    pk=Package(result.read(forward));spline_hashes={n:hashlib.sha256(read_spline_points(pk,n)[1].tobytes()).hexdigest()
        for n in ('CenterSpline','IdealSpline','LeftBorderSpline','RightBorderSpline','ContourSpline')}
    save(OUTPUT/'full-world-audit.json',dict(build=game.build,road_sha256=scene['road_sha256'],
         scene_sha256=audit['scene_sha256'],cells=len(records),cell_placements=expected_count,
         main_world_only_streaming_changed=True,forward_byte_identical=True,spline_sha256=spline_hashes,
         package_files=sorted(result.files),seconds=round(time.perf_counter()-started,2),
         caveat='Offline only. Runtime streaming, appearance, driving and performance remain unverified.'))
    print('Full shrubland world packaged locally; menu and installation plan still required.',flush=True)

if __name__=='__main__':main()
