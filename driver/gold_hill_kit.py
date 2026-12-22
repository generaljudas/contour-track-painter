"""Subset the verified December 19 stage runtime for the fixed Gold Hill recipe."""
import hashlib
import io
from pathlib import Path
import tarfile
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED

from recipe import require

HERE = Path(__file__).resolve().parent
BASE = '12bc03363e6a7d02f28dc754dceb4469b1a93536665351adc2549aadc911706e'
SITE = 'runtime/python/Lib/site-packages/'


def needed(name):
    # No survey import, projections, GUI toolkit or optional image codecs.
    if name.startswith('runtime/python/DLLs/'):
        return not Path(name).name.startswith(('_test', '_ctypes_test', '_tkinter', 'tcl', 'tk', 'sqlite', '_sqlite'))
    if not name.startswith(SITE):
        return True
    rel = name[len(SITE):]
    if rel.startswith(('laspy', 'lazrs', 'pyproj', 'PIL/_avif', 'PIL/_imagingft', 'PIL/_webp')):
        return False
    parts = rel.split('/')
    if parts[0] == 'scipy' and len(parts) > 2:
        return parts[1] in ('_lib', 'constants', 'linalg', 'sparse', 'spatial', 'special')
    return True


def assemble(base, destination, launcher):
    # Use only the published Castle Creek Setup kit, with no Castle Creek recipe or pins.
    with base.open('rb') as stream:
        require(hashlib.file_digest(stream, 'sha256').hexdigest() == BASE, 'Use the pinned Castle Creek 1.0.14.8 kit.zip.')
    drivers = {'worker.py', 'stage_doctor.py', 'launcher_compat.py', 'menu_audit.py',
               'recipe.py', 'source_recipe.py', 'crowd_banks.py', 'maintenance.py', 'unpack_runtime.py'}
    if launcher:
        drivers.add('launcher_zip.py')
    # The archived base predates installer discovery and runtime isolation.
    refresh = {'application.py', 'bootstrap.py', 'engine/tools/host.py',
               'engine/remixer/stagegen/extract/iostore.py'}
    with (ZipFile(base) as original, ZipFile(destination, 'x', ZIP_DEFLATED, compresslevel=9) as kit,
          tempfile.TemporaryDirectory(dir=destination.parent) as tmp):
        libraries = Path(tmp)/'libraries.tar.xz'
        with tarfile.open(libraries, 'w:xz', preset=6) as archive:
            for name in sorted(original.namelist()):
                if name in drivers or name.startswith('checksums/') or name == 'STAGE-NOTICE.md' or not needed(name):
                    continue
                data = (HERE.parent/'app'/name).read_bytes() if name in refresh else original.read(name)
                if name.startswith((SITE, 'runtime/node/')):
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    archive.addfile(entry, io.BytesIO(data))
                else:
                    kit.writestr(name, data)
        kit.write(libraries, libraries.name, compress_type=ZIP_STORED)
        for name in sorted(drivers | {'checksums/gold-hill.json'}):
            kit.write(HERE/name, name)
        kit.write(HERE/'NOTICE.md', 'STAGE-NOTICE.md')
        layout = 'sample-data/showcases/fencing-cones.layout.json.gz'
        kit.write(HERE.parent/'app'/layout, layout)
        kit.write(HERE.parent/'app/sample-data/README.md', 'sample-data/README.md')
