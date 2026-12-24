"""Explicit, full-cook-only experiments on independent Imperial Dunes copies."""
from dataclasses import dataclass

from scene import fingerprint


@dataclass(frozen=True)
class FoliageTrial:
    band: list
    width: float
    optimized: bool = True

    def start(self):
        if not self.band or not 54 <= self.width <= 256:
            raise ValueError('Supply a fitted trial layout and a 54–256 m terrain apron.')
        return dict(version=1, optimized=self.optimized, capacity=224 if self.optimized else 56, span_m=50, apron_m=self.width,
                    edge_sha256=fingerprint(self.band), edge_count=len(self.band),
                    standard_groups=0, emitted_groups=0, instances=0)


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
    batches = list(compact_batches(foliage, fit, capacity=224))
    stats['emitted_groups'] += len(batches)
    for _, batch in batches:
        # The writer keeps consecutive runs of 56 in one native subtree.
        # Within each X slice put neighbouring Y positions together for the leaves.
        for i in range(0, len(batch), 56):
            batch[i:i+56] = sorted(batch[i:i+56], key=lambda row: row['position'][1])
    batches.extend(compact_batches(other, fit))
    return batches
