"""Desktop request handler. The browser window and Python communicate over stdio."""
import os
import shutil
from pathlib import Path
import base64
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,parse_qs
from math import radians

from painter import blank,catalog,jobs,locks,packed,project_path,read,scene_export,start_build,thumb_slots,thumbnail,track,validate
from assets import cached_thumbnail, preview_info
# Load the fitter's native SciPy modules before Windows blocks on stdin.
# Loading them from the first mesh request can stall the desktop worker.
from driver_preview import request as driver_request
if not shutil.which("node"):
    node=Path(sys.base_prefix).parent/"node"/"bin"
    os.environ["PATH"]=str(node)+os.pathsep+os.environ.get("PATH","")
wire=sys.stdout
sys.stdout=sys.stderr
output_lock=threading.Lock()
stage_load_lock=threading.Lock()

def preview_args(query):
    return (query['asset'][0], radians(int(query.get('angle', ['0'])[0]) % 360),
            query.get('elevation', ['standard'])[0])

def preview_reply(query, data):
    if query.get('detail') == ['1']:
        # Only the large inspector needs an explanation of the sampled colour.
        return dict(preview_info(data), png=base64.b64encode(data).decode('ascii'))
    return "image/png", data


def reply(method,url,body):
    u=urlsplit(url);q=parse_qs(u.query);key=q.get("key",["elatia"])[0]
    if method=="GET" and u.path.startswith("/api/free-draw/"):
        from free_draw import geometry_folder
        name = u.path[len("/api/free-draw/"):]
        if name not in ('index.html', 'sketch.css', 'geometry.js', 'stage.js', 'road-math.js', 'banking.js',
                        'drive-view.js', 'sketch.js', 'side-view.js', 'ride.js'):
            raise ValueError('Unknown Free Draw asset.')
        kind = {'.html':'text/html', '.css':'text/css', '.js':'text/javascript'}[Path(name).suffix]
        return kind+'; charset=utf-8', (geometry_folder()/name).read_bytes()
    if method=="POST" and u.path=="/api/helper":
        from contour_helper import request
        return request(body)
    if u.path.startswith("/api/driver/"):
        def get_track(identity):
            with stage_load_lock:
                return track(identity)
        return driver_request(method, u.path[12:], q, body, get_track)
    if method=="POST" and u.path=="/api/v1/rpc":
        from automation import rpc
        return rpc(body)
    if method=="GET" and u.path=="/api/project-state":
        from project_store import get
        return get(key)
    if method=="POST" and u.path=="/api/save-versioned":
        from project_store import save
        return save(body["project"],body["expected_revision"])
    if method=="GET":
        if u.path=="/api/catalog":return list(catalog().values())
        if u.path in ("/api/stage","/api/terrain","/api/project"):
            with stage_load_lock:t=track(key)
            if u.path=="/api/stage":
                from application import forest_pavement_available
                return dict(t.info, forest_pavement_available=forest_pavement_available())
            if u.path=="/api/terrain":return "application/octet-stream",t.geometry
            f=project_path(key)
            with locks:d=read(f) if f.is_file() else blank(key)
            validate(d);return d
        if u.path=="/api/thumb":
            with thumb_slots:return preview_reply(q, thumbnail(*preview_args(q)))
        if u.path=="/api/job":
            with locks:return dict(jobs[q["id"][0]])
    if method=="POST":
        if u.path=="/api/validate":validate(body);return {"valid":True}
        if u.path=="/api/save":
            raise ValueError("Reopen the editor to enable revision-protected saves.")
        if u.path=="/api/scene":return scene_export(body)
        if u.path=="/api/build":return start_build(body)
        if u.path=="/api/reveal":
            from os import startfile
            job=jobs[body["id"]]
            if job["status"]!="done":raise ValueError("Build is not ready.")
            startfile(job["folder"]);return {"opened":True}
    raise ValueError("Unknown editor action.")

def handle(msg, previews=None, body_data=b''):
    try:
        url=urlsplit(msg["url"])
        if previews is not None and msg["method"]=="GET" and url.path=="/api/thumb":
            query = parse_qs(url.query)
            data=cached_thumbnail(*preview_args(query))
            if data is None:
                previews.submit(handle,msg)
                return
            result=preview_reply(query, data)
        else:
            body=json.loads(body_data) if body_data else msg.get("body")
            result=reply(msg["method"],msg["url"],body)
        kind,data=result if isinstance(result,tuple) else ("application/json",packed(result))
        status=200
    except Exception as exc:
        kind,data,status="application/json",packed({"error":str(exc) or type(exc).__name__}),400
    line=packed(dict(id=msg["id"],status=status,kind=kind,data=base64.b64encode(data).decode("ascii")))
    with output_lock:
        wire.buffer.write(line+b"\n");wire.flush()

if __name__=="__main__":
    # Loading FITPACK or the native point-cloud readers for the first time on
    # a request thread can deadlock while this thread waits on Windows stdin.
    import survey_review
    import laspy, lazrs, pyproj
    with ThreadPoolExecutor(max_workers=2) as previews, ThreadPoolExecutor(max_workers=6) as pool:
        for line in sys.stdin.buffer:
            message=json.loads(line)
            size=message.get("body_bytes",0)
            body=sys.stdin.buffer.read(size) if size else b''
            if len(body)!=size:
                break
            pool.submit(handle,message,previews,body)

