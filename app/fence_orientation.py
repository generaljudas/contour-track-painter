"""Meshes whose long axis differs from Contour's fence glyph."""

X_AXIS_FENCES = frozenset(
    '/Game/Props/Walls/ChainlinkFenceA/SM_ChainlinkFenceA' + suffix
    for suffix in ('6', '7', '9', '10', '11')
) | frozenset({'/Game/Props/ServicePark/CrowdBarrier1/SM_CrowdBarrierWithReflStrip'})
