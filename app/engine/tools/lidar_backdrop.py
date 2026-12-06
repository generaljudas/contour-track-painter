"""Non-colliding land beyond the fine surveyed corridor and closure of its outer silhouette."""
import sys

import numpy as np

from host import LOCAL
from scene import mesh


def boundary(triangles):
    """Return the directed edges incident on one triangle, excluding internal diagonals."""
    edges=np.vstack([triangles[:,[0,1]],triangles[:,[1,2]],triangles[:,[2,0]]])
    _,first,counts=np.unique(np.sort(edges,axis=1),axis=0,return_index=True,return_counts=True)
    return edges[first[counts==1]]


def backdrop(grid,road,origin,basis):
    """The 72 m contact corridor is unchanged. Outside it use measured grid cells where available."""
    sys.path.insert(0,str(LOCAL/'remixer-python'))
    from scipy.spatial import cKDTree

    values=np.asarray(grid['heights_m'],dtype=float)
    east,north=np.asarray(grid['step_e_local_xy']),np.asarray(grid['step_n_local_xy'])
    en_basis=np.stack([east,north]) @ basis.T
    anchor=(np.asarray(grid['origin_local_xy'])-origin[:2])@basis.T
    n,e=np.indices(values.shape)
    xyz=np.dstack((anchor+e[:,:,None]*en_basis[0]+n[:,:,None]*en_basis[1],values-origin[2])).reshape(-1,3)
    centre=np.asarray(road['centre'])
    physical=np.array(road['terrain']['survey-verge']['vertices'])
    physical_faces=np.array(road['terrain']['survey-verge']['triangles'])
    # Scenery has its own 300 m draw footprint. Never bridge a no-data grid
    # cell or place a coarse face within the physical road and verge envelope.
    near=cKDTree(centre[:,:2]).query(xyz[:,:2])[0]
    step=max(np.linalg.norm(east),np.linalg.norm(north))
    # Distance to a line can decrease by as much as a cell diagonal between
    # vertices. Reserve that even for future, more widely spaced survey grids.
    inner=max(72-2.5*step,np.sqrt(2)*step+max(road['widths'])/2+5)
    use=np.isfinite(xyz[:,2]) & (near<=300) & (near>=inner)
    width=values.shape[1]
    idx=(n[:-1,:-1]*width+e[:-1,:-1]).ravel()
    candidates=np.vstack([np.column_stack((idx,idx+1,idx+width)),
                          np.column_stack((idx+1,idx+width+1,idx+width))])
    tops=candidates[use[candidates].all(axis=1)]
    if np.linalg.det(en_basis)<0:
        tops=tops[:,[0,2,1]]
    # In the overlap, place the coarse rim slightly below the fine terrain.
    # The inner boundary always lies well away from every road, including hairpins.
    xyz[:,2]-=np.clip((78-near)/(2.5*step),0,1)*2.0
    floor=min(np.nanmin(values)-origin[2],centre[:,2].min())-16
    vertex_sets=[]
    face_sets=[]
    vertex_count=0

    def append(vertices,faces):
        nonlocal vertex_count
        if len(faces):
            vertex_sets.append(vertices)
            face_sets.append(faces+vertex_count)
            vertex_count+=len(vertices)

    def skirt(points,edges):
        if not len(edges):
            return
        used,local=np.unique(edges,return_inverse=True)
        a,b=local.reshape(-1,2).T
        top=points[used]
        lower=top.copy()
        lower[:,2]=floor
        size=len(top)
        append(np.vstack([top,lower]),np.vstack([np.column_stack((a,a+size,b)),
                                                 np.column_stack((b,a+size,b+size))]))

    if len(tops):
        used,local=np.unique(tops,return_inverse=True)
        append(xyz[used],local.reshape(-1,3))
        skirt(xyz,boundary(tops))

    # Edges between fine road sections are covered by the collision mesh.
    # Only curtain genuine outer boundaries whose endpoints are survey grid
    # nodes. Fine corridor seam vertices are off-grid and must stay untouched.
    edges=boundary(physical_faces)
    uv=(physical[:,:2]-anchor)@np.linalg.inv(en_basis)
    on_grid=(np.abs(uv-np.rint(uv)).max(axis=1)<.00005)
    skirt(physical,edges[on_grid[edges].all(axis=1)])
    return mesh(np.vstack(vertex_sets),np.vstack(face_sets)) if face_sets else None
