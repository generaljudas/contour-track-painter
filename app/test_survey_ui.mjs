import assert from 'node:assert/strict';
import {closest,timing} from './ui/survey.js';
const line=[[0,0,0],[1,0,2],[2,0,3.5],[3,0,5]];
for(const [metres,i] of [[-1,0],[1.7,1],[3,2],[4.5,3],[9,3]])assert.equal(closest(line,metres),i);
assert.deepEqual(timing(80),{timed:15,runoff:25});
assert.deepEqual(timing(3041),{timed:2976,runoff:25});
assert.deepEqual(timing(3100),{timed:2976,runoff:84});
assert.deepEqual(timing(6161.7),{timed:6001.7,runoff:120});
