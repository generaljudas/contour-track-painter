"""A plan is read-only. Apply and rollback use an exclusive, local ownership receipt."""
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from host import LOCAL,discover,load_reader
from scene import fingerprint

STEM='pakchunk99-CreatorForestProbe_9_P'
NAMES=tuple(STEM+ext for ext in ('.ucas','.pak','.utoc'))
MENU_NAMES=tuple('pakchunk99-CreatorMenuCheck_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
ENTRY_NAMES=tuple('pakchunk99-CreatorMenuEntry_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
FOREST_MENU_NAMES=tuple('pakchunk99-CreatorForestMenu_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
LOAD_FIX_NAMES=tuple('pakchunk99-CreatorForestLoadFix_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
RENDER_CHECK_NAMES=tuple('pakchunk99-CreatorForestRenderCheck_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
SECTOR_MENU_NAMES=tuple('pakchunk99-CreatorForestSectorMenu_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
REMIXER_NAMES=tuple(stem+ext for stem in ('pakchunk99-SG1L4500HafrenSouth_Stagegen_9_P',
                                        'pakchunk99-Tables_Stagegen_9_P')
                    for ext in ('.ucas','.pak','.utoc'))
SEAM_NAMES=tuple('pakchunk99-CreatorHafrenSeam87_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
MICRO_NAMES=tuple('pakchunk99-CreatorHafrenMicro_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
FULL_NAMES=tuple('pakchunk99-CreatorHafrenFull7_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
SHORT_NAMES=tuple(stem+ext for stem in ('pakchunk99-CreatorHafrenShort_9_P','pakchunk99-CreatorHafrenShortMenu_9_P')
                  for ext in ('.ucas','.pak','.utoc'))
NINE_NAMES=tuple(stem+ext for stem in ('pakchunk99-CreatorNineHafren_Stagegen_9_P','pakchunk99-CreatorNineMenu_9_P')
                 for ext in ('.ucas','.pak','.utoc'))
LONG_NAMES=tuple(stem+ext for stem in ('pakchunk99-CreatorLongVargasen_Stagegen_9_P','pakchunk99-CreatorLongMenu_9_P')
                 for ext in ('.ucas','.pak','.utoc'))
HAFREN_TWENTY_NAMES=tuple(stem+ext for stem in ('pakchunk99-CreatorTwentyHafren_Stagegen_9_P',
                                              'pakchunk99-CreatorHafrenTwentyMenu_9_P')
                         for ext in ('.ucas','.pak','.utoc'))
REMIXER_WORLD_NAMES=REMIXER_NAMES[:3]
LIDAR_LEVELS=('CreatorSurveyGravelA','CreatorSurveyGravelB','CreatorSurveyPavedA','CreatorSurveyPavedB')
LIDAR_MENU_STEM='pakchunk99-CreatorSurveyMenu_9_P'
LIDAR_NAMES=tuple(stem+ext for stem in [*(f'pakchunk99-{level}_9_P' for level in LIDAR_LEVELS), LIDAR_MENU_STEM]
                  for ext in ('.ucas','.pak','.utoc'))
FULL_SURVEY_LEVELS=('CreatorRallyGravelA','CreatorRallyGravelB','CreatorRallyPavedA','CreatorRallyPavedB')
FULL_SURVEY_MENU='pakchunk99-CreatorRallySurveyMenu_9_P'
FULL_SURVEY_NAMES=tuple(stem+ext for stem in [*(f'pakchunk99-{level}_9_P' for level in FULL_SURVEY_LEVELS),FULL_SURVEY_MENU]
                        for ext in ('.ucas','.pak','.utoc'))
GOLD_HILL_LEVEL='CreatorRallyGravelB'
GOLD_HILL_START_NAMES=tuple('pakchunk99-'+GOLD_HILL_LEVEL+'Start_9_P'+ext for ext in ('.ucas','.pak','.utoc'))
GOLD_HILL_PAIRED_MENU='pakchunk99-CreatorGoldHillPairedMenu_9_P'
GOLD_HILL_PAIRED_NAMES=tuple(stem+ext for stem in ('pakchunk99-CreatorGoldHillHostControl_9_P',
                            'pakchunk99-CreatorGoldHillStockLayers_9_P',GOLD_HILL_PAIRED_MENU)
                            for ext in ('.ucas','.pak','.utoc'))
REMIXER_TABLE_NAMES=REMIXER_NAMES[3:]
OWNED_FILE_SETS=(set(NAMES),set(MENU_NAMES),set(ENTRY_NAMES),set(NAMES+FOREST_MENU_NAMES),
                 set(LOAD_FIX_NAMES+FOREST_MENU_NAMES),set(RENDER_CHECK_NAMES+FOREST_MENU_NAMES),
                 set(LOAD_FIX_NAMES+SECTOR_MENU_NAMES),set(REMIXER_NAMES),set(SEAM_NAMES+REMIXER_TABLE_NAMES),
                 set(MICRO_NAMES+REMIXER_TABLE_NAMES),set(FULL_NAMES+REMIXER_TABLE_NAMES),set(SHORT_NAMES),set(NINE_NAMES),
                 set(NINE_NAMES[:3]+LONG_NAMES),set(NINE_NAMES[:3]+LONG_NAMES[:3]+HAFREN_TWENTY_NAMES))
RECEIPT=LOCAL/'installed.json'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def closed():
    check=subprocess.run(['powershell.exe','-NoProfile','-Command',
                          "$ErrorActionPreference='Stop'; if (Get-Process | Where-Object { $_.ProcessName -match '^(acr($|-)|AssettoCorsaRally)' }) {exit 12}"],check=False)
    if check.returncode==12:
        raise RuntimeError('Close ACR before changing installed mod files')
    check.check_returncode()


def validate_root(mods):
    if mods.exists() and not mods.is_dir():
        raise ValueError('Non-directory at destination')
    if mods.resolve()!=mods.absolute():
        mapping_file=LOCAL/'ssd-mods.json'
        if not mapping_file.is_file():
            raise ValueError('Unregistered mod-directory link')
        mapping=json.loads(mapping_file.read_text())
        if (mapping.get('state')!='active' or
                Path(mapping['logical_path']).absolute()!=mods.absolute() or
                Path(mapping['physical_path']).resolve()!=mods.resolve() or
                mapping.get('build')!=discover()[0]):
            raise ValueError('Mod-directory link differs from approved SSD mapping')
        return mods.parent.resolve(strict=True)/mods.name
    # Steam's registry entries can spell the same library with different casing.
    # Use the on-disk spelling for the plan ID even before ~mods exists.
    return mods.parent.resolve(strict=True)/mods.name


def plan(out,roadsha,scene):
    build,paks=discover()
    mods=validate_root(paks/'~mods')
    native=out/'native'
    manifest=json.loads((native/'manifest.json').read_text())
    if set(manifest['files'])!=set(NAMES) or build!=manifest['build'] or roadsha!=manifest['road_sha256'] or fingerprint(scene['instances'])!=manifest['placements_sha256']:
        raise ValueError('Stale package. Repack this version before deployment.')
    load_reader()
    from stagegen.extract.iostore import Container
    targets=set(manifest['packages'])
    conflicts=[]
    for index in paks.rglob('*.utoc'):
        if index.parent==paks and (index.name.startswith('pakchunk') and index.name.endswith('-Windows.utoc') or index.name=='global.utoc'):
            continue
        if targets.intersection(Container(str(index)).files):
            conflicts.append(index.name)
    if conflicts:
        raise ValueError('Another container already supplies a target package: '+', '.join(conflicts))
    files={}
    for name in NAMES:
        src=native/name
        if (mods/name).exists() or (mods/name).is_symlink():
            raise FileExistsError(mods/name)
        if digest(src)!=manifest['files'][name]:
            raise ValueError(f'Package digest changed: {name}')
        files[name]=manifest['files'][name]
        print(f'ADD  {mods/name}  ({src.stat().st_size:,} bytes)')
    if not mods.exists():
        print(f'CREATE DIRECTORY  {mods}')
    print('Virtual menu overlays: DT_Levels, DT_Tracks, DT_TracksVariants, DT_TracksLocations.')
    print('Physical files replaced: 0. Local ownership receipt:',RECEIPT)
    token=fingerprint([build,str(mods),files])[:16]
    print('Plan ID:',token)
    return mods,files,token


def place(src,mods,files,receipt):
    mods=validate_root(mods)
    if set(files)!=set(NAMES):
        raise ValueError('Unexpected deployment manifest')
    if any((mods/n).exists() or (mods/n).is_symlink() for n in NAMES):
        raise FileExistsError('An intended destination already exists')
    created=not mods.exists()
    record=dict(destination=str(mods),files=files,created_directory=created)
    with receipt.open('x',encoding='utf-8') as f:
        json.dump(record,f)
        f.flush()
        os.fsync(f.fileno())
    written=[]
    try:
        mods.mkdir(exist_ok=True)
        for name in NAMES:
            target=mods/name
            with (src/name).open('rb') as a,target.open('xb') as b:
                written.append(target)
                shutil.copyfileobj(a,b,1024*1024)
            if digest(target)!=files[name]:
                raise ValueError('Copy verification failed: '+name)
    except BaseException:
        for target in reversed(written):
            target.unlink()
        if created and mods.is_dir() and not any(mods.iterdir()):
            mods.rmdir()
        receipt.unlink()
        raise


def remove(mods,receipt):
    mods=validate_root(mods)
    entry=json.loads(receipt.read_text())
    if Path(entry['destination'])!=mods or set(entry['files']) not in OWNED_FILE_SETS:
        raise ValueError('Ownership receipt does not match destination')
    for name,h in entry['files'].items():
        f=mods/name
        if f.is_symlink() or (f.exists() and digest(f)!=h):
            raise ValueError('Unexpected file at '+str(f))
    for name in reversed(entry['files']):
        (mods/name).unlink(missing_ok=True)
    if entry['created_directory'] and mods.exists() and not any(mods.iterdir()):
        mods.rmdir()
    receipt.unlink()
