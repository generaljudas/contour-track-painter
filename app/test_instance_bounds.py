"""Synthetic serialized layouts. No installed assets or profile required."""
import struct
import unittest
from unittest.mock import patch

import numpy as np

import native_foliage
from stagegen.build.writers import _hdr_for
import instance_bounds as ib


def fixture(n=56, permutation=True, detail=False):
    fields = [2,3,4,9,10,15,26,29,30,31,36,161,174,191,220,231]
    zeros = [216]
    if detail:
        fields += [18,20,21,74]
        zeros += [114,119]
    size = struct.pack('<i',n)
    order = np.arange(n,dtype='<i4')
    if permutation:
        order = np.roll(order,3)
    reverse = np.argsort(order).astype('<i4')
    body = bytearray(_hdr_for(sorted(fields),sorted(zeros))+size+order.tobytes()+size+
                     bytes(48)+b'\x01'+_hdr_for([0,1,2])+bytes(56)+size+bytes(4)+
                     (bytes(12) if detail else b'')+size+reverse.tobytes()+b'saved-material')
    top = len(body)
    # A root, two internal nodes and seven leaves covering unequal ranges.
    edges = np.linspace(0,n,8,dtype=int)
    nodes = [(1,2,0,n-1),(3,5,0,edges[3]-1),(6,9,edges[3],n-1)]
    nodes += [(-1,-1,a,b-1) for a,b in zip(edges,edges[1:])]
    for a,b,x,y in nodes:
        body.extend(struct.pack('<3fi3fiii6f',0,0,0,a,0,0,0,b,x,y,*([1.]*6)))
    return body,(top,len(nodes)),order


def poses(n):
    rng = np.random.default_rng(n)
    matrices = np.tile(np.eye(4),(n,1,1))
    matrices[:,:3,:3] += rng.uniform(-.5,.5,(n,3,3))
    matrices[:,3,:3] = rng.uniform(-1e6,1e6,(n,3))
    matrices[-4:,:3,:3] = 0.
    matrices[-4:,3,:3] = matrices[0,3,:3]
    matrices[-5,3,0] = 1.3456789e6
    corners = np.indices((2,2,2)).reshape(3,-1).T*[83.,906.,17.]+[-5.,-7.,-3.]
    cloud = corners@matrices[:,:3,:3]+matrices[:,None,3,:3]
    boxes = np.stack((cloud.min(axis=1),cloud.max(axis=1)),axis=1)
    return matrices,corners,boxes


class Bounds(unittest.TestCase):
    def check_nodes(self,body,tree,cloud,order,offset=0):
        # Deliberately independent of the encoder's range reduction and float conversions.
        for j in range(tree[1]):
            off = tree[0]+64*j
            low = np.array(struct.unpack_from('<3f',body,off))+offset
            high = np.array(struct.unpack_from('<3f',body,off+16))+offset
            a,b = struct.unpack_from('<ii',body,off+32)
            selected = cloud[order[a:b+1]]
            self.assertTrue(np.all(low<=selected))
            self.assertTrue(np.all(high>=selected))

    def test_local_canopy_and_forced_lod_require_distant_flags(self):
        from stagegen.extract.unversioned import Reader
        body, _, expected = fixture(224)
        reader = Reader(body)
        fields, _ = reader.header_full()
        for zeros in ([114, 119, 216], [216], [114, 216], [119, 216]):
            with self.subTest(zeros=zeros):
                record = _hdr_for(sorted(fields+[32, 74]), zeros)+body[reader.p:]
                if len(zeros) == 3:
                    order, _, _ = ib.layout(record, 224)
                    np.testing.assert_array_equal(order, expected)
                else:
                    with self.assertRaisesRegex(ValueError, 'properties'):
                        ib.layout(record, 224)

    def test_inverse_maps_only_and_corner_containment(self):
        for n in ib.CAPACITIES:
            for detail in (False,True):
                body,tree,order = fixture(n,True,detail)
                a,x,y = ib.layout(body,n)
                np.testing.assert_array_equal(a,order)
                before = bytes(body)
                ib.align(body,n)
                expected = bytearray(before)
                for i in (x,y):
                    expected[i:i+4*n] = np.arange(n,dtype='<i4').tobytes()
                self.assertEqual(body,expected)
                m,c,b = poses(n)
                shift = np.array([32.,14.,-5.])
                ib.write(body,tree,m,b,shift)
                ib.verify(body,tree,b,shift)
                self.check_nodes(body,tree,c@m[:,:3,:3]+m[:,None,3,:3],np.arange(n),shift)
                struct.pack_into('<f',body,tree[0]+3*64,2e6)
                with self.assertRaisesRegex(ValueError,'underbounds'):
                    ib.verify(body,tree,b,shift)

    def test_mesh_cache_stops_before_the_render_count(self):
        for n in ib.CAPACITIES:
            for detail in (False, True):
                body, tree, order = fixture(n, True, detail)
                _, start, _ = ib.layout(body, n)
                at = start + n*4 + 4 + 48 + 1 + len(_hdr_for([0, 1, 2]))
                self.assertEqual(ib.mesh_cache(body, n), slice(at, at + 56))
                body[at:at+56] = struct.pack('<7d', *range(7))
                np.testing.assert_array_equal(ib.layout(body, n)[0], order)
                struct.pack_into('<i', body, at+56, n-1)
                with self.assertRaisesRegex(ValueError, 'rendered'):
                    ib.mesh_cache(body, n)

    def test_reject_broken_orders_and_cluster_topology(self):
        for value in (-1,56,4000):
            body,tree,order = fixture()
            _,x,y = ib.layout(body,56)
            struct.pack_into('<i',body,x,value)
            with self.assertRaises(ValueError):
                ib.align(body,56)
        body,tree,_ = fixture()
        struct.pack_into('<i',body,y,17)
        with self.assertRaisesRegex(ValueError,'inverse'):
            ib.layout(body,56)
        for index,field,val in ((0,8,1),(1,3,0),(2,7,90),(5,9,0),(3,8,1)):
            body,tree,_ = fixture()
            struct.pack_into('<i',body,tree[0]+64*index+4*field,val)
            with self.assertRaises(ValueError):
                ib.hierarchy(body,tree,56)
        for v in (float('nan'),float('inf')):
            with self.assertRaises(ValueError):
                ib.outward(np.array([v]))

    def test_old_and_correct_nonidentity_maps_survive_banking(self):
        for correct in (True,False):
            body,tree,order = fixture()
            m,c,b = poses(56)
            ib.write(body,tree,m,b[order] if correct else b,0.,legacy=True)
            ib.verify(body,tree,b[order] if correct else b,0.,legacy=True)
            with self.assertRaisesRegex(ValueError,'order'):
                ib.verify(body,tree,b,0.)
            before = bytes(body)
            dz = np.zeros((56,3))
            dz[:,2] = np.linspace(-18,22,56)
            m[:,3,:3] += dz
            with patch.object(native_foliage,'mesh_corners',return_value=c):
                ib.move(body,tree,m,dz,dz,'mesh',(b[:,0].min(axis=0),b[:,1].max(axis=0)))
            self.assertEqual(body[:tree[0]],before[:tree[0]])
            self.check_nodes(body,tree,c@m[:,:3,:3]+m[:,None,3,:3],order)

    def test_old_identity_rounding_and_malformed_headers(self):
        body,tree,order = fixture(permutation=False)
        for n in (0,4,235,300,550):
            with self.assertRaises(ValueError):
                ib.layout(body[:n],56)
        m,c,b = poses(56)
        ib.write(body,tree,m,b,0.,legacy=True)
        delta = np.zeros((56,3))
        delta[:,2] = np.linspace(-4,2,56)
        m[:,3,:3] += delta
        ib.move(body,tree,m,delta,delta,None,None)
        self.check_nodes(body,tree,c@m[:,:3,:3]+m[:,None,3,:3],order)

    def test_signature_distinguishes_repaint_from_banking_a_frozen_layout(self):
        from new_stage_cook import writers
        from workflow import requires_rebuild
        for forest in (False, True):
            old = writers(forest=forest)
            self.assertEqual(old.pop('instance_bounds'),ib.VERSION)
            job = dict(stage='lidar-000000000000',writers=old,
                       plan=dict(stage_version=dict(surround='forest_360' if forest else None)))
            with patch('stage_protection.policies',return_value={}),patch('workflow._showcase',return_value=None):
                self.assertTrue(requires_rebuild(job))
                self.assertTrue(requires_rebuild(dict(job,base_content='repaint')))
                self.assertFalse(requires_rebuild(dict(job,camber={})))
                self.assertTrue(requires_rebuild(dict(job,camber={},writers=dict(old,instance_bounds=-1))))
                prior = dict(job, writers=dict(old, instance_bounds=2))
                self.assertTrue(requires_rebuild(prior))
                self.assertTrue(requires_rebuild(dict(prior, base_content='repaint')))
                self.assertFalse(requires_rebuild(dict(prior, camber={})))
                self.assertFalse(requires_rebuild(dict(job,writers=writers(forest=forest))))
                if not forest:
                    for surround in (4, 5):
                        frozen = dict(job, writers=dict(writers(), surround=surround))
                        self.assertTrue(requires_rebuild(frozen))
                        self.assertFalse(requires_rebuild(dict(frozen, camber={})))


if __name__=='__main__':
    unittest.main()
