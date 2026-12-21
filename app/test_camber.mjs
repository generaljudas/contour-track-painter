import assert from 'node:assert/strict';
import {angleAt,nearest,tilt} from './ui/camber_view.js';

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
console.log('Camber profile, wheel heights and viewport selection passed.');
