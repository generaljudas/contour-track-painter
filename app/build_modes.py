"""Build selection and distinct container versions for safe successive installs."""
import re
from project import game
from painter import DATA

def prefix(stage):
    from imported_track import is_imported
    if is_imported(stage):return 'pakchunk99-ContourPaintLidar'+stage[6:]
    if stage not in ('elatia','ajo'):raise ValueError('Unknown stage.')
    return 'pakchunk99-ContourPaint'+('Elatia' if stage=='elatia' else 'Ajo')

def version(stage,stem):
    match=re.fullmatch(re.escape(prefix(stage))+r'_(\d+)_P',stem)
    if not match or not 80<=int(match[1])<=2147483647:raise ValueError('Unexpected Contour container name.')
    return int(match[1])

def next_stem(stage):
    versions=[81]
    for file in (game().paks/'~mods').glob(prefix(stage)+'_*.utoc'):
        versions.append(version(stage,file.stem))
    for file in (DATA/'builds').glob('*/'+prefix(stage)+'_*.utoc'):
        versions.append(version(stage,file.stem))
    return prefix(stage)+'_'+str(max(versions)+1)+'_P'

def native_settings(stage):
    """Shared build and inspection policy, including the underlying Ajo scene."""
    from native_foliage import EXTRA_MESHES
    if stage == 'ajo':
        return dict(include_baseline=True,compact_cells=True,outer_grouping=True,
                    experimental_green=True,experimental_extra_meshes=sorted(EXTRA_MESHES))
    return {}

def build(doc,directory,progress,*,draft_name=None,omit_unplaceable=False,custom_timing=False):
    from imported_track import is_imported
    if is_imported(doc['stage']):
        from new_stage_menu import build_menu
        from project import track
        import hashlib
        from incremental_paint import try_build
        t=track(doc['stage'])
        from showcases import identify
        showcase = identify(t)
        if 'event_timing_start_m' in t.road and not (custom_timing or showcase):
            raise ValueError('This route has custom timing and needs its original stage cooker to preserve the start and finish.')
        if showcase and t.key == showcase['key']:
            from showcases import official
            if not official(showcase, doc) or omit_unplaceable:
                raise ValueError('Open an editable copy in New Track to build your own version.')
        from new_stage_cook import build as new_build, writers
        audit=None if custom_timing or omit_unplaceable else try_build(doc,directory,progress)
        if audit is None:
            audit=new_build(doc,directory,progress,omit_unplaceable=omit_unplaceable)
        elif not audit.get('experimental_notice'):
            # select_parent checked both the writer versions and the installed finish.
            audit['writers'] = writers()
        progress('Registering the track while preserving existing menu entries.')
        versions=[80]
        for file in (game().paks/'~mods').glob('*_P.utoc'):
            match=re.search(r'_(\d+)_P$',file.stem)
            if match:versions.append(int(match[1]))
        # A unique higher priority prevents another custom menu hiding this one.
        stem='pakchunk99-ContourMenuLidar'+doc['stage'][6:]+'_'+str(max(versions)+1)+'_P'
        title=draft_name or t.info['name']
        reverse = bool(showcase and showcase['reverse'])
        if showcase and t.key == showcase['key']:
            title = showcase['title']
        audit['reverse'] = reverse
        from loading_screens import menu_patch, stage_texture, texture_file
        photo = doc.get('loading_photo')
        path = texture_file(stage_texture(t.level))
        if (path in audit['chunks']) != bool(photo):
            raise ValueError('The loading photo in the native painting does not match the draft.')
        loading = menu_patch(game(), t.level, photo=bool(photo), clear='loading_photo' in doc)
        menu=build_menu(game(),None,directory,stem,t.level,title,audit['timing_gates_m'],loading=loading,reverse=reverse)
        if photo:
            audit['loading_photo'] = {'action':'set', 'name':photo['name']}
        elif loading:
            audit['loading_photo'] = {'action':'clear'}
        else:
            audit.pop('loading_photo', None)
        audit['title']=title
        audit['menu']=menu
        audit['menu_tables_changed']=menu['menu_tables_changed']
        audit['menu_row_audit']=menu['row_audit']
        audit.setdefault('providers',[]).extend(menu['providers'])
        audit['container_roles'][stem]='menu'
        audit['container_chunks'][stem]=menu['chunks']
        audit['files'].extend(menu['files'])
        for name in menu['files']:
            with (directory/name).open('rb') as reader:
                audit['file_hashes'][name]=hashlib.file_digest(reader,'sha256').hexdigest()
        audit['chunks'].update(menu['chunks'])
        audit['bytes']=sum((directory/name).stat().st_size for name in audit['files'])
        return audit
    from native_foliage import MESH
    if doc['stage'] == 'ajo':
        from project import catalog
        from native_foliage import BASELINE_MESHES, EXTRA_MESHES
        supported = BASELINE_MESHES | EXTRA_MESHES
        unsupported = {p['asset'] for p in doc['added']
                       if catalog()[p['asset']]['group'] in ('Bushes','Trees','Grass')
                       and p['asset'] not in supported}
        if unsupported:
            raise ValueError('These foliage assets need native rendering support before building: '+
                             ', '.join(sorted(unsupported))+'. The build stopped before baking repeated vegetation.')
        from native_cook import build as native_build
        return native_build(doc,directory,progress,**native_settings('ajo'))
    if any(p['asset']==MESH for p in doc['added']):
        from native_cook import build as implementation
    else:
        from cook import build as implementation
    return implementation(doc,directory,progress)
