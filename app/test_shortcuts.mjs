import assert from 'node:assert/strict';
import {paintingTool,brushWheel,toolKey} from './ui/shortcuts.js';

for(const live of [false,true]){
 const tools=['paint','dropper','erase','pan'];
 for(const [i,tool] of tools.entries()){
  const key=String(i+1);
  assert.equal(paintingTool({key},live),tool);
  assert.equal(paintingTool({key:'&',code:'Digit'+key},live),tool);
  for(const mod of ['ctrlKey','shiftKey','altKey','metaKey','isComposing']){
   assert.equal(paintingTool({key,[mod]:true},live),undefined);
  }
 }
 for(const key of 'wasdqr f')assert.equal(paintingTool({key},live),undefined);
 for(const [key,tool] of Object.entries({b:'paint',i:'dropper',h:'pan'})){
  assert.equal(paintingTool({key},live),tool);
 }
 assert.equal(paintingTool({key:'c',ctrlKey:true},live),undefined);
}
assert.equal(toolKey({key:'é',code:'Digit2'}),'2');
assert.equal(paintingTool({key:'e'},false),'erase');
assert.equal(paintingTool({key:'e'},true),undefined);
for(const [key,tool] of Object.entries({x:'erase',c:'stamp',p:'stamp',v:'select'})){
 assert.equal(paintingTool({key},true),tool);
 assert.equal(paintingTool({key},false),undefined);
}
for(const tool of ['paint','erase','select','stamp','pan','dropper']){
 assert.equal(brushWheel({deltaY:120},tool),undefined);
 assert.equal(brushWheel({deltaY:120,shiftKey:true},tool),undefined);
 assert.equal(brushWheel({deltaY:-120,ctrlKey:true},tool),['paint','erase'].includes(tool)?'radius':undefined);
 assert.equal(brushWheel({deltaY:120,altKey:true},tool),tool==='paint'?'density':undefined);
}
console.log('Left-hand tools, legacy keys, navigation and brush wheel modifiers passed.');
