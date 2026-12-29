const test = require('node:test');
const assert = require('node:assert/strict');
const switchTools = require('./switches.js');

const cut = {
  format:'contour-switch/1', project:'example', in:0, out:240, sound:true,
  cuts:[{frame:0,camera:1},{frame:80,camera:2},{frame:144,camera:1}]
};
const project = {
  frames:240, sound:'cockpit', cut,
  cameras:[{first:0,stop:240},{first:24,stop:168},{first:47,stop:60}]
};
const tool = switchTools(project);

test('A short view returns to the prior angle exactly once',()=>{
  const edit=tool.insert(cut,49,3);
  assert.deepEqual(edit.cuts.slice(0,3),[{frame:0,camera:1},{frame:49,camera:3},{frame:60,camera:1}]);
  assert.equal(edit.cuts[tool.at(edit.cuts,59)].camera,3);
  assert.equal(edit.cuts[tool.at(edit.cuts,60)].camera,1);
  assert.equal(cut.cuts.length,3);
  assert.throws(()=>tool.insert(cut,60,3));
  assert.throws(()=>tool.insert(cut,49,3,true));
});

test('Drag limits preserve both neighbors and frame order',()=>{
  assert.equal(tool.move(cut,1,0).cuts[1].frame,24);
  assert.equal(tool.move(cut,2,210).cuts[2].frame,168);
  assert.equal(tool.move(cut,2,80).cuts[2].frame,81);
  assert.equal(tool.move(cut,1,190).cuts[1].frame,143);
  assert.throws(()=>tool.move(cut,0,1));
  assert.throws(()=>tool.move(cut,2,140.2));
});

test('Replacing, removing or merging cannot leave an uncovered interval',()=>{
  const merged=[{frame:0,camera:1}];
  assert.deepEqual(tool.insert(cut,85,1,true).cuts,merged);
  assert.deepEqual(tool.remove(cut,1).cuts,merged);
  assert.throws(()=>tool.remove(cut,2));
  assert.throws(()=>tool.remove(cut,0));
  assert.deepEqual(tool.insert(cut,80,2),cut);
});

test('Reject another project, partial time range or unsafe saved cut',()=>{
  for(const data of [{project:'other'},{sound:1},{out:250},{out:1,in:1},{cuts:[]},
      {cuts:[{frame:0,camera:4}]},{cuts:[{frame:0,camera:2}]},{cuts:[{frame:1,camera:1}]}]){
    assert.throws(()=>tool.validate({...cut,...data}));
  }
  assert.deepEqual(tool.validate({...cut,ignored:'not a path'}),cut);
});

test('Many frame operations keep the original unchanged',()=>{
  let current=cut;
  for(let f=1;f<240;f++){
    const camera=project.cameras.findLastIndex(r=>r.first<=f&&r.stop>f)+1;
    current=tool.insert(current,f,camera);
    assert.deepEqual(tool.validate(current),current);
    assert.equal(current.cuts[tool.at(current.cuts,f)].camera,camera);
  }
  assert.deepEqual(cut.cuts,[{frame:0,camera:1},{frame:80,camera:2},{frame:144,camera:1}]);
});
