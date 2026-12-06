"""Prepare the sparse Gold Hill world patch and the one-row revision of its installed menu."""
import hashlib
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

from deployment import GOLD_HILL_LEVEL, GOLD_HILL_PAIRED_MENU, digest, validate_root
from host import FORWARD, LOCAL, ROOT, discover, load_reader
from menu_swap import require_file
from remixer_nine import write_menu_archive
from scene import fingerprint
from stage import save


TARGET = 'lidar-goldhill-full'
BASE_PLAN = '01d79d0c8e3a7af5'
WORLD_STEM = 'pakchunk99-CreatorGoldHillDivide_10_P'
MENU_STEM = 'pakchunk99-CreatorGoldHillDivideMenu_10_P'
BASE_WORLD_INDEX = 'pakchunk99-CreatorRallyGravelBStart_9_P.utoc'
OUTPUT = ROOT/'out/LidarGoldHillDivide'
SOURCE = OUTPUT/'deploy'
BACKUP = ROOT/'out/LidarGoldHillPaired/deploy'
EXTENSIONS = ('.pak','.utoc','.ucas')
OLD = tuple(GOLD_HILL_PAIRED_MENU+ext for ext in EXTENSIONS)
NEW = tuple(stem+ext for stem in (WORLD_STEM,MENU_STEM) for ext in EXTENSIONS)
MAP = 'acr/Content/Levels/'+GOLD_HILL_LEVEL
PRIVATE = 'acr/Content/Stagegen/'+GOLD_HILL_LEVEL
FORWARD_PATH = MAP+'/_Generated_/'+FORWARD+'.umap'
BAKED = PRIVATE+'/Environments/WalesS4HafrenSouth/DataAssets/DA_WalesS4HafrenSouthBakedData.uasset'
NOTES = PRIVATE+'/Data/Pacenote/Tables/DT_PacenoteHafrenSouthForward.uasset'
MARSHAL_CELLS = ('A0I1JHQ2458PSST2XD0UTWQ2I','0QY7AIYF1F7BYQ1BH0V2NX22R')
REQUIRED = {MAP+'.umap',FORWARD_PATH,BAKED}
ALLOWED = REQUIRED | {NOTES} | {MAP+'/_Generated_/'+cell+'.umap' for cell in MARSHAL_CELLS}
VARIANT = GOLD_HILL_LEVEL+'FullForward'
DISPLAY = 'Gold Hill Divide - Survey Run (Forward)'


def baseline():
    plan = json.loads((LOCAL/'lidar-goldhill-join-swap-plan.json').read_text())
    token = plan.pop('plan_id')
    if token != BASE_PLAN or fingerprint(plan)[:16] != token:
        raise ValueError('Expected the approved Gold Hill join and paired menu installation')
    return plan, plan['actions']['install'] | plan['retain']


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect_overlay(base,patch):
    """Only the named private stage can supply these existing, changed package IDs."""
    from stagegen.build.container_header import package_id
    from stagegen.extract.zen import Package
    paths = set(patch.files)
    if not REQUIRED <= paths <= ALLOWED or not paths <= set(base.files):
        raise ValueError('Sparse world contains unexpected private package names')
    named = {patch.chunk_ids[index] for index in patch.files.values()}
    unnamed = set(patch.chunk_ids)-named
    if len(unnamed)!=1 or next(iter(unnamed))[11]!=6 or any(chunk[11]!=1 for chunk in named):
        raise ValueError('Expected only the changed Zen packages and one container header')
    records={}
    for path in sorted(paths):
        old = base.read(path)
        new = patch.read(path)
        before = base.chunk_ids[base.files[path]]
        after = patch.chunk_ids[patch.files[path]]
        expected = '/Game/'+path[len('acr/Content/'):path.rindex('.')]
        if (before!=after or struct.unpack_from('<Q',after)[0]!=package_id(expected) or
                Package(new).name!=expected or old==new):
            raise ValueError('Invalid or unchanged private package '+path)
        records[path]=dict(chunk_id=after.hex(),base_sha256=sha(old),patch_sha256=sha(new))
    return records


def baked_gates(world):
    """Derive gate distances from the overlay's on-road actors independently of menu values."""
    from stagegen.build.level import decode_components
    from stagegen.extract.splines import read_spline_points
    from stagegen.extract.zen import Package
    from host import CELL,StageFiles,prepare_decoder
    def project(cell):
        line = read_spline_points(cell,'CenterSpline')[1]/100
        legs = np.diff(line,axis=0)
        spans = np.linalg.norm(legs,axis=1)
        xy = legs[:,:2]
        horizontal = np.linalg.norm(xy,axis=1)
        if np.any(horizontal==0):
            raise ValueError('Zero-length centreline XY interval')
        station = np.r_[0,np.cumsum(spans)]
        result={}
        for item in decode_components(cell):
            name=cell.exports[item.owner].name
            if not (item.root and item.loc is not None and name.startswith('RaceSector_')):
                continue
            relative = item.loc/100-line[:-1]
            u = np.clip((relative[:,:2]*xy).sum(1)/horizontal**2,0,1)
            offset = relative-u[:,None]*legs
            i = np.linalg.norm(offset[:,:2],axis=1).argmin()
            right=np.array([-xy[i,1],xy[i,0]])/horizontal[i]
            result[name]=(float(station[i]+u[i]*spans[i]),float(right@offset[i,:2]),float(offset[i,2]))
        return result
    # The original trigger pivots are intentionally offset across and below
    # the road. Travel distance is the XY projection on the 3D driving line.
    prepare_decoder()
    stock=project(Package(StageFiles().read(CELL)))
    cooked=project(Package(world.read(FORWARD_PATH)))
    if stock.keys()!=cooked.keys() or any(not np.allclose(r[1:],stock[n][1:],rtol=0,atol=.025) for n,r in cooked.items()):
        raise ValueError('Gate pivots differ from native cross-road and vertical offsets')
    gates=[r[0] for r in cooked.values()]
    if len(gates)!=4 or min(np.diff(sorted(gates)))<=0:
        raise ValueError('Expected four separate packaged race gates')
    return sorted(gates)


def build_menu(mods,gates):
    from stagegen.build import tables
    from stagegen.build.tables import _fstring
    from stagegen.extract.iostore import Container
    from stagegen.extract.zen import Package
    from lidar_audit import audit_menu

    control=Container(str(mods/(GOLD_HILL_PAIRED_MENU+'.utoc')))
    packets={p:control.read(p) for p in control.files}
    variants=tables.Table(Package(packets[tables.T_VARIANTS]))
    originals={key:bytes(row) for key,row in variants.rows}
    row=variants.row(VARIANT)
    old=_fstring('Gold Hill Divide (Forward)')
    if row.count(old)!=2 or _fstring(DISPLAY) in row:
        raise ValueError('Expected the two current Gold Hill Forward text fields')
    row[:]=row.replace(old,_fstring(DISPLAY))
    stock=variants.row('WelesS4HafrenSouthFullForward')
    marker=struct.pack('<f',4.8)
    if stock.count(marker)!=1:
        raise ValueError('The stock menu distance field changed')
    offset=len(row)-len(stock)+stock.index(marker)
    surfaces=b'\0\5'+variants.fname('SurfaceTypes')
    refs=[i for i in range(len(row)) if row.startswith(surfaces,i)]
    if len(refs)!=5 or any(row[i-6:i-4]!=b'\0\7' for i in refs[-3:]):
        raise ValueError('Unexpected Gold Hill sector structure')
    prior=json.loads((ROOT/'out/LidarFullStages/native-audit.json').read_text())
    original,=[c for c in prior['courses'] if c['world']==GOLD_HILL_LEVEL]
    fields=[offset,*(i-4 for i in refs[-3:])]
    old_m=[1000*struct.unpack_from('<f',row,i)[0] for i in fields]
    if not np.allclose(old_m,[original['timed_m'],*np.diff(original['sector_gate_stations_m'])],rtol=0,atol=.02):
        raise ValueError('Installed menu differs from the audited earlier Gold Hill course')
    lengths=[gates[-1]-gates[0],*np.diff(gates)]
    for i,distance in zip(fields,lengths):
        struct.pack_into('<f',row,i,distance/1000)
    packets[tables.T_VARIANTS]=variants.build()
    SOURCE.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=OUTPUT) as tmp:
        folder=Path(tmp)
        game=SimpleNamespace(index={p:(control,control.files[p]) for p in packets})
        menu=write_menu_archive(game,packets,folder,MENU_STEM)
        recovered=tables.Table(Package(menu.read(tables.T_VARIANTS)))
        if [key for key,r in recovered.rows if r!=originals[key]]!=[VARIANT] or recovered.row(VARIANT)!=row:
            raise ValueError('Menu modifies another variant')
        if {p for p in menu.files if menu.read(p)!=control.read(p)}!={tables.T_VARIANTS}:
            raise ValueError('Only the variants table may change')
        check=dict(world=GOLD_HILL_LEVEL,timed_m=lengths[0],sector_gate_stations_m=gates,
                   physical_road_surface='/Game/Data/Gameplay/PhysicalMaterials/PM_SurfaceGravelFine')
        audit_menu(folder,MENU_STEM,[check])
        for ext in EXTENSIONS:
            (folder/(MENU_STEM+ext)).replace(SOURCE/(MENU_STEM+ext))
    return dict(changed_tables=[tables.T_VARIANTS],changed_row=VARIANT,track='Gold Hill Divide',forward_display=DISPLAY,
                original_menu_lengths_m=old_m,menu_timed_m=check['menu_timed_m'],menu_sector_lengths_m=check['menu_sector_lengths_m'])


def assemble():
    from menu_swap import run
    load_reader()
    from stagegen.extract.iostore import Container
    base_plan,owned=baseline()
    build,paks=discover()
    mods=validate_root(paks/'~mods')
    audit=json.loads((OUTPUT/'world-audit.json').read_text())
    if (build!=audit['build'] or build!=base_plan['build'] or str(mods)!=base_plan['destination']
            or audit['level']!=GOLD_HILL_LEVEL):
        raise ValueError('World and installation must use the same audited build and course')
    original={n:owned[n] for n in OLD}
    retained={n:r for n,r in owned.items() if n not in OLD}
    for n,r in original.items():
        require_file(BACKUP/n,r)
        require_file(mods/n,r)
    world_files=audit['files']
    if set(world_files)!={WORLD_STEM+ext for ext in EXTENSIONS}:
        raise ValueError('Incomplete new world trio')
    for n,r in world_files.items():
        require_file(SOURCE/n,r)
    base=Container(str(mods/BASE_WORLD_INDEX))
    patch=Container(str(SOURCE/(WORLD_STEM+'.utoc')))
    reviewed=inspect_overlay(base,patch)
    if set(audit['packages'])!=set(reviewed):
        raise ValueError('Package list differs from world audit')
    gates=baked_gates(patch)
    placement=json.loads((ROOT/'out/LidarLoadDiagnosis/gold-hill-placement.json').read_text())
    for expected in (audit['sector_stations_m'],placement['timing']['proposed_timing_gates_m']):
        if not np.allclose(gates,expected,rtol=0,atol=.02):
            raise ValueError('Cooked race gate stations disagree with the full Gold Hill route')
    menu=build_menu(mods,gates)
    menu_files=Container(str(SOURCE/(MENU_STEM+'.utoc'))).files
    incoming={n:dict(bytes=(SOURCE/n).stat().st_size,sha256=digest(SOURCE/n)) for n in NEW}
    plan=dict(build=build,destination=str(mods),baseline=BASE_PLAN,actions=dict(remove=original,install=incoming),
              retain=retained,packages=sorted(set(reviewed)|set(menu_files)),private_overlay=reviewed,menu=menu)
    token=fingerprint(plan)[:16]
    save(LOCAL/(TARGET+'-swap-plan.json'),dict(plan_id=token,**plan))
    run('menu-swap-plan',None,TARGET)
    report=dict(plan=token,build=build,world_priority_suffix='_10_P',retained_world_index=BASE_WORLD_INDEX,
                audited_overlay=reviewed,menu=menu,cooked_gate_stations_m=gates,
                runtime_mount_and_driving='pending')
    save(OUTPUT/'menu-and-overlay-audit.json',report)
    lines=['# Gold Hill Divide full-course installation','',f'Plan `{token}` for build `{build}`.',
           f'Destination `{mods}`. Retain {len(retained)} files. The revised Forward menu row shows '
           f'**{DISPLAY}**, {menu["menu_timed_m"]/1000:.3f} km, in three {menu["menu_sector_lengths_m"][0]/1000:.3f} km sectors.',
           'The original Gold Hill world supplies the other packages. The new world patches the named private assets listed below.','']
    for label,items in [('Remove with verified workspace backup',original),('Install',incoming)]:
        lines += ['## '+label,'','| File | Bytes | SHA-256 |','| --- | ---: | --- |']
        lines += [f'| `{n}` | {r["bytes"]:,} | `{r["sha256"]}` |' for n,r in items.items()]
        lines.append('')
    lines += ['## Private world packages','']+['- `'+p+'`' for p in sorted(reviewed)]
    lines += ['','## Runtime test and rollback','',
              'Wales → Gold Hill Divide → Survey Run (Forward). The new Forward title identifies the revised menu. '
              'Record reaching the car, crossing the first timing gate about 127 m after spawning, and a 3.720 km timed finish. '
              'Those observations test whether ACR selected the new World Partition and course data.',
              'The UE 5.6 patch documentation describes loading changed packages at higher priority. CUE4Parse '
              'models numeric patch suffixes for .utoc files. Precedence on this ACR build awaits the drive. '
              '[Epic UE 5.6 patching](https://dev.epicgames.com/documentation/en-us/unreal-engine/how-to-create-a-patch-in-unreal-engine?application_version=5.6) '
              '[CUE4Parse read order](https://github.com/FabianFG/CUE4Parse/blob/master/CUE4Parse/UE4/VirtualFileSystem/AbstractVfsReader.cs#L68-L89)',
              '',f'With ACR closed and rollback approved, use `.\\stage.ps1 menu-restore --menu-target {TARGET} --approve-plan {token}`.','']
    (OUTPUT/'install-plan.md').write_text('\n'.join(lines),encoding='utf-8')
    print(f'{token}: {len(reviewed)} private world packages, {len(incoming)} new files, {len(retained)} retained.')
    return token
