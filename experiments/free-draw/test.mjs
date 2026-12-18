import {test} from 'node:test';
import assert from 'node:assert/strict';
import g from './geometry.js';
import bank from './banking.js';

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

test('cruise, accelerate, boost, brake through zero and stop at either end',()=>{
  let state={s:50,speed:0};
  const step=(...keys)=>state=bank.advance(state,new Set(keys),.05,100);
  step('KeyW');step('KeyW');step();
  near(state.speed,1);
  const before=state.s;
  step('ShiftLeft');
  near(state.s-before,.25);
  step();near(state.velocity,1);
  step('KeyS');step('KeyS');
  near(state.velocity,0);
  step('KeyS');step('ShiftRight');
  near(state.velocity,-2.5);
  for (const speed of [-40,40]) {
    state={s:speed<0?1:99,speed};
    step();near(state.s,speed<0?0:100);near(state.speed,0);
  }
  near(bank.adjust(40,1),40);near(bank.adjust(-40,-1),-40);
});

test('grab either edge or drag sideways with the same handedness',()=>{
  const grip=side=>({side,halfSpan:200,start:0});
  near(bank.tilt(grip(1),0,20),-10);
  near(bank.tilt(grip(-1),0,-20),-10);
  near(bank.tilt(grip(1),100,0),-10);
  near(bank.tilt(grip(-1),-100,0),10);
  near(bank.tilt(grip(1),0,-300),15);
  const lock=grip(-1);
  bank.tilt(lock,10,0);
  near(bank.tilt(lock,20,200),-2);
});

test('the last pass wins in reverse, fills skipped stations and eases both ends',()=>{
  const doc=sketch([[0,0],[300,0]]), route=g.build(doc);
  const pass=bank.stroke(route);
  pass.add(60,-8);pass.add(210,-8);pass.add(160,10);pass.add(130,10);
  const result=g.build({...doc,camber:pass.finish(doc.camber)});
  for (const [s,v] of [[30,0],[60,-8],[100,-8],[140,10],[240,0]]) {
    near(pass.preview(s/300),v);
    near(bank.sample(result,s).camber,v);
  }
  assert.ok(pass.preview(50/300)<0 && pass.preview(50/300)>-8);
  for (const p of result.line) {
    near(p.z,0);near(p.width,5.5);near(p.left,0);near(p.right,0);
  }
  assert.deepEqual(doc.camber,g.constant(0));
});

test('stationary banking at either endpoint and a full long pass can be reopened',()=>{
  const doc=sketch([[0,0],[29000,0]]), route=g.build(doc);
  for (const end of [0,route.length]) {
    const pass=bank.stroke(route);
    pass.add(end,11);
    near(g.profile(pass.finish(doc.camber))(end/route.length),11);
  }
  const pass=bank.stroke(route);
  pass.add(0,-15);pass.add(route.length,15);
  const json=JSON.stringify({...doc,camber:pass.finish(doc.camber)});
  assert.ok(json.length<1000000);
  const reopened=g.build(JSON.parse(json));
  near(reopened.curves.camber(.5),0);
  near(reopened.curves.camber(.75),7.5);
});

test('camera follows the short rotation across the heading wrap',()=>{
  const route=g.build(sketch([[200,0],[100,1],[0,0]]));
  const mid=bank.sample(route,route.length/2);
  near(Math.cos(mid.heading),-1);
  near(mid.x,100);
  near(mid.y,1);
});
