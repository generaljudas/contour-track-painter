import assert from 'node:assert/strict';
import {PlacementIndex, PlanTiles} from './ui/plan_cache.js';

const placements=[{x:34,y:0},{x:-31,y:-3},{x:1,y:0},{x:64,y:0}];
const index=new PlacementIndex(placements,()=>4);
assert.deepEqual(index.query(-32,-3,34,1),[0,1,2]);
placements.push({x:-32,y:1});
index.extend();
assert.deepEqual(index.query(-32,-3,34,1),[0,1,2,4]);

const tiles=new PlanTiles();
const view={w:400,h:240,x:0,y:0,z:2,dpr:1.25,survey:{}};
const state={doc:{added:placements},removed:new Set(),edits:true};
const ctx={canvas:{width:500,height:300},save(){},restore(){},setTransform(){},drawImage(){}};
globalThis.document={createElement:()=>({getContext:()=>({setTransform(){}})})};
let renders=0;
function draw(){const before=renders;tiles.draw(ctx,view,state,()=>renders++);return renders-before}
assert.ok(draw()>0);
view.x+=3;
assert.equal(draw(),0);
for(const change of [
 ()=>{state.highlightedAsset='tree'},()=>{state.edits=false},()=>{state.edits=true},
 ()=>{state.doc.added=[...placements].reverse()},()=>{state.doc.added.push({x:3,y:0})},
 ()=>{state.removed.add('old')},()=>{state.doc.road_texture_width_m=12},()=>{view.z=1}
]){change();assert.ok(draw()>0);assert.equal(draw(),0)}
console.log('Viewport queries preserve painting order. Camera motion reuses tiles and edits invalidate them.');
