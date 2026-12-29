"""Resolve portable application dependencies and per-user state before imports."""
from functools import cache
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent
PROFILE = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'ContourTrackPainter'
SETTINGS = PROFILE / 'setup.json'


@cache
def forest_pavement_available():
    """Source editors keep the preview. A distribution declares its own presets."""
    manifest = APP / 'PACKAGE-MANIFEST.json'
    if not manifest.is_file():
        return True
    return json.loads(manifest.read_bytes()).get('forest_pavement_available', True) is True


def require_forest_pavement():
    if not forest_pavement_available():
        raise ValueError('Forest Pavement requires a compatible preview of Contour. '
                         'Your saved draft has not been changed.')


def settings():
    return json.loads(SETTINGS.read_bytes()) if SETTINGS.is_file() else {}


def configure():
    # Stage workers and their cook children already have explicit game and data roots.
    # Editor preferences must never redirect an isolated cook or prevent one starting.
    setup = os.environ.get('CONTOUR_SETUP_STOCK_ONLY') == '1'
    config = {} if setup else settings()
    data = Path(os.environ.get('CONTOUR_DATA') or config.get('workspace') or PROFILE / 'Workspace').resolve()
    os.environ['CONTOUR_DATA'] = str(data)
    if config.get('game'):
        os.environ.setdefault('CONTOUR_GAME_ROOT', config['game'])
    engine = APP / 'engine'
    if setup:
        os.environ.pop('ACR_STAGE_LAB', None)
        os.environ.pop('ACR_OODLE_DLL', None)
        os.environ.pop('NODE_OPTIONS', None)
        os.environ.pop('NODE_PATH', None)
    if not os.environ.get('ACR_STAGE_LAB') and engine.is_dir():
        os.environ['ACR_STAGE_LAB'] = str(engine)
        os.environ['CONTOUR_BUNDLED_ENGINE'] = '1'
    node = APP / 'runtime' / 'node'
    if node.is_dir():
        os.environ['PATH'] = str(node) + os.pathsep + os.environ.get('PATH', '')
    return data


def portable_decoder(raw, size, *, timeout=None):
    frame = struct.pack('<IIB', len(raw), size, 1) + raw
    if timeout is None:
        import stock_reader
        if stock_reader.available():
            return stock_reader.decode_blocks(frame)
    command = [str(APP/'runtime/node/node.exe'), str(APP/'engine/tools/blocks.mjs')]
    result = subprocess.run(command, input=frame, capture_output=True, check=True, timeout=timeout,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    if len(result) != size:
        raise ValueError('The packaged decoder returned the wrong size.')
    return result


def install_decoder():
    if os.environ.get('CONTOUR_BUNDLED_ENGINE') == '1':
        from stagegen.extract import iostore
        iostore.oodle_decompress = portable_decoder
