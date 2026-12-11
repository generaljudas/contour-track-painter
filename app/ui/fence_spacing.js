// Stock mesh X bounds, in metres. Chainlink pivots are near an end;
// the crowd-barrier pivot is near its centre.
const chain='/Game/Props/Walls/ChainlinkFenceA/SM_ChainlinkFenceA';
const bounds=new Map([
 [chain+'6',[-.02,2.349]], [chain+'7',[-.02,2.3682]],
 [chain+'9',[-.02,2.3451]], [chain+'10',[-.02,2.3682]],
 [chain+'11',[-.02,2.349]],
 ['/Game/Props/ServicePark/CrowdBarrier1/SM_CrowdBarrierWithReflStrip',[-1.0716,1.0433]],
]);
export function fenceBounds(path){return bounds.get(path)??null}
export function fenceLength(path,scale){const b=fenceBounds(path);return b?(b[1]-b[0])*scale:null}
export function fencePlacement(path,scale,x,y,heading,joint=null){
 const b=fenceBounds(path),dx=Math.cos(heading),dy=Math.sin(heading);
 if(!b)return null;
 const start=joint??[x,y], origin=[start[0]-b[0]*scale*dx,start[1]-b[0]*scale*dy];
 return {x:origin[0],y:origin[1],angle:heading-Math.PI/2,
  end:[start[0]+(b[1]-b[0])*scale*dx,start[1]+(b[1]-b[0])*scale*dy]};
}
export function fenceCenter(path,scale,x,y,angle){
 const b=fenceBounds(path);if(!b)return [x,y];
 const offset=(b[0]+b[1])*.5*scale, heading=angle+Math.PI/2;
 return [x+offset*Math.cos(heading),y+offset*Math.sin(heading)];
}
