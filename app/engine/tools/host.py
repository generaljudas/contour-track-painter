"""Read-only access to the installed Steam build. Only selected package payloads are decoded."""
import base64
import os
import hashlib
import json
import re
import struct
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = Path(os.environ.get('CONTOUR_DATA', str(ROOT / '.local'))) / 'engine-state'
LOCAL.mkdir(parents=True,exist_ok=True)
RESEARCH = LOCAL / 'research'
REMIX = ROOT / 'remixer'
PIN = '36bb09ed3487b1b52a5954679dfe27072a34e3c9'
SOURCE = 'WalesS4HafrenSouth'
FORWARD = '22VG0QIP9ATUQI633K86KWPFP'
LEVEL = f'acr/Content/Levels/{SOURCE}.umap'
CELL = f'acr/Content/Levels/{SOURCE}/_Generated_/{FORWARD}.umap'
BAKED = f'acr/Content/Environments/{SOURCE}/DataAssets/DA_{SOURCE}BakedData.uasset'


def discover():
    selected=os.environ.get('CONTOUR_GAME_ROOT')
    if selected:
        from bootstrap import game_info
        info=game_info(selected)
        return info['build'], Path(info['game'])/'acr/Content/Paks'
    if os.environ.get('CONTOUR_SETUP_STOCK_ONLY') == '1':
        raise RuntimeError('Stage Setup must select a validated Steam installation first.')
    import winreg
    roots = []
    for hive, key, value in [(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                             (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')]:
        try:
            with winreg.OpenKey(hive, key) as handle:
                roots.append(Path(winreg.QueryValueEx(handle, value)[0]))
        except OSError:
            continue
    for root in list(roots):
        vdf = root / 'steamapps/libraryfolders.vdf'
        if vdf.is_file():
            roots.extend(Path(p.replace(chr(92)*2, chr(92))) for p in
                         re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(encoding='utf-8-sig')))
    for root in dict.fromkeys(roots):
        manifest = root / 'steamapps/appmanifest_3917090.acf'
        if manifest.is_file():
            fields = dict(re.findall(r'"(\w+)"\s+"([^"]*)"', manifest.read_text(encoding='utf-8-sig')))
            game = root / 'steamapps/common' / fields['installdir']
            paks = game / 'acr/Content/Paks'
            if paks.is_dir():
                return fields['buildid'], paks
    raise RuntimeError('ACR Steam manifest and Paks directory could not be located')


def load_reader():
    if not (REMIX/'stagegen/extract/iostore.py').is_file():
        raise RuntimeError('The packaged ACR reader is missing. Extract the complete Contour download.')
    if str(REMIX) not in sys.path:sys.path.insert(0,str(REMIX))


def prepare_decoder():
    blob=ROOT/'.local/research/ooz.wasm'
    if hashlib.sha256(blob.read_bytes()).hexdigest()!='be3ceea0fc7b4a9ea24715781ea55de9645964a8f2347a1b06c0c859a2eb4bcd':
        raise RuntimeError('The packaged decoder does not match its pinned hash.')


class StageFiles:
    # Only the bundled editor supplies this callback. Engine scripts and
    # isolated Setup processes keep their original one-shot path.
    block_decoder = None

    def __init__(self, max_read_bytes=96 * 1024**2):
        from stagegen.extract.iostore import GameFS
        self.build, self.paks = discover()
        self.fs = GameFS(str(self.paks))
        self.index = self.fs.index
        self.max_read_bytes = max_read_bytes

    def read_entry(self, container, index, prefix=None):
        offset, size = container.offlen[index]
        if prefix is not None:
            if prefix<=0:
                raise ValueError('Expected a positive prefix size')
            size = min(size,prefix)
        if container.flags & 2 or size > self.max_read_bytes or container.partition_count > 1:
            raise ValueError('Unsupported encrypted, oversized or partitioned input')
        bs = container.block_size
        first, end = offset // bs, (offset + size + bs - 1) // bs
        data = bytearray()
        with open(container.ucas, 'rb') as reader:
            for block in container.blocks[first:end]:
                method = container.methods[block.method]
                if method not in ('None', 'Oodle'):
                    raise ValueError(f'Unexpected compression {method}')
                reader.seek(block.offset)
                data.extend(struct.pack('<IIB', block.csize, block.usize, int(method == 'Oodle')))
                data.extend(reader.read(block.csize))
        setup = os.environ.get('CONTOUR_SETUP_STOCK_ONLY') == '1'
        if self.block_decoder is not None and not setup:
            decoded = self.block_decoder(data)
        else:
            node = ROOT.parent/'runtime/node/node.exe' if setup else 'node'
            decoded = subprocess.run([str(node), str(ROOT / 'tools/blocks.mjs')], input=data,
                                     stdout=subprocess.PIPE, check=True).stdout
        result = decoded[offset % bs:offset % bs + size]
        if len(result) != size:
            raise ValueError('Short package read')
        return result

    def read(self, path):
        return self.read_entry(*self.index[path])

    def read_prefix(self, path, size):
        return self.read_entry(*self.index[path],prefix=size)

    def describe(self, path):
        c, i = self.index[path]
        off, size = c.offlen[i]
        return dict(path=path, container=Path(c.utoc).name, bytes=size,
                    compression=c.methods[c.blocks[off//c.block_size].method], toc=c.version)


def probe():
    load_reader()
    prepare_decoder()
    from stagegen.extract.zen import Package
    fs = StageFiles()
    report = dict(build=fs.build, containers=len(fs.fs.containers), paks=str(fs.paks), packages=[])
    for path in (CELL, BAKED, LEVEL):
        pk = Package(fs.read(path))
        report['packages'].append(dict(**fs.describe(path), exports=len(pk.exports), package_name=pk.name))
    out = LOCAL / 'host.json'
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
