"""Bounded, ordered placement calculation for the standalone LiDAR cook."""
import ctypes
import os
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from project import locate_placements, scene_export


def available_memory():
    if os.name != 'nt':
        return 0

    class MemoryStatus(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ('total', 'available', 'pagefile', 'available_pagefile', 'virtual',
             'available_virtual', 'extended_virtual')]

    status = MemoryStatus(size=ctypes.sizeof(MemoryStatus))
    return status.available if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) else 0


def worker_count(placements):
    gib = 1024**3
    # Leave memory for the editor, the parent cook and the package writer.
    memory_workers = max(1, (available_memory() - 2*gib) // (gib//2))
    return max(1, min(4, (os.cpu_count() or 1)//2, memory_workers, placements//25_000))


def _locate_batch(stage, rows):
    return list(locate_placements(stage, rows))


def export_for_cook(doc, progress, *, omit_unplaceable=False):
    count = worker_count(len(doc['added']))
    if count == 1:
        progress('Calculating scenery positions.')
        return scene_export(doc, omit_unplaceable=omit_unplaceable), 1

    def locate(stage, rows):
        # Child processes load the authored geometry, not the old installed road.
        from project import track
        stage = getattr(track(stage), 'author_key', stage)
        batch_size = 4096
        with ProcessPoolExecutor(max_workers=count) as pool:
            for start in range(0, len(rows), count*batch_size):
                futures = [
                    pool.submit(_locate_batch, stage, rows[i:i+batch_size])
                    for i in range(start, min(start+count*batch_size, len(rows)), batch_size)
                ]
                for future in futures:
                    yield from future.result()

    progress(f'Calculating scenery positions with {count} workers.')
    try:
        return scene_export(doc, locate=locate, omit_unplaceable=omit_unplaceable), count
    except (BrokenProcessPool, OSError, MemoryError):
        progress('Retrying scenery positions with one worker.')
        return scene_export(doc, omit_unplaceable=omit_unplaceable), 1
