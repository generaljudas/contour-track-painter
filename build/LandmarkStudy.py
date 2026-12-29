"""Measure local mesh footprints once, then compare proposed sites without a game install."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

APP = Path(__file__).resolve().parents[1]/'app'


def write(path, result):
    data = json.dumps(result,sort_keys=True,allow_nan=False,separators=(',',':'))
    with path.open('x',encoding='utf-8') as file:
        file.write(data+'\n')


def run(args):
    sys.path[:0] = [str(APP),str(APP/'engine'/'tools')]
    import landmark_probe
    if args.output.exists():
        raise FileExistsError('Choose a new file to preserve earlier measurements.')
    if args.action=='measure':
        if not os.environ.get('CONTOUR_GAME_ROOT'):
            raise ValueError('Set CONTOUR_GAME_ROOT for read-only asset access.')
        with tempfile.TemporaryDirectory(prefix='contour-measure-') as scratch:
            root = Path(scratch)
            os.environ.update(LOCALAPPDATA=str(root/'profile'),CONTOUR_DATA=str(root/'work'),
                              ACR_STAGE_LAB=str(APP/'engine'),CONTOUR_BUNDLED_ENGINE='1')
            profile = landmark_probe.measure(power=args.power)
            write(args.output,profile)
            return f"Measured {len(profile['boxes'])} available meshes for build {profile['build']}."
    if len(args.seed)>256 or len(set(args.seed))!=len(args.seed):
        raise ValueError('Use up to 256 different survey seeds per comparison.')
    road = json.loads(args.road.read_bytes())
    profile = json.loads(args.profile.read_bytes())
    study = landmark_probe.Study(road,profile,args.style,verge=args.verge)
    proposals = []
    for seed in args.seed:
        options = dict(mode=args.mode,seed=seed)
        if args.families:
            options['families'] = args.families
        proposals.append(study.proposal(options))
    write(args.output,dict(format='contour-landmark-study/1',proposals=proposals))
    return f"Compared {len(proposals)} layouts. No painting, build or game changes."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest='action',required=True)
    measure = actions.add_parser('measure',help='Read the prepared local ACR mesh catalog')
    measure.add_argument('output',type=Path)
    measure.add_argument('--power',action='store_true',help='Also measure optional power-line support sockets')
    compare = actions.add_parser('compare',help='Use a full road JSON and a previously measured profile')
    compare.add_argument('road',type=Path)
    compare.add_argument('profile',type=Path)
    compare.add_argument('output',type=Path)
    compare.add_argument('--style',choices=['desert','forest','imperial','pavement'],required=True)
    compare.add_argument('--mode',choices=['quiet','varied','fields'],default='quiet')
    compare.add_argument('--verge',type=float,help='Final visual road extension in metres per side')
    compare.add_argument('--families',nargs='+',help='Restrict the proposals to these supported families')
    compare.add_argument('--seed',type=int,nargs='+',required=True)
    try:
        print(run(parser.parse_args()))
    except (OSError,ValueError,KeyError,TypeError,RuntimeError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
