"""On-demand, verified public stage ZIPs. No workspace or game writes."""
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import threading
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


RELEASES = 'https://github.com/generaljudas/contour-track-painter/releases'
TAG = 'christmas-rally-r2'
STAGE_TAGS = {'hairpin': 'switchback-school-r3'}
# Published ZIP name, size and final digest. The two Kuri Bush parts form
# one byte stream, so no separate parts or second copy are needed on disk.
PACKAGES = {
    'habal': ('El-Habal-Forward-R2.zip', 1550589950,
              'bcedd07d57c5d5a2161c417d9e9a40c1a67c684dd929b542ebe162715484021c'),
    'panuco': ('Panuco-Forward-R2.zip', 1684962200,
               'fda0ca96a19e8d069c82a432879aafb232975f96000abcfd2ae45fb0ef838194'),
    'hairpin': ('Switchback-School-R3.zip', 422266866,
                '037505bb345e3ab51668f7275ae96272bff293c411ebd160c0be1e9278486579'),
    'kuri': ('Kuri-Bush-R2.zip', 2662178225,
             '5e7a338fbf2459ed798bbe6b27aff9c5aa591136cf90d61641cc13d4fc19243b'),
}
_busy = threading.Lock()


class _ReleaseRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if url.scheme != 'https' or url.netloc not in (
                'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise ValueError('Unexpected GitHub download address.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download(key, folder):
    name, size, expected = PACKAGES[key]
    target = folder/name
    if os.path.lexists(target):
        if target.is_file() and not target.is_symlink() and target.stat().st_size == size:
            with target.open('rb') as existing:
                if hashlib.file_digest(existing, 'sha256').hexdigest() == expected:
                    return target
        raise ValueError('A different file already exists in Downloads. Move it before retrying.')
    if shutil.disk_usage(folder).free < size:
        raise ValueError('Free enough space in Downloads for the complete ZIP.')
    parts = ('.001', '.002') if key == 'kuri' else ('',)
    opener = build_opener(_ReleaseRedirect)
    check = hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=folder, prefix='.contour-') as scratch:
        path = Path(scratch)/name
        with path.open('xb') as output:
            for suffix in parts:
                url = RELEASES+'/download/'+STAGE_TAGS.get(key, TAG)+'/'+name+suffix
                with opener.open(url, timeout=60) as stream:
                    while chunk := stream.read(1024*1024):
                        if output.tell() + len(chunk) > size:
                            raise ValueError('The release is larger than expected.')
                        check.update(chunk)
                        output.write(chunk)
            if output.tell() != size or check.hexdigest() != expected:
                raise ValueError('GitHub package verification failed. The partial download was discarded.')
        # Publish without replacing a file created while the download was running.
        if os.name == 'nt':
            path.rename(target)
        else:
            os.link(path, target)
    return target


def download(key):
    if key not in PACKAGES:
        raise ValueError('Choose a published stage.')
    if not _busy.acquire(blocking=False):
        raise ValueError('Another stage download is in progress.')
    try:
        folder = Path.home()/'Downloads'
        if not folder.is_dir():
            raise ValueError('Downloads folder unavailable. Open GitHub Releases instead.')
        return dict(path=str(_download(key, folder)), sha256=PACKAGES[key][2])
    finally:
        _busy.release()
