"""Version 1 automation API, usable as an import, CLI or JSON-RPC stdio service."""
import argparse
import json
import math
import os
import random
import sys
import time
import uuid
from pathlib import Path

if not __import__("shutil").which("node"):
    os.environ["PATH"]=str(Path(sys.base_prefix).parent/"node/bin")+os.pathsep+os.environ.get("PATH","")
from project import STAGES, catalog, scene_export, track, validate
from project_store import get, save
from painter import DATA, jobs, locks, packed, read, start_build

METHODS={
 "wizard.memory.get":"Read the local Wizard brief for scope {sketch, revision}, {stage} or {stage, draft}.",
 "wizard.memory.save":"Save a local Wizard brief using scope, expected version and records. Empty records clear it.",
 "collaboration.export":"Export shared authoring data and a common merge base. Required project; optional author. Never builds or installs.",
 "collaboration.inspect":"Validate a shared project and exact track compatibility. Required bundle.",
 "collaboration.open":"Open a portable shared track without replacing existing work. Required bundle.",
 "collaboration.target":"Open a selected target draft with a recovery checkpoint. Required bundle; expected_revision for replacing the current saved painting.",
 "collaboration.preview":"Review how many source placements will be added, match or differ. Existing target placements and settings are retained. Required bundle and project.",
 "collaboration.apply":"Add missing source placements in one operation with recovery and stale-save protection. Required bundle and expected_revision.",
 "survey.open":"Preview ground paths or a starter id. Set assist=true for diagnostics, browse=auto for large surveys. Returns a temporary session.",
 "survey.overview":"Continue indexing a survey opened with browse, or recall its navigation image.",
 "survey.map_detail":"Read a sharper navigation image within overview bounds. Does not change the guide or active ground.",
 "survey.search_area":"Scout a box in an open survey overview without changing the current work area. Returns local pixel guides.",
 "survey.preview_area":"Preview terrain in a box, with optional trace and local route_pixels. Apply its revision with survey.use_ground.",
 "survey.open_area":"Load a selected box at native detail. Replaces the workspace on success and returns a new token.",
 "survey.prepare_ground":"Preview a supported conversion with token and optional height_unit (9001, 9002 or 9003), or recheck a classified cloud with grid_m and measured_only.",
 "survey.use_ground":"Use the exact prepared ground revision in the transient session. Returns a new token.",
 "survey.suggest_road":"Propose editable guides using the active ground, optional visible pixel bounds, route_pixels, snap_m and width_m. Read only.",
 "survey.inspect_line":"Check current route_pixels and width_m for gaps and possible overlaps, without fitting or creating a project.",
 "survey.inspect_guide":"Inspect a local GPX path for this survey token and offer separate continuous guide sections. Read only.",
 "survey.guide":"Read one local GPX track or route into the open survey's pixel coordinates.",
 "survey.fit":"Fit route_pixels on the confirmed LiDAR ground and preview the measured road.",
 "survey.create":"Open the reviewed trim, scale, direction and selected dip repairs as a new full route.",
 "survey.close":"Discard the temporary survey session.",
 "source.inspect":"Inspect a required local LiDAR-derived projected-metre ground GeoTIFF and return a preview. Required path.",
 "loading_photo.import":"Read a local PNG, JPEG or WebP. Required path. Returns the portable loading_photo field to save with a LiDAR draft.",
 "stage.create_sample":"Create an independent project using the bundled Gold Hill Road survey sample.",
 "showcase.list":"List full showcase projects and timed distances.",
 "showcase.open":"Open a showcase draft. Required id and editable (true makes a new independent copy).",
 "stage.starters":"List the bundled, ready-to-paint starter tracks.",
 "stage.create_starter":"Create an independent project from a bundled starter track. Required id.",
 "stage.create":"Create an independent LiDAR stage. Required path, name, route_pixels, lidar_confirmed true. Optional width_m, mode (test/full). Does not build or install.",
 "sketch.list":"List manually saved Free Draw drawings in this workspace.",
 "sketch.get":"Read a saved sketch by id.",
 "sketch.save":"Save sketch JSON text, name and optional style (forest or desert). Supply both id and expected_revision to update.",
 "stage.review_verges":"Compare current and regenerated Free Draw verges. Required stage. No edits.",
 "stage.sketch_target":"Return an eligible local Free Draw installation for this stage or null.",
 "stage.get_sketch":"Read the original Free Draw control points and profiles. Required stage. No edits.",
 "stage.create_sketch":"Create an independent authored Free Draw stage. Required sketch (JSON text) and name. Does not build or install.",
 "guide.status":"Check whether the first-track guide was permanently dismissed for this user.",
 "guide.dismiss":"Permanently dismiss the first-track guide for this user, across workspaces.",
 "api.describe":"List available methods and input fields.",
 "stage.archive":"Delete or restore personal tracks in the editor. Required stages (IDs) and deleted (boolean). No game changes.",
 "stage.browse":"List editable tracks by name and ID with the saved painting's modification time in Unix seconds, without loading surveys.",
 "stage.list":"Return stage identifiers, names and survey lengths. editor hides official stages unless include_official is true.",
 "far_away.prepare_imperial":"Fetch or verify the fixed 390 MB USGS Imperial survey. No parameters.",
 "far_away.presets":"List automatic 360-degree LiDAR backgrounds and legacy single-mountain placement controls.",
 "stage.geometry":"Return road centre, right vector, width and station samples. Required stage. Optional from_m, to_m, step.",
 "project.summary":"Return saved edit counts and station coverage without the full document. Required stage.",
 "performance.inspect":"Read-only inventory of baseline scenery, painted assets, and native versus baked build paths. Required stage, or project for a fixed snapshot. Counts are not measured FPS.",
 "asset.search":"Search local assets by query, group, featured, offset and limit.",
 "asset.ecosystem":"List installed assets by optional style (forest_pavement, forest_gravel or desert_gravel). Omit style for the original Wales collection.",
 "project.get":"Return the current saved project and its revision. Required stage.",
 "project.validate":"Validate a project without saving. Required project.",
 "dressing.preview":"Preview the installed or planned stage dressing for a project without saving or building. Required project.",
 "project.patch":"Atomically update a painting. Required stage and expected_revision. Optional add, remove, delete_added, road_texture_width_m, pavement (true for Welsh Forest pavement or false to revert to gravel), stage_dressing (density, tape and officials, or null to turn off).",
 "project.paint":"Generate a deterministic brush stroke. Required stage, asset, points, expected_revision. Optional radius, density, randomness, scale, seed, commit (default false).",
 "greece_fill.start":"Generate Desert Gravel v2 or pass forest=true for Welsh Forest on a full LiDAR track. Add pavement=true and the draft's stage_dressing settings for paved forest clearance. Required stage and surveyed revision. Optional landmarks (mode, seed, families) with manual_items and road_texture_width_m. Use a persistent API session.",
 "greece_fill.remix":"Try another landmark layout from the original planting of a ready landmark job. Pass id, landmarks and optional keep (current site group IDs), then use the new id.",
 "greece_fill.status":"Read progress, the matching far_away landscape and the finished placement count. Required id.",
 "greece_fill.page":"Fetch a page of generated placements. Required id and offset. Does not save.",
 "greece_fill.close":"Release an autofill job and its placement data. Required id.",
 "scene.export":"Return the complete builder scene. Supply stage or project.",
 "draft.copy_original":"Open a maintained draft on a separate stage. Required stage, id, expected_revision.",
 "draft.create":"Save current painting and an immutable named draft. Required project, expected_revision. Optional name. Does not build or install.",
 "draft.replace":"Update an existing named draft and archive its previous version for recovery. Required project, expected_revision, id, expected_draft_revision.",
 "draft.list":"List named saved drafts. Required stage. Optional limit.",
 "draft.browse":"List draft summaries with route names, up to 200 per stage. Optional include_official adds protected showcases.",
 "draft.get":"Read an immutable draft. Required stage, id.",
 "draft.rename":"Rename a draft without changing its painting. Required stage, id, name.",
 "draft.trash":"Move a draft to recoverable deleted drafts. Required stage, id.",
 "draft.trashed":"List recoverable deleted drafts. Required stage.",
 "draft.untrash":"Restore a deleted draft. Required stage, id.",
 "draft.delete_trashed":"Permanently delete one recovery draft. Required stage, id. Cannot be undone.",
 "draft.restore":"Open a saved draft, preserving current painting as a recovery draft. Required stage, id, expected_revision.",
 "stage.version":"Verify one active stage against its approved plan and installed file hashes. Required stage.",
 "camber.preview":"Read unbanked cross-sections for a full Forward gravel draft. Required stage and revision.",
 "camber.list":"List installed Forward roads. Optional stage matches an editable showcase copy.",
 "camber.open":"Read the installed cross-sections and saved camber. Required stage. Optional verify_plan checks the installed meshes and collision.",
 "camber.save":"Save edits in metres from the start. Required stage, parent, revision, edits.",
 "camber.build":"Freeze a saved camber revision for workflow.install. Required stage, parent, revision.",
 "workflow.start":"Build one immutable draft and prepare its installation plan. Required stage, draft_id. Optional omit_from reuses a placement error from the same draft revision and omits unplaceable scenery from this build. Does not install.",
 "workflow.status":"Read durable build/install status and exact plan. Required id.",
 "workflow.list":"List recent draft build/install jobs. Optional stage, limit.",
 "workflow.active":"Check whether a build or installation is running in this workspace.",
 "workflow.reveal":"Open built files in File Explorer. Required id.",
 "releases.open":"Open the public Contour GitHub Releases page in the browser.",
 "releases.download":"Get a verified public stage ZIP in Downloads. Required key. No installation.",
 "workflow.install":"Install a ready build after explicit review of its exact plan. Required id, approval (displayed plan_id). Requires ACR closed. Does not change current painting.",
 "build.start":"Start a durable build from saved painting. Required stage. Optional expected_revision, representation (auto default, baked, native-hism-experimental, native-green-experimental). Green experiment is offline-only until separately verified in game.",
 "build.list":"List completed builds and their output folders. Optional stage and limit.",
 "build.status":"Return a build status. Required id.",
 "build.wait":"Wait for a build. Required id. Optional timeout_seconds (default 60).",
 "install.plan":"Verify a completed build and return its exact game installation plan. Required folder.",
 "install.apply":"Apply an explicitly approved plan with ACR closed. Required file and approval.",
 "install.restore":"Restore a plan with intact local recovery files. For retired builds use GitHub Releases or a saved draft."
}

def emit_job(id_,record):
    directory=DATA/"jobs";directory.mkdir(parents=True,exist_ok=True)
    from painter import write_atomic
    write_atomic(directory/(id_+".json"),packed(record))

def start_durable(key,expected=None,representation="auto"):
    if representation not in ("auto","baked","native-hism-experimental","native-green-experimental"):raise ValueError("Unknown build representation.")
    from imported_track import is_imported
    if is_imported(key) and representation!='auto':raise ValueError('Imported LiDAR stages use the validated native build path. Choose auto.')
    snapshot=get(key)
    if expected and expected!=snapshot["revision"]:raise ValueError("REVISION_CONFLICT: project changed before build.")
    # Dedicated worker owns its own immutable snapshot and survives the requesting CLI.
    import subprocess
    id_=uuid.uuid4().hex[:12]
    folder=DATA/"jobs";folder.mkdir(parents=True,exist_ok=True)
    (folder/(id_+".project.json")).write_bytes(packed(snapshot["project"]))
    emit_job(id_,dict(id=id_,status="queued",revision=snapshot["revision"],representation=representation,message="Build queued"))
    with (folder/(id_+".log")).open("ab") as log:
        subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"--worker",id_],
            stdin=subprocess.DEVNULL,stdout=log,stderr=log,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            env={**os.environ,"CONTOUR_DATA":str(DATA)})
    return {"id":id_,"revision":snapshot["revision"]}

def job_status(id_):
    if not isinstance(id_,str) or len(id_)!=12 or any(c not in "0123456789abcdef" for c in id_):raise ValueError("Invalid job ID.")
    return read(DATA/"jobs"/(id_+".json"))

def worker(id_):
    doc=read(DATA/"jobs"/(id_+".project.json"))
    j=start_build(doc,job_status(id_).get("representation","auto"))
    while True:
        with locks:r=dict(jobs[j["id"]])
        emit_job(id_,dict(id=id_,**r))
        if r["status"]!="running":return
        time.sleep(1)

def paint(params):
    snap=get(params["stage"])
    if snap["revision"]!=params["expected_revision"]:raise ValueError("REVISION_CONFLICT: read the project again.")
    doc=snap["project"];asset=catalog()[params["asset"]];t=track(params["stage"])
    pts=params["points"];radius=float(params.get("radius",9));density=float(params.get("density",6))
    randomness=float(params.get("randomness",.65));scale=float(params.get("scale",1))
    if not 0<radius<=45 or not 0<=density<=100 or not 0<=randomness<=1 or not .05<=scale<=10:
        raise ValueError("Invalid brush controls. Radius uses metres, randomness uses 0..1.")
    if not isinstance(pts,list) or not 1<=len(pts)<=10000 or any(len(p)!=2 or any(not isinstance(v,(int,float)) or not math.isfinite(v) for v in p) for p in pts):
        raise ValueError("points must contain finite [x,y] survey coordinates.")
    seed=params.get("seed",731905);rng=random.Random(seed)
    samples=[pts[0]]
    fence=asset["group"]=="Fences";ground=asset["group"]=="Terrain"
    spacing=10/max(.1,density) if fence else max(.5,radius*.35)
    for a,b in zip(pts,pts[1:]):
        length=math.dist(a,b)
        for i in range(1,math.ceil(length/spacing)+1):
            u=min(i*spacing/max(length,1e-8),1);samples.append([a[0]+u*(b[0]-a[0]),a[1]+u*(b[1]-a[1])])
    additions=[];visited=set();rejected=0
    for n,(x,y) in enumerate(samples):
        step=max(1,radius/3) if ground else math.sqrt(100/max(.01,density))
        candidates=[(x,y,0)] if fence else []
        if not fence:
            for ix in range(math.floor((x-radius)/step)-1,math.ceil((x+radius)/step)+1):
                for iy in range(math.floor((y-radius)/step)-1,math.ceil((y+radius)/step)+1):
                    cell=(ix,iy)
                    if cell in visited:continue
                    local=random.Random(f"{seed}/{ix}/{iy}")
                    xx=(ix+.5+(local.random()-.5)*randomness)*step
                    yy=(iy+.5+(local.random()-.5)*randomness)*step
                    if math.hypot(xx-x,yy-y)>radius:continue
                    visited.add(cell)
                    if ground and local.random()*100>density:continue
                    candidates.append((xx,yy,local.random()*math.tau*randomness))
        for xx,yy,angle in candidates:
            if density==0:continue
            station,offset,clear,hit=t.anchor(xx,yy)
            window=t.info.get('test_window')
            if hit is None or clear<(.0 if ground else 1.0) or (window and not window['from_m']<=station<=window['to_m']):
                rejected+=1;continue
            if fence and len(samples)>1:
                prev=samples[max(0,n-1)];next_=samples[min(len(samples)-1,n+1)]
                angle=math.atan2(next_[1]-prev[1],next_[0]-prev[0])-math.pi/2
                angle+=(rng.random()-.5)*randomness*.2
            identity=f"api/{seed}/{len(doc['added'])}/{xx:.6f}/{yy:.6f}/{params['asset']}"
            id_="paint-"+uuid.uuid5(uuid.NAMESPACE_URL,identity).hex
            additions.append(dict(id=id_,asset=params["asset"],x=xx,y=yy,angle=angle,
                scale=scale*(1+(rng.random()-.5)*randomness*.3),radius=step*.8 if ground else radius))
    known={p["id"] for p in doc["added"]}
    additions=[p for p in additions if p["id"] not in known]
    doc["added"].extend(additions);validate(doc)
    result={"added":len(additions),"rejected":rejected,"project":doc,"base_revision":snap["revision"]}
    if params.get("commit",False):result.update(save(doc,params["expected_revision"]))
    return result

def dispatch(method,p=None):
    p=p or {}
    if method.startswith('greece_fill.'):
        import greece_fill_jobs
        action=method.split('.',1)[1]
        if action=='start':return greece_fill_jobs.start(
            p['stage'], p['revision'], imperial=p.get('imperial', False), forest=p.get('forest', False),
            pavement=p.get('pavement', False), stage_dressing=p.get('stage_dressing'), manual=p.get('manual', []),
            wildshift_seed=p.get('wildshift_seed'), wildshift_history=p.get('wildshift_history', ()),
            landmarks=p.get('landmarks'),manual_items=p.get('manual_items', []),
            road_texture_width_m=p.get('road_texture_width_m'))
        if action=='remix':return greece_fill_jobs.remix(p['id'],p['landmarks'],p.get('keep',()))
        if action=='status':return greece_fill_jobs.status(p['id'])
        if action=='page':return greece_fill_jobs.page(p['id'],p['offset'])
        if action=='close':return greece_fill_jobs.close(p['id'])
        raise ValueError('Unknown Greece Soft Fill action.')
    if method.startswith('collaboration.'):
        import collaboration
        action=method.split('.',1)[1]
        if action=='export':return collaboration.export(p['project'],p.get('author',''))
        if action=='inspect':return collaboration.inspect(p['bundle'])
        if action=='open':return collaboration.open_shared(p['bundle'])
        if action=='target':return collaboration.open_target(p['bundle'],p.get('expected_revision'))
        if action=='preview':return collaboration.preview(p['bundle'],p['project'],p.get('choices'))
        if action=='apply':return collaboration.apply(p['bundle'],p['expected_revision'],p.get('choices'))
        raise ValueError('Unknown collaboration action.')
    if method=='loading_photo.import':
        from loading_photo import import_photo
        return import_photo(p['path'])
    if method.startswith('survey.'):
        from survey_review import dispatch
        return dispatch(method, p)
    if method=='source.inspect':
        from lidar_import import inspect_file
        return inspect_file(p['path'])
    if method=='stage.create_sample':
        from imported_track import create_sample
        return create_sample()
    if method=='showcase.list':
        from showcases import catalog as showcase_catalog
        return [{k: row[k] for k in ('id','title','reverse','distance_km')} for row in showcase_catalog()]
    if method=='showcase.open':
        from showcases import open_project
        return open_project(p.get('id'), editable=p.get('editable'))
    if method=='stage.starters':
        from imported_track import starter_catalog
        return starter_catalog()
    if method=='stage.create_starter':
        from imported_track import create_starter
        return create_starter(p.get('id'))
    if method=='stage.create':
        from imported_track import create
        return create(p)
    if method in ('wizard.memory.get','wizard.memory.save'):
        from wizard_memory import access
        return access(p, save=method=='wizard.memory.save')
    if method=='sketch.list':
        from free_draw import drawings
        return drawings()
    if method=='sketch.get':
        from free_draw import read_drawing
        return read_drawing(p['id'])
    if method=='sketch.save':
        from free_draw import save_drawing
        return save_drawing(p)
    if method=='stage.review_verges':
        from free_draw import review_verges
        return review_verges(p.get('stage'), p.get('painting'))
    if method=='stage.sketch_target':
        from stage_protection import update_option
        return update_option(p['stage'])
    if method=='stage.get_sketch':
        from free_draw import saved_sketch
        return saved_sketch(p.get('stage'))
    if method=='stage.create_sketch':
        from free_draw import create
        return create(p)
    if method in ("guide.status", "guide.dismiss"):
        from application import PROFILE
        marker=PROFILE/"first-track-guide-dismissed"
        if method=="guide.dismiss":
            PROFILE.mkdir(parents=True,exist_ok=True)
            marker.touch(exist_ok=True)
        return {"dismissed":marker.is_file()}
    if method=="api.describe":
        from application import forest_pavement_available
        enabled = forest_pavement_available()
        methods = METHODS.copy()
        if not enabled:
            methods.update({
                'asset.ecosystem': 'List installed assets by style (forest_gravel or desert_gravel). Omit style for the original Wales collection.',
                'project.patch': 'Update a painting by stage and expected_revision. Optional add, remove, delete_added, road_texture_width_m and stage_dressing.',
                'greece_fill.start': 'Generate Desert Gravel v2 or pass forest=true for Forest Gravel. Requires a full route, stage and surveyed revision. Optional landmarks (mode, seed, families) with manual_items and road_texture_width_m. Use a persistent API session.',
            })
        return dict(api_version=1, methods=methods, forest_pavement_available=enabled,
                    optional_landmark_families=['power'],
                    coordinates="Survey-local metres. Asset IDs are /Game/ paths. Writes require expected_revision.",
                    transport="JSON-RPC 2.0 over stdio or Python dispatch(method, params)")
    if method=="stage.archive":
        from stage_protection import change_archive
        return change_archive(p['stages'], p['deleted'])
    if method=="stage.browse":
        from painter import project_path
        from stage_protection import archived_routes, original_title, policies
        from drafts import _summary, path
        pins = {p['editor_stage']:p for p in policies().values()}
        from project import refresh_stages
        from showcases import RETIRED_REVERSE_KEY, catalog as showcase_catalog
        refresh_stages(STAGES)
        from stage_protection import installation_links, installation_link, sketch_target
        from imported_track import is_imported
        archive = archived_routes()
        manage = p.get('manage') is True
        hidden = {RETIRED_REVERSE_KEY, *(row['key'] for row in showcase_catalog())}
        if not manage:
            hidden.update(archive)
        else:
            links = installation_links()
            targets = {v['editor_stage']: k for k,v in policies().items()}
        rows = []
        for key, stage in STAGES.copy().items():
            if key in hidden:
                continue
            try:
                modified = project_path(key).stat().st_mtime
            except OSError:
                modified = None
            if key in pins:
                pin = pins[key]
                file = path(key, pin['draft_id'])
                draft = _summary(file)
                if (draft['stage'],draft['id']) != (key,pin['draft_id']):
                    raise ValueError('Unexpected protected working draft.')
                rows.append(dict(id=key, name=original_title(draft['name']), modified=file.stat().st_mtime,
                                 drive=dict(id=draft['id'], revision=draft['revision'], baseline=pin['content'][:12])))
            else:
                rows.append(dict(id=key, name=stage[0], modified=modified))
            if manage:
                from drafts import folder
                rows[-1].update(deleted=key in archive,
                                personal=is_imported(key) and key not in pins and key not in targets.values(),
                                drafts=sum(1 for _ in folder(key).glob('*.json')),
                                installation=installation_link(links, targets.get(key, sketch_target(key))))
        return rows
    if method=="stage.list":
        from project import refresh_stages
        from imported_track import is_imported
        refresh_stages(STAGES)
        rows=[]
        installed=None
        if p.get('include_official'):
            from showcases import installation_status
            installed=installation_status()
        for k,v in STAGES.items():
            try:
                info=track(k).info
                if p.get('editor') and info.get('official') and (not p.get('include_official') or not info.get('showcase')):
                    continue
                length=info['length']
            except Exception:
                if is_imported(k):continue
                raise
            row=dict(id=k,name=v[0],style=v[1],length_m=length)
            if p.get('include_official') and info.get('official'):
                row.update(official=True,showcase=info.get('showcase'),installed=installed.get(k,False) if installed is not None else None)
            rows.append(row)
        return rows
    if method=='far_away.prepare_imperial':
        if p:
            raise ValueError('The Imperial survey has a fixed source and destination.')
        from imperial_dunes import prepare
        return prepare()
    if method=='far_away.presets':
        from far_away import PRESETS
        from horizon import PRESETS as SURROUNDS, GREECE_PRESET, IMPERIAL_PRESET, FOREST_PRESET
        return {'surrounds':{k:SURROUNDS[k] for k in (GREECE_PRESET, IMPERIAL_PRESET, FOREST_PRESET)}, 'surround_config':{'preset':'<surround ID>'},
            'presets':PRESETS,'fields':{'side':['left','right'],'distance_m':[400,2500],
            'scale':[.1,1],'station_fraction':[0,1],'height_offset_m':[-300,300]},
            'limitations':'360-degree presets fit imported LiDAR tracks automatically. Legacy controls place one model on prepared stages. Visual-only; appearance, streaming and FPS need an ACR test.'}
    if method=="stage.geometry":
        t=track(p["stage"]);lo=float(p.get("from_m",0));hi=float(p.get("to_m",t.station[-1]));step=max(1,int(p.get("step",1)))
        ids=[i for i,s in enumerate(t.station) if lo<=s<=hi][::step]
        return {"frame":t.road["frame"],"units":"metres","samples":[{"station_m":float(t.station[i]),
            "centre":t.road["centre"][i],"right":t.road["road_right"][i],"width":float(t.width[i])} for i in ids]}
    if method=="project.summary":
        from collections import Counter
        snap=get(p["stage"]);doc=snap["project"];t=track(p["stage"])
        stations=[t.anchor(x["x"],x["y"])[0] for x in doc["added"]]
        return {"stage":p["stage"],"revision":snap["revision"],"added":len(doc["added"]),
            "removed":len(doc["removed"]),"assets":dict(Counter(x["asset"] for x in doc["added"])),
            "station_range_m":[min(stations),max(stations)] if stations else None}
    if method=="asset.ecosystem":
        from ecosystem import collection
        return collection(p.get('style'), catalog())
    if method=="asset.search":
        query=p.get("query","").lower();group=p.get("group");limit=min(200,max(1,int(p.get("limit",30))));offset=max(0,int(p.get("offset",0)))
        rows=[a for a in catalog().values() if a.get('available', True) and (not query or query in (a["name"]+" "+a["path"]).lower()) and (not group or a["group"]==group) and (not p.get("featured") or a["featured"])]
        return {"total":len(rows),"items":rows[offset:offset+limit],"next_offset":offset+limit if len(rows)>offset+limit else None}
    if method=="project.get":return get(p["stage"])
    if method=="performance.inspect":
        from performance_inspect import inspect
        return inspect(p['project'] if 'project' in p else get(p['stage'])['project'])
    if method.startswith('draft.'):
        import drafts
        if method=='draft.copy_original':
            return drafts.copy_original(p['stage'],p['id'],p['expected_revision'])
        if method=='draft.create':return drafts.create(p['project'],p['expected_revision'],p.get('name'))
        if method=='draft.replace':return drafts.replace(p['project'],p['expected_revision'],p['id'],p['expected_draft_revision'])
        if method=='draft.list':return drafts.listing(p['stage'],p.get('limit',50))
        if method=='draft.browse':return drafts.browse(include_official=p.get('include_official',False))
        if method=='draft.get':return drafts.get(p['stage'],p['id'])
        if method=='draft.rename':return drafts.rename(p['stage'],p['id'],p['name'])
        if method=='draft.trash':return drafts.trash(p['stage'],p['id'])
        if method=='draft.trashed':return drafts.trashed(p['stage'])
        if method=='draft.untrash':return drafts.untrash(p['stage'],p['id'])
        if method=='draft.delete_trashed':return drafts.delete_trashed(p['stage'],p['id'])
        if method=='draft.restore':return drafts.restore(p['stage'],p['id'],p['expected_revision'])
    if method=='releases.open':
        from stage_releases import RELEASES
        os.startfile(RELEASES)
        return {'opened':True}
    if method=='releases.download':
        from stage_releases import download
        return download(p['key'])
    if method=='stage.version':
        from stage_version import verify_active
        return verify_active(p['stage'])
    if method.startswith('camber.'):
        import camber
        return camber.dispatch(method, p)
    if method.startswith('workflow.'):
        import workflow
        if method=='workflow.start':return workflow.start(p['stage'],p['draft_id'],omit_from=p.get('omit_from'))
        if method=='workflow.status':return workflow.status(p['id'])
        if method=='workflow.active':return any(job['status'] in workflow.ACTIVE for job in workflow.listing(limit=50))
        if method=='workflow.list':
            rows = workflow.listing(p.get('stage'), p.get('limit', 10))
            from stage_protection import policies, target
            if p.get('stage') and target(p['stage']) in policies():
                rows = [j for j in rows if j.get('target_stage') or 'camber' in j]
            if any(j['status']=='installed' and j['stage'].startswith('lidar-') for j in rows):
                from stage_management import registry
                try:
                    registrations = registry()['stages']
                except (ValueError, OSError, KeyError):
                    registrations = {}
                for j in rows:
                    if j['status']=='installed' and j['stage'].startswith('lidar-'):
                        current = registrations.get(j.get('target_stage', j['stage']), {})
                        j['superseded'] = (current.get('state') != 'installed' or
                                           current.get('source') != j.get('folder'))
            for job in rows:
                if job['status']=='ready' and job['stage'].startswith('lidar-'):
                    job['requires_rebuild'] = workflow.requires_rebuild(job)
            return rows
        if method=='workflow.install':return workflow.install(p['id'],p['approval'],p.get('replace_content'))
        if method=='workflow.reveal':
            row=workflow.status(p['id']);folder=Path(row['folder']).resolve(strict=True)
            if folder.parent!=(DATA/'builds').resolve():raise ValueError('Unexpected output folder.')
            os.startfile(folder);return {'opened':True}
    if method=="project.validate":validate(p["project"]);return {"valid":True}
    if method=="dressing.preview":
        from dressing_layout import preview
        return preview(p['project'])
    if method=="project.paint":return paint(p)
    if method=="project.patch":
        snap=get(p["stage"]);doc=snap["project"]
        if snap["revision"]!=p["expected_revision"]:raise ValueError("REVISION_CONFLICT: read the project again.")
        if 'pavement' in p:
            if type(p['pavement']) is not bool:
                raise ValueError('The pavement option must be a boolean.')
            if p['pavement']:
                from horizon import FOREST_PRESET
                doc.update(pavement=True, far_away={'preset':FOREST_PRESET}, road_texture_width_m=0)
            elif doc.pop('pavement', None):
                doc['road_texture_width_m']=1.2
        if 'road_texture_width_m' in p:doc['road_texture_width_m']=p['road_texture_width_m']
        if 'stage_dressing' in p:doc['stage_dressing']=p['stage_dressing']
        delete=set(p.get("delete_added",[]));doc["added"]=[x for x in doc["added"] if x["id"] not in delete]
        doc["added"].extend(p.get("add",[]));doc["removed"]=list(dict.fromkeys(doc["removed"]+p.get("remove",[])))
        return save(doc,p["expected_revision"])
    if method=="scene.export":return scene_export(p["project"] if "project" in p else get(p["stage"])["project"])
    if method=="build.start":return start_durable(p["stage"],p.get("expected_revision"),p.get("representation","auto"))
    if method=="build.list":
        rows=[]
        for folder in sorted((DATA/"builds").glob("*"),key=lambda f:f.stat().st_mtime,reverse=True):
            audit_file=folder/"audit.json"
            if not audit_file.is_file():continue
            audit=read(audit_file)
            if p.get("stage") and p["stage"]!=audit["stage"]:continue
            rows.append({"folder":str(folder),"stage":audit["stage"],"changes":audit["changes"],
                         "chunks":len(audit["chunks"]),"revision":audit["revision"]})
            if len(rows)>=max(1,min(100,int(p.get("limit",20)))):break
        return rows
    if method=="build.status":return job_status(p["id"])
    if method=="install.plan":
        from install_plan import prepare
        return prepare(p["folder"])
    if method=="install.apply":
        from install_plan import apply
        return apply(p["file"],p["approval"],replace_content=p.get('replace_content'))
    if method=="install.restore":
        from install_plan import restore
        return restore(p["file"],p["approval"])
    if method=="build.wait":
        deadline=time.monotonic()+max(0,min(60,float(p.get("timeout_seconds",60))))
        while True:
            record=job_status(p["id"])
            if record["status"] not in ("queued","running") or time.monotonic()>=deadline:return record
            time.sleep(.5)
    raise ValueError("Unknown API method: "+method)

def rpc(request):
    id_=request.get("id")
    try:
        if request.get("jsonrpc")!="2.0":raise ValueError("Expected JSON-RPC 2.0.")
        result=dispatch(request["method"],request.get("params"))
        return {"jsonrpc":"2.0","id":id_,"result":result}
    except Exception as e:
        code=-32009 if "REVISION_CONFLICT" in str(e) else -32000
        return {"jsonrpc":"2.0","id":id_,"error":{"code":code,"message":str(e)}}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method",nargs="?",default="api.describe")
    parser.add_argument("--params",help="Path to a JSON parameters file")
    parser.add_argument("--stdio",action="store_true")
    parser.add_argument("--worker",help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.worker:return worker(args.worker)
    if args.stdio:
        for line in sys.stdin:
            try:reply=rpc(json.loads(line))
            except Exception as e:reply={"jsonrpc":"2.0","id":None,"error":{"code":-32700,"message":str(e)}}
            print(json.dumps(reply,separators=(",",":"),allow_nan=False),flush=True)
    else:
        try:
            result=dispatch(args.method,read(Path(args.params)) if args.params else {})
            print(json.dumps(result,separators=(",",":"),allow_nan=False))
        except Exception as e:
            print(json.dumps({"error":str(e)}));raise SystemExit(1)

if __name__=="__main__":main()

