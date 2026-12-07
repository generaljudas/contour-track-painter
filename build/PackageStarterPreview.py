"""Create the starter-track preview from the verified preceding portable build."""
import hashlib, json, shutil, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'dist/Contour-0.2.0-preview.18-windows'
OUT=ROOT/'dist/Contour-0.2.0-preview.19-windows'
ZIP=Path(str(OUT)+'.zip')

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    if OUT.exists() or ZIP.exists():raise ValueError('Choose a new preview output; existing previews are never replaced.')
    manifest=json.loads((BASE/'PACKAGE-MANIFEST.json').read_bytes())
    for name,expected in manifest['files'].items():
        path=(BASE/name).resolve(strict=True)
        if not path.is_relative_to(BASE.resolve()) or digest(path)!=expected:raise ValueError('Base preview changed: '+name)
    OUT.mkdir()
    for name in manifest['files']:
        dest=OUT/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(BASE/name,dest)
    for name in ('automation.py','imported_track.py','ui/app.js','ui/index.html'):
        shutil.copyfile(ROOT/'app'/name,OUT/name)
    shutil.copytree(ROOT/'app/sample-data/starter-roads',OUT/'sample-data/starter-roads')
    shutil.copyfile(ROOT/'README.md',OUT/'README.md')
    shutil.copyfile(ROOT/'docs/getting-started.md',OUT/'docs/getting-started.md')
    text=(OUT/'README.txt').read_text(encoding='utf-8').replace('0.2.0-preview.18','0.2.0-preview.19').replace('Create a track from your LiDAR ground GeoTIFF.', 'Open one of five prepared starter tracks or create a track from your LiDAR ground GeoTIFF.')
    (OUT/'README.txt').write_text(text,encoding='utf-8')
    manifest.update(version='0.2.0-preview.19',files={f.relative_to(OUT).as_posix():digest(f) for f in OUT.rglob('*') if f.is_file()})
    (OUT/'PACKAGE-MANIFEST.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    with zipfile.ZipFile(ZIP,'x',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in sorted(OUT.rglob('*')):
            if f.is_file():z.write(f,OUT.name+'/'+f.relative_to(OUT).as_posix())
    (Path(str(ZIP)+'.sha256')).write_text(digest(ZIP)+'  '+ZIP.name+'\n',encoding='ascii')
    print(json.dumps(dict(output=str(OUT),zip=str(ZIP),sha256=digest(ZIP),files=len(manifest['files']))))

if __name__=='__main__':main()
