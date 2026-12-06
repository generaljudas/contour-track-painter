"""Select a Wales sequence with the switchback cluster and the full forest straight."""
import json
import sys
from functools import lru_cache
from types import SimpleNamespace

from host import LOCAL, ROOT, SOURCE, StageFiles, load_reader, prepare_decoder


OUTPUT = ROOT/'out/RemixerNine'


def find_sequence():
    load_reader()
    prepare_decoder()
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from stagegen import tiles
    from stagegen.build.writers import read_baked_raw
    from stagegen.extract.real import load_wp_source
    from stagegen.extract.zen import Package
    from stagegen.layout import build_layout, to_json

    game = StageFiles()
    facade = SimpleNamespace(index=game.index,read=game.read,find=game.fs.find)
    world = load_wp_source(facade,SOURCE)
    source = world.stage
    meshes,*_ = read_baked_raw(Package(game.read(world.baked)))
    grid = tiles.TileGrid.from_baked(meshes)
    cuts = tiles.find_cuts(source,grid,2.)
    limits = tiles.TileSearchConfig()
    ranges = tiles.make_ranges(source,grid,cuts,2.,limits.min_len,limits.max_len)
    original_rank = tiles._tile_rank_key
    reference_order = ('0-1','14-18r','1-6','11-13r','7-11r','18-19')

    def mask(piece):
        a,b = cuts[piece.rng.a].s,cuts[piece.rng.b].s
        return int(a<=2521. and b>=3254.) | (2*int(a<=4301. and b>=5032.))

    old_neighbors = set(zip(reference_order,reference_order[1:]))

    def name(state):
        return f'{state.rng.a}-{state.rng.b}'+('r' if state.piece.reversed else '')

    for seed in (37,11,73,5,13,59):
        cfg = tiles.TileSearchConfig(target_length=9000.,length_tolerance=0.018,
                                     max_uses=3,seed=seed,beam_width=72,branch_per_state=14)

        @lru_cache(maxsize=30000)
        def coverage(sequence):
            result = 0
            for a,b in sequence:
                s,e = cuts[a].s,cuts[b].s
                result |= int(s<=2521. and e>=3254.) | (2*int(s<=4301. and e>=5032.))
            return result

        def priority(state):
            chain = list(state.chain())
            spans = tuple(sorted({(p.rng.a,p.rng.b) for p in chain}))
            features = coverage(spans)
            neighbors = zip(chain[1:],chain[:-1])
            repeats = sum((name(a),name(b)) in old_neighbors or a.rng.id==b.rng.id for a,b in neighbors)
            if state.exit==len(cuts)-1:
                return -features.bit_count(),repeats,abs(state.length-9000.)/80+original_rank(state)[0]
            repeated = (sum(bool(mask(p)&1) for p in chain)>1)+(sum(bool(mask(p)&2) for p in chain)>1)
            return -features.bit_count(),repeats,repeated*25+original_rank(state)[0]

        tiles._tile_rank_key = priority
        try:
            picked = tiles.tile_search(source,ranges,cuts,cfg)
        finally:
            tiles._tile_rank_key = original_rank
        if picked is None:
            continue
        chain = list(reversed(list(picked.chain())))
        bits = 0
        for piece in chain:
            bits |= mask(piece)
        order = tuple(map(name,chain))
        print(f"Seed {seed}, {picked.length:.1f} m, features {bits}, {' '.join(order)}",flush=True)
        if (bits!=3 or abs(picked.length-9000.)>165. or set(zip(order,order[1:]))&old_neighbors
                or any(a.rng.id==b.rng.id for a,b in zip(chain,chain[1:]))):
            continue
        checked,warnings = tiles.sequence_state(source,ranges,cuts,cfg,tiles.parse_sequence(' '.join(order)))
        if warnings:
            continue
        _,joins = tiles.smooth_layout_points(checked,cfg)
        layout = build_layout(checked,2.,{k:w+40. for k,w in joins.items()})
        recipe = dict(version=1,source=SOURCE,seed=seed,sequence=' '.join(order),length_m=9000)
        (OUTPUT/'selected-sequence.json').write_text(json.dumps(recipe,indent=2))
        (OUTPUT/'planned-layout.json').write_text(to_json(layout,dict(level=SOURCE,sequence=recipe['sequence'])))
        return
    raise ValueError('No 9 km layout with both features and clean new joins was selected')
