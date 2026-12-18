import {test} from 'node:test';
import assert from 'node:assert/strict';
import g from './geometry.js';

const near = (x,y) => assert.ok(Math.abs(x-y)<1e-8, x+' vs '+y);
const sketch = path => ({...g.blank(),path});

test('the linked bends keep a steady 12% descent, including through the apex',()=>{
  const doc=g.example(), before=JSON.stringify(doc);
  const route=g.build(doc);
  assert.equal(route.warning,'');
  assert.ok(route.length>1299 && route.length<1300);
  for (const p of route.line) {
    near(p.grade,-12);
    near(p.z,-.12*p.s);
  }
  assert.equal(JSON.stringify(doc),before);
  assert.deepEqual(g.build(JSON.parse(before)).line,route.line);
});

for (const turn of [-1,1]) {
  test('a radius change preserves the semicircle and direction '+turn,()=>{
    for (const radius of [8,24,100]) {
      const path=[[0,0],[100,0],{turn,radius},[30,turn*2*radius]];
      const {line,handles,warning}=g.build(sketch(path));
      const arc=line.slice(line.indexOf(handles[1]),line.indexOf(handles[2])+1);
      for (const p of arc) near(Math.hypot(p.x-100,p.y-turn*radius),radius);
      near(arc.at(-1).x,100);
      near(arc.at(-1).y,turn*2*radius);
      near(line.at(-1).x,30);
      assert.equal(warning,'');
    }
  });
}

test('changing either bank leaves the driving surface and other side intact',()=>{
  const p={z:100,width:6,camber:-10,left:50,right:-25};
  near(g.height(p,-3),100.3);
  near(g.height(p,3),99.7);
  near(g.height(p,-5.9),101.3);
  near(g.height(p,5.9),99.2);
  for (const side of [1,-1]) {
    const changed={...p,[side<0?'right':'left']:80};
    for (const d of [-3,-.85,0,.85,3,side*10]) near(g.height(changed,d),g.height(p,d));
  }
});

test('width keys do not move the centreline or change the descent',()=>{
  const doc=g.example(), a=g.build(doc);
  doc.width=[[0,4],[.1,6],[.45,12],[.5,3],[1,5]];
  const b=g.build(doc);
  near(b.curves.width(.45),12);
  for (const [i,p] of b.line.entries()) {
    assert.ok(p.width>=3 && p.width<=12);
    const q=a.line[i];
    assert.deepEqual([p.x,p.y,p.z],[q.x,q.y,q.z]);
  }
});

test('flag crossings and reject invalid sketches',()=>{
  assert.match(g.build(sketch([[0,0],[100,100],[0,100],[100,0]])).warning,/overlap/i);
  for (const patch of [
    {format:'other'}, {path:[[0,0],[0,0]]}, {path:[[0,0],[30000,0]]},
    {path:[[0,0],[100,0],{turn:1,radius:0}]}, {camber:[[0,0],[1,Infinity]]},
    {width:[[0,5],[1,20]]}, {left:[[0,0],[0,50],[1,0]]}, {right:[[0,0]]}
  ]) assert.throws(()=>g.build({...g.blank(),...patch}));
});
