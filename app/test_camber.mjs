import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {camberCruise} from './ui/camber.js';
import {angleAt,nearest,tilt,sectionAt} from './ui/camber_view.js';

const turn={at:110,length:90,degrees:4};
assert.equal(angleAt(65,[turn]),0);
assert.equal(angleAt(80,[turn]),2);
assert.equal(angleAt(110,[turn]),4);
assert.equal(angleAt(110,[turn,{...turn,degrees:-3}]),1);
assert.equal(nearest([0,2,4,6,8],5.8),3);
const row=[-8,-6,-3.5,-2.5,-1.7,-.9,0,.9,1.7,2.5,3.5,6,8].map(y=>[100,y,370-.01*y*y+.04*Math.sin(y)]);
const tilted=tilt(row,4);
for(const j of [0,6,12])assert.deepEqual(tilted[j],row[j]);
for(let j=3;j<=9;j++){
 assert.ok(Math.abs(tilted[j][2]-row[j][2]+row[j][1]*Math.tan(4*Math.PI/180))<1e-10);
}
assert.deepEqual(tilt(row,0),row);
const next=row.map(([x,y,z])=>[x+2,y,z+1]);
assert.deepEqual(sectionAt([row,next],[0,2],.5)[6],[100.5,0,370.25]);
assert.deepEqual(sectionAt([row,next],[0,2],-1),row);
assert.deepEqual(sectionAt([row,next],[0,2],3),next);

const banking=createRequire(import.meta.url)('../experiments/free-draw/banking.js');
const cruise=camberCruise(banking);
cruise.press('KeyW');
cruise.press('KeyW');
cruise.release('KeyW');
const tap=cruise.advance(20,.02,2000);
assert.equal(tap.speed,5/3.6);
assert.ok(tap.s>20&&tap.s<20.1);
cruise.press('KeyW');
for(let i=0;i<200;i++)cruise.advance(20,.02,2000);
assert.equal(cruise.advance(20,.02,2000).speed,40);
cruise.press('ShiftRight');
assert.equal(cruise.advance(20,.02,2000).velocity,200);
cruise.release('KeyW');
assert.equal(cruise.advance(20,.02,2000).s,24);
cruise.release('ShiftRight');
assert.equal(cruise.advance(20,.02,2000).velocity,40);
assert.equal(cruise.advance(1999,.05,2000).speed,0);
cruise.press('ShiftLeft');cruise.press('KeyS');
assert.ok(cruise.advance(100,.04,2000).velocity<0);
assert.equal(cruise.advance(0,.04,2000).speed,0);
cruise.stop();
assert.deepEqual(cruise.advance(100,.04,2000),{s:100,speed:0,velocity:0,boost:false});
console.log('Camber profile, preview interpolation and Free Draw cruise controls passed.');
