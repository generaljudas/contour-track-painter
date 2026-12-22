"""Compile both real forms with fixture input. Never unpacks an installer or starts a game."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import package_trial
import launcher_zip
import recipe
import source_recipe
from stage_doctor import Issue, Report


def preview(root, destination, slug):
    _, title, distance = recipe.STAGES[slug]
    edition = str(source_recipe.EDITIONS[slug])
    pins = root/'Pins.cs'
    package_trial.write_pins(pins, slug, dict(Kit='', Host='', Recipe='', Title=title, Version=edition,
                                               Distance=f'{distance*1000:.0f} m' if distance < 1 else f'{distance:.2f} km'))
    def example(name, phase, codes, state):
        (root/(name+'.fixture')).write_text(
            phase+'\n'+'|'.join(codes)+'\n'+json.dumps(state), encoding='utf8')

    report = Report()
    report.facts = ['Steam — 1 ACR location', 'ACR build — '+recipe.BUILD+' supported',
                    'Setup recovery — no pending change', 'Working folder — driver',
                    'Windows maintenance entry — absent']
    row = source_recipe.reference(slug)
    example('ready', 'OPEN', ['Opening checks'], dict(
        state='ready', actions=['install'], title=title, version=edition, location='Fixture / PRIVATE',
        size=sum(v['bytes'] for v in row['files'].values()), doctor=report.result()))
    report.step = 'opening checks'
    for action in ('replace', 'repair', 'update', 'uninstall'):
        installed = Report()
        installed.installation = 'editor' if action == 'replace' else 'setup'
        installed.edition = {'repair':int(edition), 'update':int(edition)-1 or 1,
                             'uninstall':int(edition)+1}.get(action)
        installed.menu_state = 'checked'
        installed.facts = ['Opening checks completed']
        example('installed-'+action, 'OPEN', ['Opening checks'], dict(
            state='ready', actions=[action]+(['uninstall'] if action in ('repair','update') else []),
            launcher=action == 'replace', title=title, version=edition, location='Fixture / PRIVATE',
            size=sum(v['bytes'] for v in row['files'].values()), doctor=installed.result()))
    blocked = Report()
    blocked.installation = 'editor'
    blocked.issue('MANAGED-NAME')
    example('blocked-editor', 'OPEN', ['TABLES-PACKAGES-OPEN', 'MANAGED-NAME-OPEN'],
            dict(state='error', doctor=blocked.result(Issue('TABLES-PACKAGES'))))
    launcher = Report()
    launcher.facts = report.facts + ['ACR Launcher layout — separate Contour stage group',
                                    'Merged tables — launcher package detected']
    example('launcher', 'OPEN', ['ACR Launcher layout'], dict(
        state='ready', launcher=True, actions=['install'], title=title, version=edition,
        location='Fixture / PRIVATE', size=sum(v['bytes'] for v in row['files'].values()),
        doctor=launcher.result()))
    launcher.menu_state = 'pending'
    launcher.menu = [slug+' — menu absent, files present, Contour menu linked']
    launcher.menu_risk = True
    example('launcher-pending', 'OPEN', [slug, 'MENU-WARNING'], dict(
        state='ready', launcher=True, actions=['repair', 'uninstall'], title=title, version=edition,
        location='Fixture / PRIVATE', size=sum(v['bytes'] for v in row['files'].values()),
        doctor=launcher.result()))
    launcher.menu_risk = False
    launcher.menu_state = 'waiting'
    launcher.menu = ['Installed menu matches the reviewed links.']
    launcher.phase, launcher.action = 'APPLY', 'install'
    example('launcher-done', 'APPLY', ['ACR Launcher layout'], dict(
        state='complete', action='install', doctor=launcher.result(step='complete')))
    exported = Report()
    exported.phase = 'EXPORT'
    exported.facts = ['Verified one local ZIP.']
    example('exported', 'EXPORT', ['Verified one local ZIP'], dict(
        state='exported', location=str(Path(os.environ['LOCALAPPDATA'])/'ContourDrivers/Exports'/launcher_zip.identity(row)[1]),
        doctor=exported.result()))
    example('menu-input', 'OPEN', ['MENU-INPUT-READ-OPEN', 'ACRLauncher Edition'],
            dict(state='error', doctor=Report().result(Issue('MENU-INPUT-READ'))))
    for name, phase in [('steam', 'OPEN'), ('steam-export', 'EXPORT')]:
        discovery = Report()
        discovery.phase = phase
        example(name, phase, ['STEAM-MULTIPLE-'+phase],
                dict(state='error', doctor=discovery.result(Issue('STEAM-MULTIPLE'))))
    cleanup = Report()
    cleanup.step, cleanup.phase, cleanup.action = 'reconstruction', 'REVIEW', 'install'
    example('cleanup', 'REVIEW', ['TEMP-CLEANUP-REVIEW', 'temporary build files'],
            dict(state='error', doctor=cleanup.result(Issue('TEMP-CLEANUP'))))
    report.issue('TABLES-PACKAGES')
    report.facts += [slug+' — other workspace', 'Merged table entries — 1 PAK, 1 UTOC, 1 UCAS, 0 other',
                     'AcrLauncher Merged Tables — review needed']
    example('conflicts', 'OPEN', ['FILES-OPEN', 'TABLES-PACKAGES-OPEN'],
            dict(state='error', doctor=report.result(Issue('FILES'))))
    for phase, code in [('REVIEW','CHANGED'), ('APPLY','RECOVERY')]:
        report = Report()
        report.phase, report.action = phase, 'update'
        report.step = 'recheck' if phase == 'REVIEW' else 'recovery'
        example(phase.lower(), phase, [code+'-'+phase],
                dict(state='error', doctor=report.result(Issue(code), journal=True)))
    example('host', 'OPEN', ['HOST-EXTRACT-OPEN'], {})

    compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    for mode in ('setup', 'maintenance', 'launcher_zip'):
        folder = destination/mode
        folder.mkdir(parents=True)
        exe = root/(mode+'.exe')
        subprocess.run([str(compiler), '/nologo', '/codepage:65001', '/platform:x64', '/target:exe',
                        '/r:System.Web.Extensions.dll', '/r:System.IO.Compression.dll',
                        '/r:System.IO.Compression.FileSystem.dll', '/main:DoctorScreens',
                        '/win32icon:'+str(HERE.parent/'app/Contour.ico'), '/out:'+str(exe),
                        '/define:'+mode.upper(), str(HERE/'Setup.cs'), str(HERE/'DoctorScreens.cs'),
                        str(pins)], check=True)
        subprocess.run([str(exe), str(root), str(folder)], check=True, timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    print('Verified Setup and maintenance screens for '+slug, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Fresh folder for screen images and reports')
    parser.add_argument('--stage', choices=recipe.STAGES, default='panuco-forward')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        preview(Path(temp), args.output.resolve(), args.stage)
