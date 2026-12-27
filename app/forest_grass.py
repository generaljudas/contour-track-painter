"""Welsh undergrowth colours. Bind the local instances only in this stage's cells."""
from forest_material import override

WILD = '/Game/Foliage/GroundCover/WildGrass/MI_WildGrass03'
RIBWORT = '/Game/Foliage/GroundCover/Ribwort/MI_Ribwort_Var01'
STEMS = '/Game/Foliage/GroundCover/DryGrass09/MI_Drygrass09'

# Each pair is the expected installed value and its forest setting. Keep the
# texture alpha, variation scale, normal maps and compiled shader switches.
TUNING = {
    WILD: {
        'Color Intensity': (1.35, .63),
        'Color Modulate': ((1., 1., 1., 0.), (1.03, 1.15, .265, 0.)),
        'Subsurface Intensity': (1., .73),
        'Specular On Tip': (3., 1.),
    },
    RIBWORT: {
        'Color Intensity': (3.5, 1.15),
        'Color Modulate': ((.922124, 1., .852431, 1.), (1.13, .94, .53, 1.)),
    },
    STEMS: {'Color Intensity': (.4, .17)},
}


def preview_gain(material, *, pavement=False):
    """Approximate the linear parameter change on the editor's sRGB texture."""
    values = tuning(material, pavement)
    old, new = values['Color Intensity']
    neutral = (1., 1., 1.)
    before, after = values.get('Color Modulate', (neutral, neutral))
    return [(new/old * b/a)**(1/2.2) for a, b in zip(before[:3], after[:3], strict=True)]


def destination(level, material):
    # The leaf name must stay identical. References use its public export hash.
    return '/Game/Stagegen/' + level + '/ForestGrass/' + material.rsplit('/', 1)[1]


def tuning(source, pavement):
    # Keep the standalone Ribwort variant's original colour in Alsace.
    # The muted Welsh setting produces near-black rosettes on these banks.
    if pavement and source == RIBWORT:
        return {name: (old, old) for name, (old, _) in TUNING[source].items()}
    return TUNING[source]


def materials(game, level, *, pavement=False):
    art = {}
    for source in TUNING:
        values = tuning(source, pavement)
        art.update(override(game, source, destination(level, source), values))
    return art
