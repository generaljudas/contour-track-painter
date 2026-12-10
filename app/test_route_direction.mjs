import assert from 'node:assert/strict';
import {routeDirection, driverRight, View} from './ui/map.js';
import {navigationDelta} from './ui/navigation.js';

// UE's X-forward/Y-right axes must match the editor's plan and driver views.
const east={stage:{length:100},at:s=>[s,0]};
const north={stage:{length:100},at:s=>[0,s]};
const west={stage:{length:100},at:s=>[-s,0]};
assert.deepEqual(routeDirection(east,0),[1,0]);
assert.deepEqual(routeDirection(east,100),[1,0]);
assert.deepEqual(routeDirection(north,50),[0,1]);
assert.deepEqual(routeDirection(west,50),[-1,0]);
assert.equal(routeDirection({stage:{length:100},at:()=>[0,0]},50),null);
const view=Object.create(View.prototype);
Object.assign(view,{x:0,y:0,w:200,h:200,z:2});
assert.deepEqual(view.pixel(10,5),[120,110]);
assert.deepEqual(view.world(120,110),[10,5]);
assert.ok(driverRight(1,0,10,5)>0);
assert.ok(driverRight(1,0,10,-5)<0);
assert.ok(driverRight(0,1,-5,10)>0);
assert.ok(navigationDelta(new Set(['w']),.05,1,2).y<0);
console.log('Forward arrows, game-relative sides, inverse map coordinates and navigation agree.');
