"""Colour balance on the generated forest world, after automatic exposure."""
import re
import struct

from stagegen.build.writers import _hdr_for
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.unversioned import Reader
from stagegen.extract.zen import Package

# Build 26756580, FPostProcessSettings. Leave the weather-driven exposure,
# white balance, sun, sky, and all precomputed lighting references alone.
GAIN = (0.895, 0.861, 0.816)
CONTRAST = 1.072
_FLAGS = [30, 40, 41, 42, 65, 67, 74, 77, 78, 80, 81, 84, 98, 104, 107, 108,
          110, 123, 125, 126, 188, 189, 192, 196, 214]
_VALUES = [284, 314, 315, 338, 348, 358, 370, 371, 383, 391, 393, 402, 415,
           417, 419, 461, 462, 504]
_ZERO = [321, 389]
# Override flags (4 and 6) and FVector4 values (258 and 260) come before
# every existing flag and value respectively. Never replace unrelated fields.
_FIELDS = [4, 6, *_FLAGS, 258, 260, *_VALUES]


def _graded(body, pavement=False):
    r = Reader(body)
    if r.header_full() != ([0, 7, 39, 47], [38]):
        raise ValueError('Unexpected forest post process component.')
    start = r.p
    fields, zeros = r.header_full()
    contrast, gain = (1.05, (.867, .868, .852)) if pavement else (CONTRAST, GAIN)
    settings = struct.pack('<8d', 1., 1., 1., contrast, *gain, 1.)
    if zeros != _ZERO or fields not in (_FLAGS+_VALUES, _FIELDS):
        raise ValueError('Unexpected forest post process settings.')
    if fields == _FIELDS and r.raw(2) != b'\x01\x01':
        raise ValueError('Unexpected forest colour flags.')
    flags = r.raw(len(_FLAGS))
    if flags != bytes([1])*len(_FLAGS):
        raise ValueError('Unexpected forest post process overrides.')
    if fields == _FIELDS and r.raw(len(settings)) != settings:
        raise ValueError('Unexpected existing forest colour settings.')
    if len(body)-r.p != 123:
        raise ValueError('Unexpected forest post process payload.')
    return body[:start]+_hdr_for(_FIELDS, _ZERO)+b'\x01\x01'+flags+settings+body[r.p:]


def apply(raw, build, *, pavement=False):
    """Adjust only the existing unbound component on a local LiDAR stage."""
    from native import export_index
    from sand_transition import _sun, isolate_sky

    p = Package(raw)
    if build != '26756580' or not re.fullmatch(r'/Game/Levels/ContourLidar[0-9a-f]{12}', p.name):
        raise ValueError('Unsupported forest lighting host.')
    if _sun(p)[-1] or isolate_sky(raw, build) != raw:
        raise ValueError('Isolate the donor lighting before adjusting the forest.')
    index = export_index(p, 'PostProcess')
    export = p.exports[index]
    if (export.class_index != 0x474E6F862B9CF61A or not 0 <= export.outer < len(p.exports)
            or not p.exports[export.outer].name.startswith('BC_DMSky_Candidate_C_')):
        raise ValueError('Unexpected forest sky component.')
    before = p.export_bytes(export)
    body = _graded(before, pavement)
    if body == before:
        return raw
    result = rewrite_package(p, {index: body})
    saved = Package(result)
    if (saved.imported_package_names() != p.imported_package_names()
            or len(saved.exports) != len(p.exports) or _graded(body, pavement) != body
            or any(saved.export_bytes(saved.exports[i]) != (body if i == index else p.export_bytes(e))
                   for i, e in enumerate(p.exports))):
        raise ValueError('Forest light balance failed readback.')
    return result
