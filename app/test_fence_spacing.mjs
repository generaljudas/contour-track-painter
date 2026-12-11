import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {fenceBounds,fenceLength,fencePlacement,fenceCenter} from './ui/fence_spacing.js';

const root='/Game/Props/Walls/ChainlinkFenceA/SM_ChainlinkFenceA';
const assets=['6','7','9','10','11'].map(x=>root+x).concat('/Game/Props/ServicePark/CrowdBarrier1/SM_CrowdBarrierWithReflStrip');
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-9,`${a} != ${b}`);
for(const asset of assets)for(const scale of [.5,1,2]){
 const [lo,hi]=fenceBounds(asset),first=fencePlacement(asset,scale,10,20,0);
 near(first.x+lo*scale,10);near(first.y,20);near(first.end[0],10+(hi-lo)*scale);
 const second=fencePlacement(asset,scale,0,0,Math.PI/2,first.end);
 near(second.x,first.end[0]);near(second.y+lo*scale,first.end[1]);
 near(second.end[1],first.end[1]+fenceLength(asset,scale));
 const center=fenceCenter(asset,scale,first.x,first.y,first.angle);
 near(center[0],10+fenceLength(asset,scale)/2);near(center[1],20);
}
assert.equal(fenceLength('/Game/other',1),null);
// Exercise the actual stroke handler over multiple pointer moves and a turn.
const source=await readFile(new URL('./ui/app.js',import.meta.url),'utf8');
const handler=source.slice(source.indexOf('function fencePoint('),source.indexOf('\nconst canvas=',source.indexOf('function fencePoint(')));
const placed=[],path=assets[0],gesture={last:null,fences:0};
const context={gesture,chosen:{path,group:'Fences'},settings:{size:100,density:0,randomness:100,radius:9},
 ctx:{tool:'paint'},fenceBounds,fenceLength,fencePlacement,Math,redraw(){},
 add(x,y,angle,scale){placed.push({x,y,angle,scale});return true;}};
vm.runInNewContext(handler+'\nstrokeMove(0,0);strokeMove(1,0);strokeMove(3,0);strokeMove(3,3);',context);
assert.equal(placed.length,3);
for(let i=1;i<placed.length;i++){
 const prev=placed[i-1],next=placed[i],b=fenceBounds(path);
 const p=prev.angle+Math.PI/2,n=next.angle+Math.PI/2;
 near(prev.x+b[1]*Math.cos(p),next.x+b[0]*Math.cos(n));
 near(prev.y+b[1]*Math.sin(p),next.y+b[0]*Math.sin(n));
}
console.log('Connected fences use their stock pivot and scaled length on straight lines and turns.');
