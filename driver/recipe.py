"""Private, non-redistributable driver trials. A delta can still contain game data."""
import hashlib
import json
import math
import re
import struct
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

BUILD = '26756580'
FORMAT = 'contour-private-recipe/1'
# The list is intentionally closed. A package cannot specify a new install identity.
STAGES = {
    'el-habal': ('lidar-83d59aac2cc7', 'El Habal – La Noria', 6.001700),
    'panuco-forward': ('lidar-50fc9107d53d', 'Pánuco – Copala', 13.347335),
    'castle-creek': ('lidar-b757e67b50c8', 'Castle Creek, Arizona', 6.360882),
}
# Zero denotes a literal. Otherwise this is a 1-based stock template, offset, length.
OP = struct.Struct('<III')
BLOCK = 4 * 1024**2
MAX_BYTES = 4 * 1024**3


def require(condition, message='The stage download is damaged or unsupported.'):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_header(row):
    key, title, km = STAGES[row['slug']]
    gates = row['timing_gates_m']
    require(row['format'] == FORMAT and row['game_build'] == BUILD and
            row['stage'] == key and row['level'] == 'ContourLidar'+key[6:] and
            row['title'] == title and row['reverse'] is False and
            type(row['version']) is int and 0 < row['version'] < 1000000)
    require(len(gates) == 4 and all(math.isfinite(v) for v in gates) and
            all(x < y for x, y in zip(gates, gates[1:])) and
            abs((gates[-1]-gates[0])/1000-km) < .001)


def inspect(archive):
    from new_stage_install import _complete, _stem_role
    entries = archive.infolist()
    require(len(entries) == 7 and all(e.filename == e.orig_filename and
            not e.flag_bits & 1 and e.compress_type == ZIP_DEFLATED and
            0 < e.file_size <= MAX_BYTES for e in entries))
    require(archive.getinfo('stage.json').file_size <= 65536)
    row = json.loads(archive.read('stage.json'))
    check_header(row)
    files = row['files']
    require(len(files) == 6 and set(archive.namelist()) == set(files) | {'stage.json'})
    _complete(files)
    roles = {}
    for name, info in files.items():
        require(re.fullmatch(r'[a-zA-Z0-9_-]+\.(?:utoc|pak|ucas)', name))
        stem = Path(name).stem
        _stem_role(row['stage'], stem, info['role'])
        roles[stem] = info['role']
        require(type(info['bytes']) is int and info['bytes'] > 0 and
                re.fullmatch('[a-f0-9]{64}', info['sha256']))
    require(sorted(roles.values()) == ['paint', 'world'] and
            sum(f['bytes'] for f in files.values()) <= MAX_BYTES)
    return row


class Templates:
    """Only these known stock packages may be read, always from the user's game."""

    def __init__(self, game, level):
        from host import SOURCE, LEVEL, BAKED
        from native import path_name
        from native_foliage import SOURCE as foliage
        from stagegen.build.rename import level_renamer
        require(game.build == BUILD, 'This stage requires ACR build '+BUILD+'.')
        self.game, self.cache, self.hashes = game, {}, {}
        notes = 'acr/Content/Data/Pacenote/Tables/DT_PacenoteHafrenSouthForward.uasset'
        bulk = LEVEL.replace('.umap', '.ubulk')
        base = LEVEL[:-5]+'/_Generated_/'
        self.sources = [foliage, bulk, LEVEL, BAKED, notes] + sorted(
            x for x in game.index if x.startswith(base) and x.endswith('.umap'))
        renamer = level_renamer(SOURCE, level)
        special = {path_name(x): '/Game/Stagegen/'+level+'/'+path_name(x)[6:]
                   for x in (BAKED, notes)}

        def rename(value):
            name, dot, tail = value.partition('.')
            return special[name]+dot+tail if name in special else renamer(value)

        self.rename = rename
        self.ids = {'acr/Content/'+rename(path_name(src))[6:]+Path(src).suffix: i
                    for i, src in enumerate(self.sources, 1) if i > 1}

    def get(self, number):
        from stagegen.build.rename import rename_package
        require(1 <= number <= len(self.sources))
        if number not in self.cache:
            raw = self.game.read(self.sources[number-1])
            self.cache[number] = raw if number <= 2 else rename_package(raw, self.rename)
            self.hashes[str(number)] = digest(self.cache[number])
        return self.cache[number]


def assemble(stream, target, record, templates, expected):
    """Decode bounded instructions directly into a fresh, non-mounted file."""
    total = 0
    checksum = hashlib.sha256()
    for _ in range(1500000):
        header = stream.read(OP.size)
        if not header:
            break
        require(len(header) == OP.size)
        source, offset, size = OP.unpack(header)
        require(size and total + size <= record['bytes'])
        if source:
            template = templates.get(source)
            require(expected[str(source)] == templates.hashes[str(source)] and
                    offset + size <= len(template), 'The game files do not match this stage.')
            block = memoryview(template)[offset:offset+size]
        else:
            require(offset == 0 and size <= BLOCK)
            block = stream.read(size)
            require(len(block) == size)
        target.write(block)
        checksum.update(block)
        total += size
    else:
        raise ValueError('Too many assembly steps.')
    require(total == record['bytes'] and checksum.hexdigest() == record['sha256'],
            'Reconstructed stage failed verification. The game has not been changed.')


def reconstruct(path, folder, game, only=None):
    with ZipFile(path) as archive:
        row = inspect(archive)
        templates = Templates(game, row['level'])
        if only is not None:
            require(set(only) <= row['files'].keys())
        for name, info in row['files'].items():
            if only is not None and name not in only:
                continue
            with archive.open(name) as src, (folder/name).open('xb') as out:
                assemble(src, out, info, templates, row['templates'])
        if only is None:
            # Some compared templates contribute no unchanged exports.
            for key in row['templates']:
                templates.get(int(key))
            require(templates.hashes == row['templates'])
    return row
