import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import assert from 'node:assert/strict';
import g from './geometry.js';
import generateStage from './stage.js';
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

test('setting both ends keeps each hill and dip relative to the new slope',()=>{
  const doc={...g.example(),elevation:[[0,0],[.25,10],[.65,-130,-90],[1,-120]]};
  const original=JSON.stringify(doc), base=g.build(doc);
  const set=g.setHeights(doc,base.length,1372.5,1156.125);
  const result=g.build(JSON.parse(JSON.stringify(set)));
  assert.equal(JSON.stringify(doc),original);
  for (const k of ['path','width','camber','left','right']) assert.deepEqual(set[k],doc[k]);
  near(result.line[0].z,1372.5);
  near(result.line.at(-1).z,1156.125);
  for (const [t,z] of doc.elevation) {
    const aboveLine=(z+120*t)*base.length/1000;
    near(bank.sample(result,t*result.length).z,1372.5+(1156.125-1372.5)*t+aboveLine);
  }
  const back=g.setHeights(set,result.length,0,base.line.at(-1).z);
  for (const [i,key] of back.elevation.entries())
    key.forEach((v,j)=>near(v,doc.elevation[i][j]));
});

test('translating a sculpted 3D pass changes no grades, even on a short high road',()=>{
  const doc=gradePass(sketch([[0,0],[120,0]]),[[10,5],[65,25],[90,-12]]);
  const old=g.build(doc);
  const next=g.setHeights(doc,old.length,2350,2350+old.line.at(-1).z);
  const result=g.build(JSON.parse(JSON.stringify(next)));
  for (const [i,p] of result.line.entries()) {
    near(p.z,old.line[i].z+2350);
    near(p.grade,old.line[i].grade);
  }
});

test('the 2D hill brush survives an endpoint change and a second pass',()=>{
  const doc=sketch([[0,0],[1000,0]]);
  const hill={...doc,elevation:g.lift(doc.elevation,g.build(doc),500,50,12)};
  const set=g.setHeights(hill,1000,500,450);
  const route=g.build(set);
  near(bank.sample(route,500).z,487);
  const dip=g.lift(set.elevation,route,750,40,-5);
  const result=g.build({...set,elevation:dip});
  near(bank.sample(result,500).z,487);
  near(bank.sample(result,750).z,457.5);
  near(result.line[0].z,500);near(result.line.at(-1).z,450);
});

test('reshaping a plan keeps explicit heights while full slope keeps the grade',()=>{
  const doc={...sketch([[0,0],[500,0]]),elevation:[[0,0],[.5,40,14],[1,20]]};
  const set=g.setHeights(doc,500,600,540);
  const short=g.build({...set,path:[[0,0]]}).doc;
  const long=g.build({...short,path:[[0,0],[1000,0]]});
  for (let t=0;t<=1;t+=.01)
    near(bank.sample(long,t*1000).z,g.profile(set.elevation)(t)*.5);
  near(long.doc.heightLength,1000);
  const down=g.fullSlope(long.doc,-12);
  const longer=g.build({...down,path:[[0,0],[2000,0]]});
  near(longer.line[0].z,600);near(longer.line.at(-1).z,360);
  near(longer.peak,12);
  const free=g.build({...g.example(),path:[[0,0],[2000,0]]});
  near(free.line.at(-1).z,-240);
});

test('level, descending and below-zero ends work and malformed heights fail',()=>{
  const doc=sketch([[0,0],[700,0]]);
  for (const [a,b] of [[-20,-20],[10,-15],[-15,10],[0,0]]) {
    const {line}=g.build(g.setHeights(doc,700,a,b));
    for (const p of line) near(p.z,a+p.t*(b-a));
  }
  assert.throws(()=>g.setHeights(doc,0,0,100));
  assert.throws(()=>g.setHeights(doc,700,NaN,100));
  assert.throws(()=>g.build(g.setHeights(doc,700,0,-10001)));
  assert.throws(()=>g.build({...doc,heightLength:0}));
  assert.throws(()=>g.build({...doc,heightLength:'700'}));
  assert.throws(()=>g.build({...doc,keepGrade:1}));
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
  near(bank.tilt(grip(1),0,-300),100);
  near(bank.tilt(grip(1),400,0),-100);
  near(bank.tilt(grip(-1),-400,0),100);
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

test('up and down drags change the existing grade, with precision around level',()=>{
  const grab={start:-12};
  near(bank.incline(grab,1),-12);
  near(bank.incline(grab,-48),0);
  near(bank.incline(grab,-100),13);
  near(bank.incline(grab,40),-22);
  near(bank.incline(grab,-400),50);
  near(bank.incline(grab,400),-50);
});

function gradePass(doc,commands) {
  const pass=bank.stroke(g.build(doc),'elevation');
  for (const [s,v] of commands) pass.add(s,v);
  return {...doc,elevation:pass.finish(doc.elevation)};
}

test('grade integrates to height and preserves hard banking and turns in either direction',()=>{
  const doc={...g.example(),camber:g.constant(100)};
  const base=g.build(doc);
  for (const commands of [[[0,20],[base.length,20]],[[base.length,20],[0,20]]]) {
    const saved=gradePass(doc,commands);
    const edited=g.build(JSON.parse(JSON.stringify(saved)));
    for (const [i,p] of edited.line.entries()) {
      near(p.z,p.s*.2);near(p.grade,20);
      near(p.x,base.line[i].x);near(p.y,base.line[i].y);
      near(p.width,base.line[i].width);near(p.camber,100);
      near(g.height(p,.85)-g.height(p,-.85),1.7);
    }
    assert.throws(()=>g.build({...doc,camber:g.constant(101)}));
  }
});

test('a local edit does not reshape a distant hill or break continuity at the joins',()=>{
  const doc={...sketch([[0,0],[1300,0]]),elevation:[[0,0],[.45,100],[1,-140]]};
  const original=g.build(doc), first=gradePass(doc,[[900,-10]]);
  const edited=g.build(JSON.parse(JSON.stringify(first)));
  near(bank.sample(edited,900).grade,-10);
  const shift=edited.line.at(-1).z-original.line.at(-1).z;
  assert.ok(shift>0);
  for (let s=0;s<=1300;s+=2) {
    if (Math.abs(s-900)<20) continue;
    const a=bank.sample(original,s), b=bank.sample(edited,s);
    near(b.z-a.z,s<900?0:shift);near(b.grade,a.grade);
  }
  const again=g.build(gradePass(first,[[320,0]]));
  near(bank.sample(again,900).grade,-10);
  near(bank.sample(again,320).grade,0);
});

test('a reverse pass repaints only the traversed grades and blends to the original road',()=>{
  const doc=sketch([[0,0],[500,0]]);
  const edited=g.build(gradePass(doc,[[60,20],[400,20],[320,-25],[190,-25]]));
  near(bank.sample(edited,100).grade,20);
  near(bank.sample(edited,250).grade,-25);
  near(bank.sample(edited,440).grade,0);
  near(bank.sample(edited,10).grade,0);
  assert.ok(bank.sample(edited,50).grade>0 && bank.sample(edited,50).grade<20);
});

test('both long passes fit in the sketch size limit and reopen together',()=>{
  const doc=sketch([[0,0],[29000,0]]);
  const pass=bank.stroke(g.build(doc));
  pass.add(0,-100);pass.add(29000,100);
  doc.camber=pass.finish(doc.camber);
  const saved=JSON.stringify(gradePass(doc,[[0,-30],[29000,30]]));
  assert.ok(saved.length<2000000);
  const route=g.build(JSON.parse(saved));
  near(bank.sample(route,14500).grade,0);
  near(bank.sample(route,14500).camber,0);
});

test('a side drag lifts a local crest or dip and leaves both approaches intact',()=>{
  const doc={...sketch([[0,0],[1000,0]]),elevation:[[0,0],[.35,50],[.8,31],[1,10]]};
  const original=g.build(doc), before=JSON.stringify(doc);
  for (const rise of [5,-8]) {
    const elevation=g.lift(doc.elevation,original,523,40,rise);
    const result=g.build(JSON.parse(JSON.stringify({...doc,elevation})));
    near(bank.sample(result,523).z,bank.sample(original,523).z+rise);
    for (let s=0;s<=1000;s++) {
      if (Math.abs(s-523)<40) continue;
      const a=bank.sample(original,s), b=bank.sample(result,s);
      near(a.z,b.z);near(a.grade,b.grade);
    }
  }
  assert.equal(JSON.stringify(doc),before);
  assert.equal(g.lift(doc.elevation,original,523,40,0),doc.elevation);
});

test('repeated side edits after a moving grade pass preserve banking and route ends',()=>{
  let doc=gradePass({...g.example(),camber:g.constant(-100)},[[0,20],[1000,-25]]);
  const original=g.build(doc);
  for (const [s,delta] of [[421,2],[421,1],[0,-1],[original.length,3]]) {
    doc={...doc,elevation:g.lift(doc.elevation,g.build(doc),s,15,delta)};
  }
  const edited=g.build(JSON.parse(JSON.stringify(doc)));
  for (const [s,change] of [[0,-1],[200,0],[421,3],[850,0],[edited.length,3]]) {
    near(bank.sample(edited,s).z,bank.sample(original,s).z+change);
    near(bank.sample(edited,s).camber,-100);
  }
});

test('a brush edge just inside an endpoint retains a valid full profile',()=>{
  const doc=sketch([[0,0],[1000,0]]), route=g.build(doc);
  for (const s of [40.0001,959.9999]) {
    const elevation=g.lift(doc.elevation,route,s,40,2);
    near(bank.sample(g.build({...doc,elevation}),s).z,2);
  }
});

test('a freehand descent fills fast strokes and previews the saved line in metres',()=>{
  const doc=g.setHeights(sketch([[0,0],[480,0]]),480,950,900);
  const route=g.build(doc), before=JSON.stringify(doc);
  const pen=g.drawElevation(route,480);
  assert.equal(pen.finish(),doc.elevation);
  pen.add(0,956);
  pen.add(200,936);
  const preview=g.profile(pen.finish());
  near(preview(200/480)*.48,936);
  near(preview(1)*.48,900);
  pen.add(480,908);
  const saved=JSON.stringify({...doc,elevation:pen.finish()});
  const result=g.build(JSON.parse(saved));
  for (const p of result.line) {
    near(p.z,956-p.s*.1);
    near(p.grade,-10);
  }
  assert.equal(JSON.stringify(doc),before);
});

test('the camera can sample a live crest, dip and correction with untouched ends',()=>{
  const doc={...sketch([[0,0],[1000,0]]),camber:g.constant(-90)};
  const original=g.build(doc), pen=g.drawElevation(original,160);
  for (const [s,z] of [[402,0],[450,6],[500,-5],[550,0],[500,-2]]) {
    pen.add(s,z);
    const scene={...original,curves:{...original.curves,elevation:g.profile(pen.finish())}};
    near(bank.sample(scene,s).z,z);
  }
  const edited=g.build({...doc,elevation:pen.finish()});
  assert.ok(bank.sample(edited,450).z>5.5);
  near(bank.sample(edited,500).z,-2);
  for (const s of [0,380,572,1000]) near(bank.sample(edited,s).z,0);
  near(bank.sample(edited,500).camber,-90);
  const tilted=g.build(g.setHeights(edited.doc,1000,250,200));
  near(bank.sample(tilted,500).z,223);
});

test('long freehand strokes tolerate uneven mouse samples and both edge directions',()=>{
  const doc=sketch([[0,0],[29000,0]]), route=g.build(doc);
  const pen=g.drawElevation(route,route.length);
  for (let s=29000;s>0;s-=3.7) pen.add(s,100*Math.sin(s/1300));
  pen.add(0,0);
  const elevation=pen.finish();
  assert.ok(elevation.length<500);
  const result=g.build({...doc,elevation});
  near(result.line[0].z,0);
  near(result.line.at(-1).z,100*Math.sin(29000/1300));
  assert.ok(result.peak<8);
});

test('a 2 m view preserves a five-centimetre crest within one metre of road',()=>{
  const doc=sketch([[0,0],[1000,0]]);
  const pen=g.drawElevation(g.build(doc),2);
  for (const [s,z] of [[499.5,0],[500,.05],[500.5,0]]) pen.add(s,z);
  const edited=g.build({...doc,elevation:pen.finish()});
  assert.ok(bank.sample(edited,500).z>.04);
  near(bank.sample(edited,499.5).z,0);
  near(bank.sample(edited,500.5).z,0);
});

// Exercise the actual canvas renderer, including which surfaces reach the screen.
const renderer=readFileSync(new URL('./drive-view.js',import.meta.url),'utf8');
function render(route,station){
  const road=[],sky=[];
  let path;
  const ctx={
    setTransform(){},setLineDash(){},createLinearGradient:()=>({addColorStop(){}}),fillRect(){},
    beginPath(){path=[]},lineTo(x,y){assert.ok(Number.isFinite(x+y));path.push([x,y])},
    closePath(){},fill(){if(this.fillStyle==='#ac896a')road.push(path)},stroke(){}
  };
  const view=runInNewContext(renderer+'\n;driveView',{
    Banking:bank,FreeDraw:g,devicePixelRatio:1,stroke(){},
    dot(ctx,x,y,r,fill){if(fill==='#fff4c8')sky.push([x,y])}
  });
  const canvas={clientWidth:1200,clientHeight:600,getContext:()=>ctx};
  const {halfSpan}=view(canvas,route,station);
  assert.ok(halfSpan>0);
  return {road,sky};
}
for(const turn of [-1,1]){
  test('the visible return leg survives a tight hairpin '+turn,()=>{
    const route=g.build(sketch([[0,0],[65,0],{turn,radius:9},[5,turn*18]]));
    const {road}=render(route,8);
    // A point on the return straight, 40 m ahead and 18 m to the side.
    const back=672*5.5/(600*.62), x=600+turn*18*672/(back+40), y=162+144*back/(back+40);
    assert.ok(road.some(face=>{
      const xs=face.map(p=>p[0]),ys=face.map(p=>p[1]);
      return Math.min(...xs)<x&&Math.max(...xs)>x&&Math.min(...ys)<y&&Math.max(...ys)>y;
    }));
  });
}
test('a second bend re-enters after the route goes behind the camera',()=>{
  const route=g.build(sketch([[0,0],[65,0],{turn:1,radius:8},[0,16],{turn:-1,radius:8},[120,32]]));
  const {road}=render(route,25);
  assert.ok(road.some(face=>face.every(([x,y])=>x>900&&x<1100&&y<190)));
  // No polygon bridges the two legs across the invisible part of the bend.
  for(const face of road){
    const depth=face.map(([,y])=>144*(672*5.5/(600*.62))/(y-162));
    assert.ok(Math.max(...depth)-Math.min(...depth)<10); // 5.5 m wide, at most 2.5 m between rows
  }
});
test('the sky disk stays on one world bearing and leaves the frame behind the camera',()=>{
  function sky(theta){
    return render(g.build(sketch([[0,0],[100*Math.cos(theta),100*Math.sin(theta)]])),30).sky;
  }
  const [[x,y]]=sky(0),[[u,v]]=sky(.3);
  near(Math.atan((x-600)/672)-Math.atan((u-600)/672),.3);
  assert.ok(y>0&&v>0&&x>u);
  assert.deepEqual(sky(Math.PI),[]);
});

test('generation keeps distance, sketch limits, grade and banking across styles',()=>{
  let seed=17;
  const random=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
  const shapes=new Set();
  for(const style of ['wild','flowing','fast']){
    for(const terrain of ['rolling','climb','flat','descent']){
      for(const length of [500,4200,10000]){
        const width=length===500?12:5.5;
        const {road,bends}=generateStage(g,length,style,terrain,width,random);
        assert.equal(road.warning,'');
        assert.ok(Math.abs(road.length-length)<.05);
        assert.ok(road.peak<18&&bends>1);
        assert.ok(road.doc.path.length<=2000);
        const end=road.line.at(-1);
        if(terrain==='flat')assert.equal(road.peak,0);
        if(terrain==='climb')assert.ok(end.z>0);
        if(terrain==='descent')assert.ok(end.z<0);
        if(style==='wild'&&length>=4200){
          assert.ok(bends>=25);
          assert.ok(road.line.some(p=>p.camber>3)&&road.line.some(p=>p.camber< -3));
        }
        assert.ok(road.line.every(p=>p.width===width&&Math.abs(p.camber)<10));
        assert.equal(end.camber,0);
        shapes.add(JSON.stringify(road.doc.path));
      }
    }
  }
  assert.equal(shapes.size,36);
});

test('preview and inward banking follow both sides of a tight hairpin',()=>{
  for(const turn of [-1,1]){
    const route=g.build(sketch([[0,0],[100,0],{turn,radius:8},[0,turn*16]]));
    const limits=g.vergeLimits(route);
    const p=bank.sample(route,route.length/2,undefined,limits);
    assert.ok(p.verges[Number(turn>0)]<8);
    near(p.verges[Number(turn<0)],16);
    const camber=g.bankTurns(route,5);
    near(camber[0][1],0);near(camber.at(-1)[1],0);
    assert.ok(g.profile(camber)(.5)*turn<-8);
    assert.equal(g.build({...route.doc,camber}).warning,'');
  }
});

test('local refit opens linked bends at the viewer with fixed joins and variable width',()=>{
  let seed=17;
  const random=()=>((seed=(seed*1664525+1013904223)>>>0)/4294967296);
  for(const style of ['wild','flowing','fast']){
    const {road}=generateStage(g,2647,style,'rolling',6,random);
    const before=g.build({...road.doc,width:[[0,5],[.6,7],[1,5.5]]});
    const saved=JSON.stringify(before.doc);
    const {doc,from,to,count}=g.openBends(before,1442,1.3,4);
    const after=g.build(doc);
    assert.equal(count,4);
    assert.equal(JSON.stringify(before.doc),saved);
    assert.deepEqual({...doc,path:before.doc.path},before.doc);
    assert.equal(after.warning,'');
    assert.ok(before.handles[from].s>=1442);
    const outside=r=>r.line.filter(p=>p.s<=r.handles[from].s||p.s>=r.handles[to].s).map(p=>[p.x,p.y]);
    assert.deepEqual(outside(after),outside(before));
    function curvature(r){
      const line=r.line.filter(p=>p.s>=r.handles[from].s&&p.s<=r.handles[to].s);
      return line.slice(1).reduce((sum,p,i)=>{
        const d=p.heading-line[i].heading;
        return sum+Math.atan2(Math.sin(d),Math.cos(d))**2/(p.s-line[i].s);
      },0)/(line.at(-1).s-line[0].s);
    }
    assert.ok(curvature(after)<curvature(before));
    assert.throws(()=>g.openBends(before,before.length,1.3,4),/No editable/);
  }
});

test('the approach to a native hairpin keeps its position and direction',()=>{
  const before=g.build(g.example());
  const fit=g.openBends(before,0,1.3,12);
  const after=g.build(fit.doc);
  const pin=before.doc.path.findIndex(p=>p.turn);
  assert.ok(fit.to<pin);
  const tail=r=>r.handles.slice(pin).map(p=>[p.x,p.y]);
  assert.deepEqual(tail(after),tail(before));
});

import math from './road-math.js';
test('inspect sampled bends without sending coordinates and compare a custom line',()=>{
  const r=g.build(g.example()),saved=JSON.stringify(r.doc);
  const data=math.inspect(r,150);
  assert.ok(data.bends.some(b=>b[2]>30)&&data.bends.some(b=>b[2]<-30));
  assert.equal(data.ahead[0][0],150);
  assert.equal(data.samples[0].length,6);
  assert.ok(data.tightest.length);
  const result=math.solve(r,0,{from:'here',to:500,right:'k sign a *',forward:'u pi * sin',score:'rms'});
  assert.equal(result.score,Math.min(...result.trials.filter(t=>!t.error).map(t=>t.score)));
  assert.deepEqual(result.checked.doc.path.slice(6),r.doc.path.slice(6));
  assert.equal(JSON.stringify(r.doc),saved);
  assert.throws(()=>math.solve(r,0,{from:0,to:'finish',right:'1'}),/semicircle/);
});

test('a novel chicane on a two-point straight retains its joins',()=>{
  const r=g.build(sketch([[0,0],[500,0]]));
  const {checked}=math.solve(r,100,{from:'here',to:400,right:'u 2 * pi * sin a *',trials:[4,7]});
  assert.equal(checked.warning,'');
  assert.deepEqual(checked.doc.path[0],[0,0]);
  assert.deepEqual(checked.doc.path.at(-1),[500,0]);
  assert.ok(checked.line.some(p=>p.y>6)&&checked.line.some(p=>p.y< -6));
  assert.ok(checked.line.filter(p=>p.x<100||p.x>400).every(p=>Math.abs(p.y)<1e-8));
});

test('profile programs sample other stations, reject invalid trials and optimise measured width',()=>{
  const r=g.build(sketch([[0,0],[500,0]]));
  const spec={from:100,to:400,rise:'u pi * 4 * sin',camber:'u pi * sin neg',width:'a',trials:[9,2,1],score:'maxWidth 6.5 - abs'};
  const {checked,a,trials}=math.solve(r,0,spec);
  assert.equal(a,1);
  assert.ok(trials[0].error);
  near(checked.curves.width(.5),6.5);
  near(checked.curves.camber(.5),-1);
  near(checked.curves.width(.05),5.5);
  assert.deepEqual(checked.doc.path,r.doc.path);
  const moved=math.solve(checked,0,{from:100,to:400,rise:'s 20 - heightAt z -'});
  near(bank.sample(moved.checked,220).z,bank.sample(checked,200).z);
  assert.throws(()=>math.solve(r,0,{...spec,width:'40'}),/No valid trial/);
  assert.throws(()=>math.solve(r,0,{...spec,rise:'1 0 /'}),/non-finite/);
  assert.throws(()=>math.solve(r,0,{...spec,rise:'document.cookie'}),/Unknown token/);
  assert.throws(()=>math.solve(r,0,{...spec,score:'constructor'}),/Unknown token/);
  assert.throws(()=>math.solve(r,0,{...spec,score:'1 2'}),/one number/);
});

test('a mountain pass changes pace and avoids joined U-turns across shuffles',()=>{
  for(let i=1;i<=12;i++){
    let seed=7919*i;
    const {road,hairpins,clearOfHairpins}=generateStage(g,4000,'wild','rolling',6,
      ()=>((seed=seed*16807%2147483647)/2147483647),{pass:true,noHairpins:true,sequence:['fast','wild']});
    assert.equal(hairpins,0);
    assert.ok(clearOfHairpins);
    const top=road.line.reduce((a,b)=>a.z>b.z?a:b);
    assert.ok(Math.abs(top.s-2000)<85&&top.z>75);
    assert.ok(Math.abs(road.line.at(-1).z)<.01);
    assert.ok(math.inspect(road,0).bends.every(b=>Math.abs(b[2])<150));
  }
});

test('bend tuning checks all three chosen radii and preserves the lane',()=>{
  let seed=73;
  const {road}=generateStage(g,3000,'fast','rolling',5.5,()=>((seed=seed*16807%2147483647)/2147483647));
  const opened=g.build(g.openBends(road,0,1.15,4).doc);
  for(const [r,indexes,amount] of [[road,[2],-10],[opened,[4,5,6],-15]]){
    const before=math.inspect(r,0).bends;
    const spec=math.fitBends(r,0,indexes,amount);
    assert.ok(spec);
    const {checked}=math.solve(r,0,spec);
    const after=math.inspect(checked,0).bends;
    assert.equal(after.length,before.length);
    assert.deepEqual(checked.doc.width,r.doc.width);
    for(let i=0;i<before.length;i++){
      const delta=100*(after[i][3]/before[i][3]-1);
      assert.ok(Math.abs(delta-(indexes.includes(i)?amount:0))<5);
    }
    assert.match(math.bendChanges(r,checked,0,spec.from,spec.to),/Measured bend radii/);
  }
});

test('warm-up, nervous middle and breather generate distinct thirds with valid links',()=>{
  for(let i=1;i<=16;i++){
    let seed=i*7919;
    const {road}=generateStage(g,3000,'flowing','rolling',6,()=>((seed=seed*16807%2147483647)/2147483647),
      {sequence:['gentle','nervous','breather'],noHairpins:true});
    const bends=math.inspect(road,0).bends;
    const [start,mid,end]=[0,1,2].map(j=>{
      const group=bends.filter(b=>Math.floor(b[4]/1000)===j);
      return group.reduce((sum,b)=>sum+b[3],0)/group.length;
    });
    assert.ok(mid<start&&start<end);
  }
});

test('section tuning holds the selected corner and the other two thirds in plan',()=>{
  let seed=73;
  const {road}=generateStage(g,3000,'fast','rolling',6,()=>((seed=seed*16807%2147483647)/2147483647));
  const pin={first:6,last:11,count:road.handles.length};
  const fit=math.shapeSection(road,0,1000,-4,pin);
  assert.ok(fit&&fit.delta<0);
  const {checked,stats,before}=math.solve(road,0,fit.spec);
  assert.ok(stats.rms<before.rms);
  assert.deepEqual(checked.doc.width,road.doc.width);
  for(const [i,p] of road.handles.entries()){
    if(p.s>=1000||i>=pin.first&&i<=pin.last)assert.deepEqual(checked.doc.path[i],road.doc.path[i]);
  }
  assert.equal(math.shapeSection(road,0,1000,-4,{...pin,count:0}),undefined);
});

test('Pen uses signed cubic controls and round-trips through insertion',()=>{
  const doc={...sketch([[0,0],[90,0]]),bezier:[
    [[-30,-40],[30,40],false],[[-30,40],[30,0],true]]};
  const r=g.build(doc), mid=r.line[(r.line.length-1)/2];
  near(mid.x,45);near(mid.y,30);
  const next=g.insertPoint(r,45,30,1).doc;
  assert.deepEqual(next.bezier,[doc.bezier[0],null,doc.bezier[1]]);
  const saved=g.build(JSON.parse(JSON.stringify(next)));
  assert.deepEqual(saved.line,r.line);
  assert.deepEqual(saved.arms[2],doc.bezier[1].slice(0,2));
  assert.throws(()=>g.build({...doc,bezier:[[[Infinity,1],null,false]]}),/valid Contour/);
});

test('Pen corners follow straight chords and automatic points keep legacy sampling',()=>{
  const doc=sketch([[0,0],[100,0],[100,100]]);
  assert.deepEqual(g.build({...doc,bezier:[null,null]}).line,g.build(doc).line);
  const r=g.build({...doc,bezier:[[null,null,false],[null,null,false],[null,null,false]]});
  near(r.length,200);
  assert.ok(r.line.every(p=>Math.abs(p.y)<1e-8||Math.abs(p.x-100)<1e-8));
});

test('inserting twice preserves the sampled road through save and reopen until dragged',()=>{
  const before=g.build(g.example());
  const insert=(r,p)=>g.build(g.insertPoint(r,p.x,p.y,1).doc);
  const once=insert(before,before.line[85]);
  const twice=insert(once,before.line[75]);
  const reopened=g.build(JSON.parse(JSON.stringify(twice.doc)));
  assert.deepEqual(reopened.line,before.line);
  assert.equal(reopened.handles.length,before.handles.length+2);
  const moved=structuredClone(reopened.doc);
  moved.path[3][1]+=2;
  assert.notDeepEqual(g.build(moved).line,before.line);
  assert.throws(()=>g.insertPoint(before,-500,-500,5),/closer/);
  const arc=before.line[before.line.indexOf(before.handles[7])+8];
  assert.throws(()=>insert(before,arc),/hairpin/);
});

test('opening the whole suffix retains an existing earlier blocker and moves the finish',()=>{
  const before=g.build(sketch([[0,0],[100,100],[0,100],[100,0],[200,0],[250,50],[330,0],[400,50]]));
  assert.match(before.warning,/overlap/i);
  const {checked,from,factor}=g.previewBends(before,before.handles[4].s,1.4);
  assert.equal(from,4);
  assert.equal(factor,1.4);
  assert.equal(checked.warning,before.warning);
  assert.deepEqual(checked.doc.path.slice(0,5),before.doc.path.slice(0,5));
  assert.deepEqual(checked.doc.path.at(-1),[480,70]);
  assert.throws(()=>g.previewBends(before,before.length,1.4),/last point/);
});

test('repair scans the whole road without narrowing it or mutating the source',()=>{
  const doc=sketch([[0,0],[50,0],[100,0],[100,12],[150,12],[200,12],[250,12],[250,24],[300,24],[350,24]]);
  const before=g.build(doc),saved=JSON.stringify(doc);
  const {checked,shift,sites,remaining}=g.repairEdges(before);
  assert.equal(sites.length,2);
  assert.ok(shift>0&&shift<=4);
  assert.equal(remaining,false);
  assert.equal(checked.warning,'');
  assert.deepEqual(checked.doc.width,doc.width);
  assert.deepEqual(checked.doc.path[0],doc.path[0]);
  assert.deepEqual(checked.doc.path.at(-1),doc.path.at(-1));
  assert.equal(JSON.stringify(doc),saved);
  assert.throws(()=>g.repairEdges(checked),/no tight/);
});

test('edge repair does not claim an overlap is fixed',()=>{
  const path=[[0,0],[80,80],[0,80],[80,0],[150,0],[200,0],[200,12],[250,12],[300,12]];
  const {checked}=g.repairEdges(g.build(sketch(path)));
  assert.match(checked.warning,/overlap/);
});
