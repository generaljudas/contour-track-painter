"""Portable, bounded loading photos stored in LiDAR painting snapshots."""
import base64
import binascii
import io
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

SCREEN_SIZE = (1920, 1080)
MAX_FILE_BYTES = 32 * 1024**2
MAX_FRAME_BYTES = 7 * 1024**2
FORMATS = ('PNG', 'JPEG', 'WEBP')


def import_photo(path):
    """Copy a Documents photo into a metadata-free, lossless screen frame."""
    path = Path(path)
    with path.open('rb') as file:
        raw = file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError('Choose a loading photo smaller than 32 MB.')
    try:
        with Image.open(io.BytesIO(raw), formats=FORMATS) as photo:
            if max(photo.size) > 8192 or min(photo.size) < 4 or getattr(photo, 'is_animated', False):
                raise ValueError('Choose a still photo between 4 and 8192 pixels per side.')
            frame = ImageOps.pad(ImageOps.exif_transpose(photo).convert('RGB'), SCREEN_SIZE,
                                 method=Image.Resampling.LANCZOS, color='black')
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ValueError('Choose a readable PNG, JPEG, or WebP photo.') from exc
    frame.info.clear()
    buffer = io.BytesIO()
    frame.save(buffer, format='PNG')
    name = ''.join(char for char in path.name if char.isprintable()).strip()[:160] or 'Loading photo'
    result = {'name':name, 'png':base64.b64encode(buffer.getvalue()).decode('ascii')}
    validate(result)
    return result


def validate(photo):
    if photo is None:
        return None
    if (not isinstance(photo, dict) or set(photo) != {'name', 'png'}
            or not isinstance(photo['name'], str) or not 1 <= len(photo['name']) <= 160
            or any(not char.isprintable() or char in '/\\' for char in photo['name'])
            or not isinstance(photo['png'], str) or len(photo['png']) > 4*((MAX_FRAME_BYTES+2)//3)):
        raise ValueError('Invalid saved loading photo. Choose the image again.')
    try:
        raw = base64.b64decode(photo['png'], validate=True)
        if len(raw) > MAX_FRAME_BYTES:
            raise ValueError('Saved loading photo exceeds its size limit.')
        with Image.open(io.BytesIO(raw), formats=('PNG',)) as frame:
            if frame.size != SCREEN_SIZE or frame.mode != 'RGB' or getattr(frame, 'is_animated', False):
                raise ValueError('Invalid saved loading photo. Choose the image again.')
            frame.load()
            return frame.copy()
    except (binascii.Error, Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ValueError('Invalid saved loading photo. Choose the image again.') from exc
