"""Explicit, full-cook-only experiments on independent Imperial Dunes copies."""
from dataclasses import dataclass

from scene import fingerprint


@dataclass(frozen=True)
class FoliageTrial:
    band: list
    width: float
    optimized: bool = True
    maximum: bool = False

    def start(self):
        if not self.band or not 54 <= self.width <= 256:
            raise ValueError('Supply a fitted trial layout and a 54–256 m terrain apron.')
        if self.maximum and not self.optimized:
            raise ValueError('Maximum foliage settings require the dense writer.')
        profile = dict(version=2, capacity=448, max_render=render_profiles()) if self.maximum else dict(
            version=1, capacity=224 if self.optimized else 56)
        return dict(**profile, optimized=self.optimized, span_m=50, apron_m=self.width,
                    edge_sha256=fingerprint(self.band), edge_count=len(self.band),
                    standard_groups=0, emitted_groups=0, instances=0)


def render_profiles():
    """Per-instance fade start and end in metres, plus LOD distance scale."""
    return dict(debris=[14, 23, .45], grass=[22, 38, .50], shrub=[265, 360, .35])


def render_profile(mesh):
    if not mesh.startswith('/Game/Foliage/'):
        raise ValueError('The maximum profile is for foliage only.')
    kind = 'shrub' if '/Trees/' in mesh else 'debris' if 'Debri' in mesh else 'grass'
    return render_profiles()[kind]


def spatial_sort(batch):
    """Keep adjacent leaves together by recursively bisecting the longer axis."""
    if len(batch) <= 4:
        return batch
    x, y = zip(*(p['position'][:2] for p in batch))
    axis = int(max(y)-min(y) > max(x)-min(x))
    ordered = sorted(batch, key=lambda p: p['position'][axis])
    middle = len(batch)//2
    if len(batch) > 56:
        middle = 56*((len(batch)+55)//112)
    return spatial_sort(ordered[:middle]) + spatial_sort(ordered[middle:])


def trial_batches(tiles, fit, stats):
    """Compare identical vegetation in the default and dense native writers."""
    from native_cook import compact_batches
    foliage, other = {}, {}
    for key, rows in tiles.items():
        target = foliage if key[0].startswith('/Game/Foliage/') else other
        target[key] = rows
    standard = compact_batches(foliage, fit)
    stats['instances'] += sum(map(len, foliage.values()))
    if not stats['optimized']:
        batches = list(standard)
        stats['standard_groups'] += len(batches)
        stats['emitted_groups'] += len(batches)
        batches.extend(compact_batches(other, fit))
        return batches
    stats['standard_groups'] += sum(1 for _ in standard)
    batches = list(compact_batches(foliage, fit, capacity=stats['capacity']))
    stats['emitted_groups'] += len(batches)
    for _, batch in batches:
        if 'max_render' in stats:
            batch[:] = spatial_sort(batch)
            continue
        # The writer keeps consecutive runs of 56 in one native subtree.
        # Within each X slice put neighbouring Y positions together for the leaves.
        for i in range(0, len(batch), 56):
            batch[i:i+56] = sorted(batch[i:i+56], key=lambda row: row['position'][1])
    batches.extend(compact_batches(other, fit))
    return batches
