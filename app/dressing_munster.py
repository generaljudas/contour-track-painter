# SPDX-License-Identifier: GPL-3.0-or-later
"""Local Munster barriers for the forest pavement ecosystem.

The Welsh host supplies a Forward layer streaming slot. Each Munster cell
supplies its own complete set of actors, pole physics, attachments and art.
Only template identifiers and fitting rules are stored in Contour.
"""
from functools import lru_cache
import struct

import numpy as np

from dressing_native import Decode, require
from native import import_path
from stagegen.build.rename import level_renamer, rename_package
from stagegen.build.wp_dup import copy_cell_package
from stagegen.extract.zen import Package

LEVEL = 'AlsaceS2Munster'
NET = '3DS00281HU2QUP23RUK30T39K'
RIBBON = 'EZK6KHOYFBYK5VZOZNJ813Q2V'
MATERIAL = '/Game/Props/RallyProps/SafetyNetting/M_SafetyNetting_'
POST = '/Game/Props/RallyProps/WoodenNarrowBeam/SM_WoodenNarrowBeamShort'


def treatment(crowd, station, side):
    """Group colours by bend. Use mesh at crowds and mostly ribbon elsewhere."""
    # In Munster's interior, within six metres of the centre spline, 57
    # of 70 measured links by a crowd were nets. Away from a crowd 154 of
    # 201 were ribbon. Orange is the common close-range net, with longer
    # stretches of blue. Keep contiguous lengths the same colour.
    sector = int(station // 165.) + (side > 0)
    if not crowd and sector % 4 != 0:
        return 'ribbon'
    return 'blue' if sector % 3 == 1 else 'orange'


def pole_pivots(feet, style):
    """The short red stake pivots at its base, the net stake at mid-height."""
    # Both meshes are 105.6646 cm tall. Seat them 3 cm into the bank.
    pivot = 0. if style == 'ribbon' else .5283230590820312
    return np.asarray(feet) + [0., 0., pivot - .03]


def particles(delta, original):
    """One row for tape, three across a net, all in centimetres."""
    require(original.shape in ((11, 3), (33, 3)), 'Munster particle layout')
    rows = len(original) // 11
    # A net hangs from its top row. Treating all 33 particles as a
    # single polyline collapses its two 40 cm panels onto the top edge.
    drop = np.arange(rows) * 40.
    np.testing.assert_allclose(original[::11], np.column_stack((drop*0., drop*0., -drop)), atol=.01)
    q = np.linspace(0., 1., 11)
    line = q[:, None] * delta
    # Keep the measured midspan deflection of each installed panel.
    grid = original.reshape(rows, 11, 3)
    sag = .5 * (grid[:, 0, 2] + grid[:, -1, 2]) - grid[:, 5, 2]
    require(np.all((sag >= 0.) & (sag < 40.)), 'Munster span deflection')
    result = np.tile(line, (rows, 1, 1))
    result[:, :, 2] -= drop[:, None] + sag[:, None] * np.sin(q * np.pi)
    return result.reshape(-1, 3)


def _orange(raw, game):
    """Keep the explicit material slot, binding the stock orange net."""
    old, new = MATERIAL + 'Blue', MATERIAL + 'Orange'
    material = Package(game.read('acr/Content/' + new[6:] + '.uasset'))
    public, = [e.public_hash for e in material.exports if e.name == new.rsplit('/', 1)[1] and e.public_hash]
    pk = Package(raw)
    ref, = [i for i, obj in enumerate(pk.imports)
            if obj >> 62 == 2 and import_path(pk, -i-1) == old]
    result = bytearray(rename_package(raw, lambda n: new if n == old else n))
    changed = Package(bytes(result))
    slot = changed.imports[ref] & 0xffffffff
    offset = changed.imported_hashes_off + slot*8
    struct.pack_into('<Q', result, offset, public)
    saved = Package(bytes(result))
    require(saved.imports == pk.imports and import_path(saved, -ref-1) == new
            and struct.unpack_from('<Q', saved.d, offset)[0] == public
            and saved.d[saved.header_size:] == pk.d[pk.header_size:], 'Munster net material')
    return saved.d


@lru_cache(6)
def template(level, slot, style):
    """Retarget one clean three-link cell, retaining the host streaming slot."""
    from project import game
    from sequence_scenery import actor_slots

    require(style in ('ribbon', 'blue', 'orange'), 'Munster event barrier')
    ribbon = style == 'ribbon'
    key = RIBBON if ribbon else NET
    files = game()
    raw = files.read(f'acr/Content/Levels/{LEVEL}/_Generated_/{key}.umap')
    raw = rename_package(raw, level_renamer(LEVEL, level))
    raw = copy_cell_package(raw, '/Game/Levels/' + level, key, slot)
    if style == 'orange':
        raw = _orange(raw, files)
    pk = Package(raw)
    root = 11 if ribbon else 10
    require(len(pk.exports) == 25 and pk.exports[root].name == ('SceneComponent_0' if ribbon else 'Root'),
            'Munster barrier root')
    active = set(actor_slots(pk)[2])
    actors = [0, 1, 2, 3 if ribbon else 11, 19, 20, 21, 22]
    require(active - {0, 25} == {i+1 for i in actors}, 'Munster barrier actors')
    decode = Decode(pk)
    for j in range(4):
        stake = pk.exports[12+j]
        mesh = decode.read(stake, 'StaticMeshComponent')
        require(import_path(pk, mesh['StaticMesh']) == POST + ('Red' if ribbon else '')
                and pk.exports[(7 if ribbon else 6)+j].name == 'PhysicsActorComponent'
                and pk.exports[(7 if ribbon else 6)+j].outer == stake.outer,
                'Munster post contact')
    for j in range(3):
        entry = pk.exports[16+j]
        actor = 'BC_NarrowTapeActor_C' if ribbon else 'BC_LargeTapeActor_C'
        require(pk.exports[entry.outer].name.startswith(actor + '_'), 'Munster barrier actor')
        data = decode.read(entry, 'TapeComponent')
        materials = [import_path(pk, ref) for ref in data.get('OverrideMaterials', [])]
        require(materials == ([] if ribbon else [MATERIAL + style.title()]), 'Munster barrier colour')
        require(len(data['InitialParticlesPositions']) == (11 if ribbon else 33), 'Munster panel count')
    return pk
