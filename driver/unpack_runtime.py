"""Expand the Gold Hill runtime inside a new, hash-verified Setup extraction."""
from pathlib import Path
import shutil
import tarfile


def unpack(root):
    runtime = root/'runtime'
    with tarfile.open(root/'libraries.tar.xz', 'r:xz') as archive:
        for member in archive:
            path = root/member.name
            if (not member.isfile() or not path.is_relative_to(runtime) or path.resolve() != path
                    or ':' in member.name or '\\' in member.name):
                raise ValueError('Unexpected library entry')
            path.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, path.open('xb') as target:
                shutil.copyfileobj(source, target)


if __name__ == '__main__':
    unpack(Path(__file__).resolve().parent)
