"""Terrain alignment for the tested family of wide, flat grass meshes."""
import math


# These three installed meshes have identical vertex positions. The first was
# driven on both sides of a slope; other groundcover shapes need their own test.
SLOPE_ALIGNED_MESHES = frozenset({
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrass01Wide',
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassElatia01Wide',
    '/Game/Foliage/GroundCover/WildGrass/SM_WildGrassMonteCarlo01Wide',
})


def axes(ground, x, y, height, angle):
    """Keep yaw while rotating a rigid mesh onto the sampled local tangent.

    At a terrain edge use the available one-sided sample. If either axis has
    no neighbour, retain the original level orientation instead of guessing.
    """
    c, s = math.cos(angle), math.sin(angle)
    level = [[c, s, 0], [-s, c, 0], [0, 0, 1]]
    step = .15
    gradient = []
    for dx, dy in ((step, 0), (0, step)):
        plus = ground.sample(x+dx, y+dy)
        minus = ground.sample(x-dx, y-dy)
        if plus and minus:
            value = (plus[0]-minus[0])/(2*step)
        elif plus:
            value = (plus[0]-height)/step
        elif minus:
            value = (height-minus[0])/step
        else:
            return level
        if not math.isfinite(value):
            return level
        gradient.append(value)
    gx, gy = gradient
    normal_length = math.sqrt(gx*gx+gy*gy+1)
    nx, ny, nz = -gx/normal_length, -gy/normal_length, 1/normal_length
    fz = gx*c+gy*s
    forward_length = math.sqrt(1+fz*fz)
    fx, fy, fz = c/forward_length, s/forward_length, fz/forward_length
    lateral = [ny*fz-nz*fy, nz*fx-nx*fz, nx*fy-ny*fx]
    return [[fx, fy, fz], lateral, [nx, ny, nz]]
