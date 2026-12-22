"""Replay reviewed camber edits on a fresh stock reconstruction only."""
import camber
from host import FORWARD
from recipe import STAGES, require


class Fresh:
    # Read-only inputs for the same geometry checks as the local editor.
    archive = camber.Installed.archive
    original = camber.Installed.original
    road = camber.Installed.road

    def __init__(self, audit, source):
        self.audit = audit
        self.stage = audit['stage']
        self.mods = source
        self.gates = audit['timing_gates_m']
        self.stems = {v: k for k, v in audit['container_roles'].items()}
        self.forward = 'acr/Content/Levels/'+audit['level']+'/_Generated_/'+FORWARD+'.umap'
        self.baked, = [p for p in audit['container_chunks'][self.stems['world']]
                       if p.endswith('BakedData.uasset')]


def apply(result, edits, source, folder, progress):
    panuco = result['stage'] == STAGES['panuco-forward'][0]
    require((panuco and len(edits) == 36) or
            (result['stage'] == STAGES['free-draw-hairpin'][0] and len(edits) == 11))
    parent = Fresh(result, source)
    paint = parent.stems['paint']
    world = parent.stems['world'][:-12] + camber.fingerprint(edits)[:8] + '_9_P'
    folder.mkdir()
    roles = {world: 'world', paint: 'paint'}
    # Preserve the pinned Hairpin edition 2 reconstruction.
    updated = camber.fit_archives(parent, edits, roles, folder, progress, fit_verges=panuco)
    if panuco:
        require(updated['camber']['filled_notches'] >= 2)
    result.update(updated)
    result['chunks'] = {p: h for chunks in updated['container_chunks'].values()
                        for p, h in chunks.items()}
    result['bytes'] = sum((folder/name).stat().st_size for name in result['files'])
    for stem in roles:
        archive = camber._container(folder/(stem+'.utoc'))
        require(set(archive.files) == set(result['container_chunks'][stem]))
        for path, sha in result['container_chunks'][stem].items():
            require(camber.sha(archive.read(path)) == sha)
    return result
