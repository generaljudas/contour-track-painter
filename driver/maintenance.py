"""Per-user Installed apps integration. Only remove a matching driver-owned entry."""
from recipe import require, STAGES

UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall'


class InstalledApps:
    def __init__(self, home, registry=None, root=UNINSTALL):
        if registry is None:
            import winreg as registry
        self.reg, self.root, self.home = registry, root, home

    def path(self, stage):
        require(stage in {row[0] for row in STAGES.values()})
        return self.root+'\\ContourDriver-'+stage

    def existing(self, stage):
        r = self.reg
        try:
            key = r.OpenKey(r.HKEY_CURRENT_USER, self.path(stage))
        except FileNotFoundError:
            return None
        with key:
            require(r.QueryValueEx(key, 'ContourStage')[0] == stage,
                    'An unrelated Windows entry uses this name.')
            return r.QueryValueEx(key, 'UninstallString')[0]

    def directory(self, stage, bundle):
        import re
        self.path(stage)
        require(re.fullmatch('[0-9a-f]{64}', bundle))
        folder = self.home/'packages'/stage/bundle[:20]
        require(folder.resolve() == folder.absolute(), 'The maintenance folder is redirected.')
        return folder

    def cache(self, row, source):
        from stage_management import digest, regular, copy_atomic
        directory = self.directory(row['stage'], row['bundle'])
        directory.mkdir(parents=True, exist_ok=True)
        for name, sha in row['components'].items():
            require(name in ('Maintain.exe', 'kit.zip', 'stage.recipe'))
            file = regular(source/name)
            target = directory/name
            if not target.exists():
                copy_atomic(file, target, dict(bytes=file.stat().st_size, sha256=sha))
            require(digest(regular(target)) == sha, 'The saved maintenance files changed.')
        return directory

    def command(self, row):
        directory = self.directory(row['stage'], row['bundle'])
        return '"'+str(directory/'Maintain.exe')+'" --manage'

    def register(self, row):
        r = self.reg
        self.existing(row['stage'])
        command = self.command(row)
        values = dict(ContourStage=row['stage'], DisplayName='ACR Stage – '+row['title']+' (Forward)',
                      DisplayVersion=str(row['version']), Publisher='Contour Community Stages',
                      UninstallString=command, ModifyPath=command, NoRepair=1,
                      EstimatedSize=row['bytes']//1024)
        with r.CreateKeyEx(r.HKEY_CURRENT_USER, self.path(row['stage']), 0, r.KEY_WRITE) as key:
            for name, value in values.items():
                kind = r.REG_DWORD if isinstance(value, int) else r.REG_SZ
                r.SetValueEx(key, name, 0, kind, value)

    def remove(self, row):
        old = self.existing(row['stage'])
        if old is not None:
            require(old == self.command(row), 'The Windows uninstall command changed.')
            self.reg.DeleteKey(self.reg.HKEY_CURRENT_USER, self.path(row['stage']))

    def clear_cache(self, row):
        from stage_management import digest, regular
        directory = self.directory(row['stage'], row['bundle'])
        for name in ('kit.zip', 'stage.recipe', 'Maintain.exe'):
            file = directory/name
            if file.is_file() and digest(regular(file)) == row['components'][name]:
                try:
                    file.unlink()
                except PermissionError:
                    # Windows keeps a running maintenance stub open.
                    if name != 'Maintain.exe':
                        raise
        if directory.exists() and not any(directory.iterdir()):
            directory.rmdir()
