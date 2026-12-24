const {test}=require('node:test');
const assert=require('node:assert/strict');
const FreeDraw=require('../free-draw/geometry.js');
const Rally=require('./generate.js');
const Measure=require('./measure.js');

test('reference summary matches the hash-checked showcase centre lines',()=>{
  require('./calibrate.cjs');
});

test('repeatable sketches, independent seeds and no reference coordinates',()=>{
  const settings={style:'Balanced',km:3,terrain:'Rolling',seed:340};
  const a=Rally.generate(settings);
  const model=Measure([a.line.map(p=>[p.x,p.y,p.z])]);
  assert.deepEqual(Object.keys(model),['km','bends','flip','angle','gap','grade','radius']);
  assert.deepEqual(Rally.generate(settings).doc,a.doc);
  assert.notDeepEqual(Rally.generate({...settings,seed:341}).doc.path,a.doc.path);
  assert.notDeepEqual(Rally.generate(settings,model).doc.path,a.doc.path);
  assert.throws(()=>Measure([[[0,0,0],[2,0,0]]]));
  assert.throws(()=>Rally.generate({...settings,km:16}));
});

test('all styles fit Free Draw, length, grade and timing clearance limits',()=>{
  for (const [i,style] of Rally.styles.entries()) {
    for (const [j,km] of [1,3.7,5,15].entries()) {
      const seed=km===15?1975868:5161*i+j;
      const settings={style,terrain:Rally.hills[(i+j)%4],km,seed};
      const json=JSON.stringify(Rally.generate(settings).doc);
      assert.ok(Buffer.byteLength(json)<2000000);
      const route=FreeDraw.build(JSON.parse(json));
      assert.equal(route.warning,'');
      assert.ok(route.peak<15);
      assert.ok(Math.abs(Rally.distance(route.line)-km*1000)<.25);
      const a=route.line[0],b=route.line.at(-1);
      for (const [p,dir] of [[a,-1],[b,1]]) {
        for (let d=0;d<=(dir<0?40:120);d+=5) {
          const x=p.x+d*dir*Math.cos(p.heading),y=p.y+d*dir*Math.sin(p.heading);
          for (const q of route.handles) {
            if (Math.abs(q.s-p.s)>50) assert.ok(Math.hypot(x-q.x,y-q.y)>30);
          }
        }
      }
    }
  }
});

test('technical routes have denser bends than flowing routes over a fixed set',()=>{
  function bends(style) {
    return Array.from({length:5},(_,seed)=>{
      const route=Rally.generate({seed,style,km:5,terrain:'Mountain'});
      return Measure([route.line.map(p=>[p.x,p.y,p.z])]).bends;
    }).reduce((a,b)=>a+b);
  }
  assert.ok(bends('Technical')>1.3*bends('Flowing'));
});
