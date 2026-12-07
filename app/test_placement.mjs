import assert from 'node:assert/strict';
import {singlePlacement} from './ui/placement.js';
assert.equal(singlePlacement({radius:1,density:1},'paint'),true);
for(const [radius,density,tool] of [[2,1,'paint'],[1,2,'paint'],[1,1,'erase']])
 assert.equal(singlePlacement({radius,density},tool),false);
console.log('Smallest brush and density select one-item placement.');
