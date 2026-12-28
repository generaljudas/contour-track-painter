"""Versioned, atomic project storage shared by desktop and automation."""
import contextlib
import json
import msvcrt
import time
from painter import blank, packed, project_path, read, validate, write_atomic
from scene import fingerprint

@contextlib.contextmanager
def locked(key, allow_new=False):
    from painter import DATA
    from imported_track import is_imported
    if key=='__workflows__':file=DATA/'workflows'/'.workflow-lock'
    elif key=='__sketches__':file=DATA/'sketches'/'.sketch-lock'
    elif allow_new and is_imported(key):file=DATA/'projects'/(key+'.trackpaint.json')
    else:file=project_path(key)
    file.parent.mkdir(parents=True,exist_ok=True)
    with file.with_suffix(".lock").open("a+b") as handle:
        handle.seek(0)
        handle.write(b"\0");handle.flush();handle.seek(0)
        deadline=time.monotonic()+10
        while True:
            try:
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                break
            except OSError:
                if time.monotonic()>deadline:raise ValueError("Project is busy. Retry shortly.")
                time.sleep(.05)
        try:yield file
        finally:
            handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)

def current(key):
    from collaboration import recover_pending
    recover_pending(key)
    f=project_path(key)
    doc=read(f) if f.exists() else blank(key)
    validate(doc)
    return doc

def get(key):
    with locked(key):
        doc=current(key)
        return {"project":doc,"revision":fingerprint(doc)}

def save(doc,expected):
    validate(doc)
    with locked(doc["stage"]) as f:
        old=current(doc["stage"])
        if fingerprint(old)!=expected:
            raise ValueError("REVISION_CONFLICT: saved project changed. Read it again before applying edits.")
        if f.exists():write_atomic(f.with_suffix(".previous.json"),f.read_bytes())
        write_atomic(f,packed(doc))
        return {"revision":fingerprint(doc),"project":doc}

