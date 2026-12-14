"""Verify an extracted Contour service and register it for the current user."""
import hashlib
import json
import os
from pathlib import Path
import tempfile


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def register_service(service):
    service = service.resolve(strict=True)
    manifest = service / 'SERVICE-MANIFEST.json'
    raw = manifest.read_bytes()
    data = json.loads(raw)
    provider = data['provider']
    required = {'stage_management.py', 'runtime/python/python.exe'}
    if (data['format'] != 'acr-stage-manager-package/1' or provider['id'] != 'contour-lidar'
            or provider['protocol'] != 'contour-stage-management/1'
            or provider['script'] != 'stage_management.py' or provider['python'] != 'runtime/python/python.exe'
            or not required.issubset(data['files'])):
        raise ValueError('This package is not a supported Contour stage-management service.')
    for name, checksum in data['files'].items():
        relative = Path(name)
        file = service / relative
        if (relative.is_absolute() or '..' in relative.parts or not file.resolve(strict=True).is_relative_to(service)
                or file.stat().st_file_attributes & 0x400 or digest(file) != checksum):
            raise ValueError('The extracted service file changed: ' + name)
    destination = Path(os.environ['LOCALAPPDATA']) / 'CreatorRallyQuickDrive/providers/contour.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    registration = dict(format='acr-stage-manager-location/1', root=str(service),
                        manifest_sha256=hashlib.sha256(raw).hexdigest())
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False, mode='w', encoding='utf-8') as file:
        temporary = Path(file.name)
        json.dump(registration, file, indent=2)
        file.write('\n')
    try:
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


if __name__ == '__main__':
    try:
        register_service(Path(__file__).resolve().parent)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(str(error)) from None
    print('Contour stage management is registered. Open Installed stages in Quick Drive.')
