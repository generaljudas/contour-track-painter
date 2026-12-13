"""Check slope anchoring and its limited scene-export scope."""
import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from grass_alignment import SLOPE_ALIGNED_MESHES, axes


class Plane:
    def __init__(self, gx, gy, available=lambda x,y: True):
        self.gx, self.gy, self.available = gx, gy, available

    def sample(self, x, y):
        if not self.available(x,y): return None
        return (8+self.gx*x+self.gy*y, math.hypot(self.gx,self.gy))


class GrassAlignmentTests(unittest.TestCase):
    def test_rigid_basis_follows_uphill_and_downhill_without_losing_yaw(self):
        for gx, gy, yaw in ((.4,-.3,0),(-.4,.3,1.2),(.1,.6,-2.4)):
            with self.subTest(gx=gx, gy=gy, yaw=yaw):
                ground=Plane(gx,gy);x,y=5,6
                result=np.array(axes(ground,x,y,ground.sample(x,y)[0],yaw))
                np.testing.assert_allclose(result@result.T,np.eye(3),atol=1e-12)
                self.assertAlmostEqual(np.linalg.det(result),1.)
                for tangent in result[:2]:
                    self.assertAlmostEqual(tangent[2],gx*tangent[0]+gy*tangent[1])
                self.assertAlmostEqual(math.atan2(result[0,1],result[0,0]),yaw)

    def test_flat_ground_and_survey_edges(self):
        yaw=.72
        level=np.array([[math.cos(yaw),math.sin(yaw),0],[-math.sin(yaw),math.cos(yaw),0],[0,0,1]])
        np.testing.assert_allclose(axes(Plane(0,0),0,0,8,yaw),level,atol=1e-14)
        edge=Plane(.4,-.2,lambda x,y:x>=0 and y>=0)
        basis=np.array(axes(edge,0,0,8,yaw))
        self.assertAlmostEqual(basis[0,2],.4*basis[0,0]-.2*basis[0,1])
        unsupported=Plane(.4,-.2,lambda x,y:abs(x)<.01)
        np.testing.assert_allclose(axes(unsupported,0,0,8,yaw),level)

    def test_scene_export_limits_alignment_to_three_wide_variants(self):
        import project
        control='/Game/Foliage/GroundCover/WildGrass/SM_WildGrass05'
        meshes=sorted(SLOPE_ALIGNED_MESHES)+[control]
        ground=Plane(.3,-.2)
        track=SimpleNamespace(key='fixture',instances={},scenery={'assets':{}},ground=ground,
            anchor=lambda x,y:(1,2,3,ground.sample(x,y)))
        catalog={m:{'source':m.rsplit('/',1)[-1],'group':'Grass','name':'Grass'} for m in meshes}
        doc={'added':[{'id':str(i),'asset':m,'x':2,'y':3,'angle':.4,'scale':1.2}
                      for i,m in enumerate(meshes)],'removed':[]}
        with patch.object(project,'validate',return_value=track),patch.object(project,'catalog',return_value=catalog):
            result=project.scene_export(doc)
        for p in result['instances'][:-1]:
            np.testing.assert_allclose(p['axes'],axes(ground,2,3,ground.sample(2,3)[0],.4))
            self.assertEqual(p['position'],[2,3,ground.sample(2,3)[0]])
            self.assertEqual(p['scale'],1.2)
        np.testing.assert_allclose(result['instances'][-1]['axes'],
                                   [[math.cos(.4),math.sin(.4),0],[-math.sin(.4),math.cos(.4),0],[0,0,1]])


if __name__=='__main__':unittest.main()
