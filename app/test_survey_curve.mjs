import assert from 'node:assert/strict';
import {guideCurve,insertHandle,movePoint,bendWarnings} from './ui/survey_curve.js';

const metres=[1,1],bounds={width:420,height:140};
const original=[[40,35],[140,35],[210,45],[265,110]];
const base=guideCurve(original,metres);
const close=(a,b)=>assert.ok(Math.hypot(a[0]-b[0],a[1]-b[1])<1e-8);
// Independent reference from survey_review.resample for a right bend.
assert.equal(base.line.length,172);
close(base.line[20],[69.35560499972999,34.99721636605167]);
close(base.line[75],[152.78732409906544,35.05439141574141]);
close(base.line[115],[211.13645427308333,45.5859747475501]);
close(base.line[150],[247.36381216471955,81.40279543851317]);
assert.deepEqual(bendWarnings(base.line,metres,4.2),[]);

const guide=original.slice();
for(const index of [90,80,100]){
 const curve=guideCurve(guide,metres);
 const hit=insertHandle(curve,p=>p,base.line[index]);
 guide.splice(hit.index,0,hit.item);
 const updated=guideCurve(guide,metres);
 close(updated.points[hit.index],base.line[index]);
 assert.deepEqual(updated.controls,original);
 assert.deepEqual(updated.line,base.line);
}
const handles=guideCurve(guide,metres);
const moved=movePoint(guide,handles,3,[175,50],30,bounds);
const after=guideCurve(moved,metres);
assert.equal(after.controls.length,5);
assert.deepEqual(after.controls[2],[175,50]);
assert.ok(after.times.every((t,i)=>!i||t>after.times[i-1]));
assert.deepEqual(guideCurve(guide,metres).line,base.line);

// A 3 m edit just before a control point used to produce an 8.6 m radius.
const near=original.slice();
near.splice(2,0,{fraction:68/70});
const curve=guideCurve(near,metres),[x,y]=curve.points[2];
const drag=radius=>movePoint(near,curve,2,[x,y+3],radius,bounds);
assert.ok(drag(30)[3][1]>47.9);
assert.deepEqual(drag(30)[1],original[1]);
assert.deepEqual(bendWarnings(guideCurve(drag(30),metres).line,metres,4.2),[]);
assert.ok(bendWarnings(guideCurve(drag(5),metres).line,metres,4.2).some(s=>s.level===2));

const uTurn=Array.from({length:33},(_,i)=>[50+12*Math.sin(i*Math.PI/32),50-12*Math.cos(i*Math.PI/32)]);
assert.deepEqual(bendWarnings(uTurn,metres,4.2),[],'A constant-radius hairpin can be smooth');
const nearby=movePoint(uTurn,guideCurve(uTurn,metres),1,[52,40],30,bounds);
for(const i of [0,30,32])assert.deepEqual(nearby[i],uTurn[i]);
const sharp=guideCurve([[10,60],[100,60],[105,63],[200,60]],metres).line;
assert.equal(bendWarnings(sharp,metres,4.2)[0].level,1);
assert.deepEqual(bendWarnings(sharp,metres,4.2,70),[]);
const crossing=guideCurve([[20,20],[120,120],[20,120],[120,20]],metres).line;
assert.ok(bendWarnings(crossing,metres,4.2).some(s=>s.reason==='Possible overlap'));
assert.ok(guideCurve([[1,2],[1,2]],metres).issue);
const gpx=Array.from({length:10000},(_,i)=>[i*3,0]);
assert.ok(guideCurve(gpx,metres).issue);
assert.equal(guideCurve(gpx,metres).line.length,19999);
console.log('Natural spline, unchanged insertion, weighted dragging, bend warnings and guide limits passed.');
