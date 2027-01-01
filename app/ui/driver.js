import {Camera, dot, hitSurface, parsePacket, surfaceVertices, poseOf, paintedFaces} from './driver_math.js';
import {Renderer} from './driver_gl.js';
import {PowerDriver} from './power_view.js';
import {DressingDriver} from './dressing_driver.js';

import {Distance,InstanceBatch,SceneryCells,distanceFor,modelBounds} from './driver_distance.js';
const ink = {Trees:[.27,.41,.21], Bushes:[.38,.48,.25], Grass:[.62,.61,.31]};
const endpoint=(action,params)=>'/api/driver/'+action+'?'+new URLSearchParams(params);
const packet=async(url)=> {
 const r=await fetch(url);
 if(!r.ok)throw Error((await r.json()).error);
 return parsePacket(await r.arrayBuffer());
};

export class Driver {
 constructor(canvas, redraw, status, fail) {
  this.canvas=canvas;
  this.redraw=redraw;
  this.status=status;
  this.fail=fail;
  this.camera=new Camera();
  this.distance=new Distance();
  this.models=new Map();
  this.textures=new Map();
  this.queue=[];
  this.busy=0;
  this.paint=[];
  this.poses=new WeakMap();
  canvas.addEventListener('webglcontextlost',e=>{
   e.preventDefault();
   this.resetScene();
   this.renderer=null;
   this.fail('Graphics context lost');
  });
 }
 get ready(){return !!this.ground}
 resetScene() {
  this.power?.dispose();
  this.power=null;
  this.dressing?.dispose();
  this.dressing=null;
  this.apron=null;
  this.apronSource=null;
  this.forest=false;
  this.pavement=false;
  this.imperial=false;
  this.preparingApron=false;
  this.apronRequest=(this.apronRequest||0)+1;
  this.generation=(this.generation||0)+1;
  this.queue=[];
  for(const geo of [this.road,this.ground,this.surround,...this.paint])geo?.dispose();
  for(const m of this.models.values()){m.geo?.dispose();m.far?.dispose()}
  this.distance.reset();
  for(const t of this.textures.values())if(t.gpu)this.renderer.gl.deleteTexture(t.gpu);
  this.models.clear(); this.textures.clear();
  this.frame=this.road=this.ground=this.surround=this.survey=this.paintKey=null;
  this.hitMesh=this.items=this.candidates=null;
  this.poses=new WeakMap();
  this.paint=[];
  this.warnings=new Set();
  this.fitting=false;
  this.loadingHorizon=false;
 }
 open(view,state) {
  if(!this.renderer)this.renderer=new Renderer(this.canvas);
  this.camera.reset(view.survey,view.station);
  if(this.survey===view.survey && this.greece===!!state.doc.far_away && this.forest===(state.doc.far_away?.preset==='forest_360') &&
     this.pavement===!!state.doc.pavement && !this.failed)return;
  this.resetScene();
  this.survey=view.survey;
  this.failed=false;
  this.greece=!!state.doc.far_away;
  this.forest=state.doc.far_away?.preset==='forest_360';
  this.pavement=!!state.doc.pavement;
  const survey=this.survey, generation=this.generation;
  const {key,revision}=survey.stage;
  this.status('Reading road and survey…');
  this.gravel=this.colour('road','road');
  this.verge=this.colour('verge','verge');
  packet(endpoint('surface',{key,revision,greece:Number(this.greece&&!this.pavement)})).then(({info,floats,indices})=>{
   if(this.generation!==generation)return;
   const v=floats(3*info.vertices), f=indices(info.indices);
   const roadFrame=floats(3*info.vertices), vergeFrame=floats((info.sketch_room?4:3)*info.ground);
   if(info.ground*3!==survey.v.length)throw Error('Survey changed');
   const laneNormals=info.shared_normals?floats(v.length):undefined;
   const bankNormals=info.shared_normals?floats(survey.v.length):undefined;
   this.road=this.renderer.geometry(surfaceVertices(v,roadFrame,f,laneNormals),f,1,[{count:f.length}]);
   this.ground=this.renderer.geometry(surfaceVertices(survey.v,vergeFrame,survey.f,bankNormals),survey.f,2,
    [{count:survey.f.length,texture:this.verge}],null,info.sketch_room);
   // A second triangle index includes the road solely for brush ray hits.
   const combined=new Float32Array(survey.v.length+v.length);
   combined.set(survey.v); combined.set(v,survey.v.length);
   const faces=new Uint32Array(survey.f.length+f.length);
   faces.set(survey.f);
   const roadGrid=new survey.tris.constructor(32);
   for(let i=0;i<f.length;i+=3) {
    const a=f[i]*3,b=f[i+1]*3,c=f[i+2]*3;
    roadGrid.insert(i+survey.f.length,Math.min(v[a],v[b],v[c]),Math.min(v[a+1],v[b+1],v[c+1]),
      Math.max(v[a],v[b],v[c]),Math.max(v[a+1],v[b+1],v[c+1]));
    for(let j=0;j<3;j++)faces[survey.f.length+i+j]=f[i+j]+info.ground;
   }
   this.hitMesh={v:combined,f:faces,tris:{query:(...bounds)=>[...survey.tris.query(...bounds),...roadGrid.query(...bounds)]}};
   if(this.forest){
    this.ground.tint=[.31,.38,.22];
    this.road.tint=[.34,.34,.31];
   }
   this.redraw();
  }).catch(e=>{if(this.generation===generation){this.failed=true;this.fail(e.message)}});
  if(this.greece)this.horizon(state.doc);
 }
 horizon(doc) {
   const generation=this.generation, change=this.horizonRequest=(this.horizonRequest||0)+1;
   const {key,revision}=this.survey.stage;
   const variation=this.variation=doc.far_away.variation||0;
   const imperial=this.imperial=doc.far_away.preset==='imperial_360';
   this.loadingHorizon=true;
   this.warnings.delete('Surround unavailable');
   const elatia=this.elatia=!imperial&&!this.forest&&doc.added.some(p=>p.id.startsWith('greece-soft-fill-'));
   packet(endpoint('surround',{key,revision,variation,elatia:Number(elatia),imperial:Number(imperial),forest:Number(this.forest),pavement:Number(this.pavement)})).then(({info,floats,indices})=>{
    if(this.generation!==generation||change!==this.horizonRequest)return;
    this.surround?.dispose();
    const v=floats(3*info.vertices),f=indices(info.indices);
    const normals=floats(v.length);
    const frame=new Float32Array(v.length);
    if(info.sketch_gravel){
     const distance=floats(info.vertices);
     for(let i=0;i<distance.length;i++)frame[i*3+2]=distance[i];
    }
    this.surround=this.renderer.geometry(surfaceVertices(v,frame,f,normals),f,3,
     [{count:f.length,texture:this.verge}]);
    if(this.forest)this.surround.tint=[.31,.38,.22];
    this.surround.sketchGravel=!!info.sketch_gravel;
    this.surround.ridges=!!info.ridges;
   }).catch(()=>{if(this.generation===generation&&change===this.horizonRequest){this.surround?.dispose();this.surround=null;this.warnings.add('Surround unavailable')}})
   .finally(()=>{if(this.generation===generation&&change===this.horizonRequest){this.loadingHorizon=false;this.redraw()}});
 }
 apronFor(doc) {
  if(this.apronSource===doc.added && this.apronLength===doc.added.length &&
     this.apronImperial===this.imperial)return;
  if(this.greece&&doc.far_away&&!this.imperial&&!this.forest&&
     this.elatia!==doc.added.some(p=>p.id.startsWith('greece-soft-fill-')))this.horizon(doc);
  this.apronSource=doc.added;
  this.apronLength=doc.added.length;
  this.apronImperial=this.imperial;
  const woods=this.forest&&!this.pavement;
  const enabled=woods||this.greece&&this.imperial&&doc.added.some(p=>p.id.startsWith('greece-soft-fill-v2-i-'));
  const sites=woods?doc.added.filter(p=>!p.id.startsWith('welsh-forest-')||p.id.includes('-site1-')&&p.asset?.startsWith('/Game/Props/')):
   enabled?doc.added.filter(p=>p.id.startsWith('greece-soft-fill-v2-i-site1-')&&p.asset?.startsWith('/Game/Props/')):[];
  const exclusions=sites.length?JSON.stringify(sites):'';
  if(enabled===this.apronEnabled&&this.apron&&this.exclusions===exclusions)return;
  this.apronEnabled=enabled;
  this.exclusions=exclusions;
  const change=++this.apronRequest;
  this.apron=null;
  const warning=woods?'Distant woodland unavailable':'Dune foliage unavailable';
  this.warnings.delete(warning);
  this.preparingApron=false;
  if(!enabled)return;
  this.preparingApron=true;
  const {key,revision}=this.survey.stage;
  const request=exclusions?{method:'POST',headers:{'Content-Type':'application/json'},body:exclusions}:undefined;
  fetch(endpoint('habitat',{key,revision,forest:+woods}),request).then(r=>{
   if(!r.ok)throw Error(warning);
   return r.json();
  }).then(rows=>{
   if(change!==this.apronRequest)return;
   this.apron=new Map();
   for(const {placement:p,position,axes} of rows){
    this.poses.set(p,[position[2],...axes.flat()]);
    const id=Math.floor(p.x/64)+','+Math.floor(p.y/64);
    if(!this.apron.has(id))this.apron.set(id,[]);
    this.apron.get(id).push(p);
   }
  }).catch(()=>{if(change===this.apronRequest)this.warnings.add(warning)})
    .finally(()=>{if(change===this.apronRequest){this.preparingApron=false;this.redraw()}});
 }
 // Limit traffic through the desktop bridge, independently of library thumbnails.
 enqueue(task,label,entry) {
  const generation=this.generation;
  this.queue.push(async()=>{
   const current=()=>generation===this.generation;
   try {await task(current)}
   catch(e){
    if(current()){
     if(entry)entry.failed=true;
     this.warnings.add(label+' · '+e.message);
    }
   }
   finally {this.busy--;this.pump();this.redraw()}
  });
  this.pump();
 }
 pump() {
  while(this.busy<4 && this.queue.length){this.busy++;this.queue.shift()()}
 }
 colour(key,asset,slot=0) {
  if(this.textures.has(key))return this.textures.get(key);
  const entry={};
  this.textures.set(key,entry);
  const url=endpoint('colour',{asset,slot,greece:+this.greece,forest:+this.forest});
  this.enqueue(async current=>{
   const r=await fetch(url);
   if(!r.ok)throw Error('No colour texture');
   const image=await createImageBitmap(await r.blob(),{premultiplyAlpha:'none',colorSpaceConversion:'none'});
   try {if(current())entry.gpu=this.renderer.texture(image)}
   finally {image.close()}
  },asset.split('/').pop(),entry);
  return entry;
 }
 model(asset) {
  const path=asset.path;
  if(this.models.has(path)){
   const entry=this.models.get(path);
   entry.used=this.tick;
   return entry;
  }
  const entry={used:this.tick};
  this.models.set(path,entry);
  this.enqueue(async current=>{
   const {info,floats,indices}=await packet(endpoint('model',{asset:path,greece:+this.greece,forest:+this.forest,pavement:+this.pavement}));
   if(!current())return;
   const v=floats(8*info.vertices), f=indices(info.parts.reduce((n,p)=>n+p.count,0));
   info.parts.forEach((part,i)=>{
    if(part.material)part.texture=this.colour(part.material,path,i);
    else this.warnings.add(asset.name+' · Geometry only');
   });
   entry.info=info;
   const geo=entry.geo=this.renderer.geometry(v,f,0,info.parts);
   geo.bounds=modelBounds(v);
   geo.triangles=f.length/3;
   geo.green=!!ink[asset.group];
   geo.tint=ink[asset.group];
  },asset.name);
  return entry;
 }
 trimCache() {
  // Keep nearby meshes and a small working set when exploring many assets.
  // Material textures can be shared by multiple different stock meshes.
  if(this.busy || (this.models.size<=56 && this.textures.size<=80))return;
  const recent=[...this.models].sort((a,b)=>b[1].used-a[1].used);
  const keep=new Set([this.gravel,this.verge]);
  for(const geo of this.paint)keep.add(geo.parts[0].texture);
  for(const [i,[path,entry]] of recent.entries()){
   if(i>=40 && entry.used!==this.tick) {
    entry.geo?.dispose();
    entry.far?.dispose();
    this.models.delete(path);
   }else for(const part of entry.geo?.parts||[])keep.add(part.texture);
  }
  for(const [key,entry] of this.textures)if(!keep.has(entry)){
   if(entry.gpu)this.renderer.gl.deleteTexture(entry.gpu);
   this.textures.delete(key);
  }
 }
 fit(batch) {
  const {key,revision}=this.survey.stage, generation=this.generation;
  this.fitting=true;
  const doc={format:'elatia-painter/1',stage:key,revision,added:batch,removed:[]};
  fetch('/api/driver/poses',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(doc)})
   .then(async r=>{
    if(!r.ok)throw Error((await r.json()).error);
    const result=await r.json();
    if(generation!==this.generation)return;
    result.forEach((pose,i)=>this.poses.set(batch[i],pose));
   }).catch(e=>{
    if(generation!==this.generation)return;
    this.warnings.add('Ground fit · '+e.message);
    for(const p of batch)this.poses.set(p,{approx:true});
   }).finally(()=>{
    if(generation===this.generation){this.fitting=false;this.redraw()}
   });
 }
 hit(x,y) {
  if(!this.ready)return null;
  const ray=this.camera.ray(x,y,this.canvas.clientWidth,this.canvas.clientHeight);
  return hitSurface(this.hitMesh,this.camera.eye,ray);
 }
 pick(x,y) {
  if(!this.frame)return null;
  const c=this.canvas;
  const pixel=[Math.floor(x*c.width/c.clientWidth),c.height-1-Math.floor(y*c.height/c.clientHeight)];
  const id=this.renderer.render(this.frame,pixel);
  return this.items[id] || null;
 }
 materialPaint(view,state,[x,y]=this.camera.eye) {
  const key=[state.doc.added,state.doc.added.length,Math.floor(x/64),Math.floor(y/64)];
  if(this.paintKey?.every((v,i)=>key[i]===v))return;
  this.paintKey=key;
  for(const geo of this.paint)geo.dispose();
  this.paint=[];
  const marks=[];
  for(const i of view.painted(state).query(x-310,y-310,x+310,y+310)){
   const p=state.doc.added[i];
   if(state.assets.get(p.asset)?.group==='Terrain')marks.push(p);
  }
  for(const [path,indices] of paintedFaces(this.survey,marks)){
   this.paint.push(this.renderer.geometry(null,new Uint32Array(indices),4,
    [{count:indices.length,texture:this.colour(path,path)}],this.ground.buffer,this.ground.sketchRoom));
  }
 }
 nearby(view,state,x,y) {
  const index=view.painted(state), col=Math.floor(x/32), row=Math.floor(y/32);
  const factor=this.distance?.factor??0;
  const old=this.candidates;
  if(old && old.index===index && old.count===index.count && old.revision===index.revision &&
     old.col===col && old.row===row && old.factor===factor)return old.ids;
  this.cells??=new SceneryCells();
  const ids=this.cells.query(index,state.assets,col,row,factor);
  this.candidates={index,count:index.count,revision:index.revision,col,row,factor,ids};
  return ids;
 }
 draw(view,state,selected,brushRadius,preview,cameraOverride) {
  if(this.survey!==view.survey || this.greece!==!!state.doc.far_away || this.forest!==(state.doc.far_away?.preset==='forest_360') ||
     this.pavement!==!!state.doc.pavement) {
   const {eye,yaw,pitch}=this.camera;
   const same=this.survey===view.survey;
   this.open(view,state);
   if(same)Object.assign(this.camera,{eye,yaw,pitch});
  }
  if(this.greece&&(this.variation!==(state.doc.far_away.variation||0)||
      this.imperial!==(state.doc.far_away.preset==='imperial_360')))this.horizon(state.doc);
  if(!this.ready)return;
  if(state.edits)this.apronFor(state.doc);
  else preview=null;
  this.tick=(this.tick||0)+1;
  this.distance.sample(performance.now(),this.busy||this.fitting||this.loadingHorizon);
  const factor=this.distance.factor;
  const canvas=this.canvas;
  if(canvas.width!==view.canvas.width)canvas.width=view.canvas.width;
  if(canvas.height!==view.canvas.height)canvas.height=view.canvas.height;
  const camera=cameraOverride??this.camera.basis(view.w,view.h), [x,y,z]=camera.eye;
  const items=[null], groups=new Map(), refine=[];
  const selection=selected instanceof Set?selected:new Set(selected?[selected]:[]);
  const pixels=view.h*.866;
  // Preserve the nearest instances when a very dense draft fills the view.
  const maxDistant=5000+Math.floor(18000*factor);
  let distantCount=0,atlasBuilt=false,moreAtlases=false;
  const survey=this.survey;
  const events=state.doc.event_layout?.objects;
  const eventPoses=new Map(Object.values(events || {}).map(e=>[e.placement.id,e]));
  let selectedIndex=0, focus=null, blocked=0, omitted=0;
  this.materialPaint(view,state,camera.eye);
  const groupPreview=!!preview?.items;
  const hit=preview?.hit||(state.cursor && brushRadius && this.hit(...state.cursor));
  const add=(p,asset,ghost=0,type=null)=>{
   if(!asset || asset.group==='Terrain')return;
   const dx=p.x-x, dy=p.y-y;
   const active=ghost||selection.has(p);
   const d2=dx*dx+dy*dy;
   if(!active&&d2>type.range2)return;
   const close=d2<=42*42;
   const horizontal=dx*camera.forward[0]+dy*camera.forward[1];
   if(!active&&!close&&Math.abs(camera.forward[2])<.45&&horizontal<-40)return;
   const entry=type?type.entry:this.model(asset);
   if(!entry.geo)return;
   if(entry.checked!==this.tick){
    entry.checked=this.tick;
    entry.waiting=entry.info.parts.some(p=>p.texture&&!p.texture.gpu&&!p.texture.failed);
   }
   let {geo,info}=entry;
   if(geo.green&&entry.waiting)return;
   const size=geo.bounds[3]*p.scale;
   const dist=Math.sqrt(d2);
   const projected=2*size*pixels/Math.max(.1,dist);
   if(!active&&!close&&(projected<1.5||distantCount>=maxDistant))return;
   const lod=!active&&dist>Math.max(32,size*12)&&projected<110&&
    (geo.green||asset.group==='Rocks'||(dist>200&&asset.group!=='Structures'));
   if(lod&&asset.group==='Grass'&&dist>60&&projected<(this.distance.mode==='max'?3.5:6))return;
   let pose=this.poses.get(p);
   if(pose?.error){blocked++;return}
   if(!pose || pose.approx || pose.preview){
    let preview=pose?.preview;
    if(!preview) {
     const special=eventPoses.get(p.id);
     const h=ghost&&!groupPreview ? hit[2] : survey.height(p.x,p.y);
     if(special && ['asset','x','y','scale','angle'].every(k=>p[k]===special.placement[k])) {
      pose=[special.position[2],...special.axes.flat()];
      this.poses.set(p,pose);
     } else {
      if(h==null){omitted++;return}
      preview=poseOf(p,h,info.quarterTurn);
      const fit=!ghost && (info.slope || info.sitePose&&p.id.includes('-site1-') || p.id.startsWith('event-') || (info.contact && survey.clearance(p.x,p.y)<=10.01));
      this.poses.set(p,fit&&!pose?.approx ? {preview} : preview);
     }
    }
    if(preview){
     if(!lod&&!this.fitting && this.poses.get(p)?.preview && refine.length<384)refine.push(p);
     pose=preview;
    }
   }
   const d=[dx,dy,pose[0]-z], depth=dot(d,camera.forward);
   const radius=Math.max(2,size*2);
   // Include nearby offscreen casters. Cull distant instances before upload.
   if(!active&&!close && (depth < -radius || Math.abs(dot(d,camera.right))>depth*camera.tx+radius*2 ||
      Math.abs(dot(d,camera.up))>depth*camera.ty+radius*2))return;
   if(lod&&geo.triangles>8&&!entry.waiting){
    if(entry.far===undefined){
     if(atlasBuilt){moreAtlases=true;if(dist>100)return}
     else {entry.far=this.renderer.makeDistant(geo);atlasBuilt=true}
    }
    if(entry.far)geo=entry.far;
   }
   if(!close)distantCount++;
   const id=type?.reference ? 0 : ghost || items.push(p)-1;
   let data=groups.get(geo);
   if(!data){
    data=geo.batch??=new InstanceBatch();
    data.reset();groups.set(geo,data);
    geo.highlighted=state.highlightedAsset===p.asset;
    geo.focusCount=0;
   }
   // Selected instances form a prefix in each mesh batch. Signed IDs mark
   // their colour while the picking shader recovers their individual IDs.
   if(active){geo.focusCount++;selectedIndex=id}
   data.add(p,pose,active&&!ghost?-id-3:id);
  };
  if(preview){
   const ghost=!preview.valid?-2:selection.size?-3:-1;
   if(preview.items)for(const p of preview.items)add(p,state.assets.get(p.asset),ghost);
   else add(preview.item,preview.asset,ghost);
  }else if(state.edits)for(const p of selection)add(p,state.assets.get(p.asset));
  if(state.edits){
   const ids=this.nearby(view,state,x,y);
   // Resolve catalog and model entries per type, not per plant on every frame.
   const candidates=this.candidates;
   if(!candidates.types){
    const byPath=candidates.byPath=new Map();
    candidates.types=ids.map(i=>{
     const path=state.doc.added[i].asset;
     if(!byPath.has(path)){
      const asset=state.assets.get(path);
      byPath.set(path,{asset,range2:distanceFor(asset?.group,factor)**2,entry:null});
     }
     return byPath.get(path);
    });
   }
   for(const type of candidates.byPath.values())if(type.asset)type.entry=this.model(type.asset);
   for(let i=0;i<ids.length;i++){
    const p=state.doc.added[ids[i]];
    if(!selection.has(p))add(p,candidates.types[i].asset,0,candidates.types[i]);
   }
  }
  if(state.edits&&this.apron){
   const range=Math.max(...['Trees','Grass','Bushes','Rocks'].map(group=>distanceFor(group,factor)));
   const types=new Map();
   for(let a=Math.floor((x-range)/64);a<=Math.floor((x+range)/64);a++)
    for(let b=Math.floor((y-range)/64);b<=Math.floor((y+range)/64);b++)
     for(const p of this.apron.get(a+','+b)||[]){
      const asset=state.assets.get(p.asset);
      if(!asset)continue;
      if(!types.has(asset))types.set(asset,{reference:true,range2:distanceFor(asset.group,factor)**2,entry:this.model(asset)});
      add(p,asset,0,types.get(asset));
     }
  }
  if(state.edits)for(const marker of state.dressing?.course||[]){
   const p=marker.placement,asset=state.assets.get(p.asset);
   if(!asset)continue;
   const range2=distanceFor(asset.group,factor)**2;
   if((p.x-x)**2+(p.y-y)**2>range2)continue;
   this.poses.set(p,[marker.position[2],...marker.axes.flat()]);
   add(p,asset,0,{reference:true,range2,entry:this.model(asset)});
  }
  if(refine.length)this.fit(refine);
  if(moreAtlases)this.redraw();
  for(const [geo,batch] of groups)batch.upload(geo);
  focus=[...groups.keys()].filter(geo=>geo.focusCount);
  this.items=items;
  const brush=hit ? [...hit,preview ? .2 : brushRadius] : null;
  const ground=[this.road,this.ground,...this.paint];
  if(this.surround)ground.push(this.surround);
  const objects=[...groups.keys()];
  if(state.edits){
   this.power??=new PowerDriver(this.renderer,this.redraw);
   objects.push(...this.power.draw(state.doc,x,y,distanceFor('Props',factor),preview?selection:null));
  }
  if(state.edits&&state.dressing){
   this.dressing??=new DressingDriver(this.renderer);
   objects.push(...this.dressing.draw(state.dressing,x,y,distanceFor('Spectators',factor)));
  }
  this.frame={camera,ground,objects,forest:this.forest,gravel:this.gravel.gpu,selected:selectedIndex,focus,
   width:state.doc.road_texture_width_m??0,pavement:!!state.doc.pavement,continuous:this.greece,brush,eraser:state.tool==='erase'};
  this.renderer.render(this.frame);
  this.trimCache();
  const loading=this.busy+this.queue.length+Number(this.loadingHorizon)+Number(moreAtlases);
  const messages=[(items.length-1).toLocaleString()+(state.dressing?' painted nearby':' nearby')];
  if(loading)messages.push('Loading '+loading);
  if(this.fitting)messages.push('Fitting ground');
  if(events)messages.push('Standard landscape');
  if(blocked+omitted)messages.push((blocked+omitted)+' off ground or blocked');
  if(state.edits&&this.preparingApron)messages.push(this.forest?'Preparing woodland':'Preparing dune foliage');
  const warnings=[...this.warnings];
  if(state.edits&&this.power?.controller)messages.push('Checking lines');
  if(state.edits&&this.power?.error){
   messages.push('Check power line');
   warnings.push(this.power.error);
  }
  if(this.warnings.size)messages.push(this.warnings.size+' preview warnings');
  this.status(messages.join('  ·  '),warnings.join('\n'));
 }
}
