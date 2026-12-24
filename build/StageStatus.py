"""Read-only installed-stage verification for Contour workspaces."""
import argparse
import json
from pathlib import Path
import sys


def inventory(stage_ids, expected):
    from stage_management import registry
    from stage_version import verify_active

    stages = registry()['stages']
    active = {k for k, row in stages.items() if row['state'] == 'installed'}
    for stage in stage_ids or sorted(active | expected.keys()):
        try:
            row = verify_active(stage)
            pin = expected.get(stage)
            row['matches_pin'] = None if not pin else (
                row['version']['content'] == pin['content']
                and row['version']['files'] == pin['files']
                and row['version']['camber'] == pin['camber']
                and row['plan_id'] == pin['plan_id']
                and row['menu_provider'] == pin['menu_provider'])
            yield stage, row
        except (OSError, KeyError, TypeError, ValueError) as exc:
            yield stage, dict(verified=False, error=str(exc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stages', nargs='*', help='Default to every active or pinned import')
    parser.add_argument('--json', action='store_true', help='Print full fingerprints')
    parser.add_argument('--expect', type=Path, help='Compare with a reviewed local JSON file')
    options = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
    import project  # Initialize engine import paths.
    expected = json.loads(options.expect.read_bytes()) if options.expect else {}
    report = {}
    if not options.json:
        print('Reading installed files and receipts. Large stages may take a few seconds.')
    for stage, row in inventory(options.stages, expected):
        report[stage] = row
        if options.json:
            continue
        if not row['verified']:
            print(f'\nSTOP   {stage}   {row["error"]}')
            continue
        v = row['version']
        badge = {True:'MATCH', False:'CHANGED', None:'UNPINNED'}[row['matches_pin']]
        profile = f'{v["edit_count"]} edits  {v["camber"][:12]}' if v['camber'] else 'profile unknown'
        side = 'Reverse' if v['route']['reverse'] else 'Forward'
        print(f'\n{badge}   {row["title"]}  ({side})   {stage}', flush=True)
        print(f'  Build {v["content"][:12]}   Plan {row["plan_id"]}   Camber {profile}')
        print('  Gravel sections', v['gravel_sections'] or 'undocumented',
              '  Bank contact', v['bank_contact'] or 'undocumented',
              '  Menu', row['menu_provider'] or 'unverified')
    if options.json:
        print(json.dumps(report, indent=2))
    elif not report:
        print('No active imported stages.')
    return int(any(not r['verified'] or r['matches_pin'] is False for r in report.values()))


if __name__ == '__main__':
    raise SystemExit(main())
