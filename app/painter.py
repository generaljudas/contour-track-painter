"""Local project storage and background native builds."""
import json
import os
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path

from project import APP, STAGES, blank, catalog, read, scene_export, track, validate
from assets import thumbnail

DATA=Path(os.environ.get("CONTOUR_DATA",str(APP/"local"))).resolve()
locks=threading.RLock()
thumb_slots=threading.BoundedSemaphore(2)
jobs={}
active=None

def packed(obj):
    return json.dumps(obj,separators=(",",":"),allow_nan=False).encode()

def write_atomic(path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(payload);tmp.flush();os.fsync(tmp.fileno())
    try:
        for attempt in range(40):
            try:
                os.replace(tmp.name,path)
                break
            except PermissionError:
                if attempt==39:raise
                time.sleep(.05)
    finally:Path(tmp.name).unlink(missing_ok=True)

def project_path(key):
    from project import refresh_stages
    if key not in STAGES:refresh_stages(STAGES)
    if key not in STAGES:raise ValueError("Unknown stage.")
    return DATA/"projects"/(key+".trackpaint.json")

def start_build(doc,representation="auto"):
    global active
    if representation not in ("auto","baked","native-hism-experimental","native-green-experimental"):raise ValueError("Unknown build representation.")
    validate(doc)
    from imported_track import is_imported
    if is_imported(doc['stage']) and representation!='auto':raise ValueError('Imported LiDAR stages use the validated native build path. Choose auto.')
    with locks:
        if active:raise ValueError("Another build is still running.")
        id_=uuid.uuid4().hex[:12];active=id_;jobs[id_]={"status":"running","message":"Starting build…"}
    def run():
        global active
        parent=DATA/"builds";parent.mkdir(parents=True,exist_ok=True)
        tmp=Path(tempfile.mkdtemp(dir=parent,prefix=".working-"));dest=parent/(doc["stage"]+"-"+id_)
        def progress(s):
            with locks:jobs[id_]["message"]=s
        try:
            if representation=="auto":
                from build_modes import build
            elif representation=="native-green-experimental":
                from native_cook import build as native_build
                def build(doc,directory,progress):return native_build(doc,directory,progress,experimental_green=True)
            elif representation=="native-hism-experimental":
                from native_cook import build
            else:
                from cook import build
            audit=build(doc,tmp,progress)
            (tmp/"audit.json").write_bytes(packed(audit));(tmp/"project.trackpaint.json").write_bytes(packed(doc))
            tmp.rename(dest)
            with locks:jobs[id_]={"status":"done","message":f"Built and verified {len(audit['chunks'])} package chunks. {audit['terrain_faces']} terrain faces painted.\n\n"+str(dest),"folder":str(dest)}
        except Exception as e:
            import traceback
            traceback.print_exc()
            with locks:jobs[id_]={"status":"error","message":str(e) or type(e).__name__}
        finally:
            if tmp.is_dir():shutil.rmtree(tmp)
            with locks:active=None
    threading.Thread(target=run,daemon=True).start()
    return {"id":id_}

