'use strict';
const $=id=>document.getElementById(id);
const icons={
  undo:'M9 5 3 11l6 6M4 11h10q7 0 7 8',
  folder:'M2 20V5h7l3 3h10v12zM3 12h18',
  save:'M4 3h13l4 4v14H4zM8 3v7h8V3M8 21v-7h9v7',
  shuffle:'M3 6h3c5 0 7 12 12 12h3m-3-3 3 3-3 3M3 18h3q2 0 4-3M14 9q2-3 4-3h3m-3-3 3 3-3 3',
  layers:'M2 7 12 2l10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  right:'M9 5l7 7-7 7',sliders:'M3 7h5m4 0h9M3 17h10m4 0h4M8 4h4v6H8zM13 14h4v6h-4z',
  reload:'M20 10a8 8 0 1 0 0 5M20 4v6h-6',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v6h16v-6',
  map:'M3 5l6-2 6 3 6-2v15l-6 2-6-3-6 2zM9 3v15M15 6v15',
  eye:'M2 12q10-15 20 0-10 15-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 4 3l-1 2m0 3v.2',
  play:'M6 4l14 8-14 8z',pause:'M8 5v14M16 5v14'
};
function icon(name) {
  return '<svg aria-hidden="true" viewBox="0 0 24 24" fill="'+(name==='play'?'currentColor':'none')+
    '" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[name]+'"/></svg>';
}
for (const i of document.querySelectorAll('i')) i.innerHTML=icon(i.dataset.icon);
for (const [key,choices] of Object.entries({
  count:Array.from({length:10},(_,i)=>i+1),style:['Mixed',...Rally.styles],terrain:['Varied',...Rally.hills]
})) {
  for (const choice of choices) $(key).add(new Option(choice,choice));
  if (key==='count') {$('count').value=5;continue;}
  const label=$(key).closest('label').cloneNode(true);
  const input=label.querySelector('select');
  input.id='edit-'+key;input.remove(0);$('fields').append(label);
}
const lengthLabel=$('length').closest('label').cloneNode(true);
lengthLabel.querySelector('input').id='edit-length';
$('fields').prepend(lengthLabel);
const names=['Copper Ridge','Dry Creek','Juniper Pass','Slate Hollow','Coyote Run','Cinder Hill','Little Fork',
  'Pine Gap','Eagle Rock','Long Valley','Wolf Creek','Twin Peaks','Red Mesa','Old Quarry','Fox Hollow','Lost River'];
const ss=i=>'SS '+String(i+1).padStart(2,'0');
const seed=()=>crypto.getRandomValues(new Uint32Array(1))[0];
const shuffle=values=>{
  const copy=values.slice();
  for (let i=copy.length-1;i>0;i--) {
    const j=seed()%(i+1);
    [copy[i],copy[j]]=[copy[j],copy[i]];
  }
  return copy;
};
let stages=[],index=0,previous,model=Wales,distance=0,zoom=1,path,frame=0,toast;
const active=()=>stages[index];
function message(text) {
  clearTimeout(toast);$('notice').hidden=false;$('notice').textContent=text;
  toast=setTimeout(()=>$('notice').hidden=true,4300);
}
function create(settings) {
  return {...settings,...review(Rally.generate(settings,model))};
}
function replace(next,i,source=model) {
  if (stages.length) previous={stages,index,model};
  stages=next;model=source;
  $('undo').disabled=!previous;
  $('model').textContent=(model===Wales?'Welsh':'Custom')+' references';
  $('count').value=stages.length;
  $('total').textContent=(stages.reduce((s,t)=>s+t.length,0)/1000).toFixed(1)+' km';
  $('list').replaceChildren(...stages.map((stage,j)=>{
    const el=document.createElement('button');
    el.className='stage';
    el.innerHTML='<canvas aria-hidden="true"></canvas><span><small></small><strong></strong><em></em></span>';
    el.querySelector('small').textContent=ss(j);
    el.querySelector('strong').textContent=stage.name;
    el.querySelector('em').textContent=stage.km.toFixed(1)+' km · '+stage.style;
    el.onclick=()=>choose(j);
    return el;
  }));
  choose(i);thumbnails();
}
function generate(first=false) {
  const km=Number($('length').value), count=Number($('count').value);
  const labels=first?names:shuffle(names);
  const styles=first?['Balanced','Flowing','Technical','Switchbacks']:shuffle(Rally.styles);
  const terrain=first?['Mountain','Rolling','Downhill','Uphill']:shuffle(Rally.hills);
  try {
    replace(Array.from({length:count},(_,i)=>create({
      name:labels[i],seed:first?1318+i*2341:seed(),km,
      style:$('style').value==='Mixed'?styles[i%styles.length]:$('style').value,
      terrain:$('terrain').value==='Varied'?terrain[i%terrain.length]:$('terrain').value
    })),0);
  } catch(error) {message(error.message);}
}
function reroll(tune) {
  const {name,km,style,terrain}=active();
  const settings=tune?{km:Number($('edit-length').value),style:$('edit-style').value,terrain:$('edit-terrain').value}:
    {km,style,terrain};
  try {
    replace(stages.with(index,create({...settings,name,seed:seed()})),index);
  } catch(error) {message(error.message);}
}
function thumbnails() {
  stages.forEach((s,i)=>drawPlan($('list').children[i].querySelector('canvas'),s));
}
function choose(i) {
  pause();index=i;distance=0;zoom=1;
  const stage=active(),{up,down,bends}=stage;
  Array.from($('list').children).forEach((el,j)=>el.setAttribute('aria-pressed',i===j));
  const row=$('list').children[i],nav=$('list');
  if (nav.scrollHeight>nav.clientHeight) nav.scrollTop+=row.getBoundingClientRect().top-nav.getBoundingClientRect().top-(nav.clientHeight-row.offsetHeight)/2;
  else nav.scrollLeft=row.offsetLeft-nav.offsetLeft-(nav.clientWidth-row.offsetWidth)/2;
  $('ss').textContent=ss(i);$('name').textContent=stage.name;
  $('stats').innerHTML='<b>'+stage.km.toFixed(1)+' km</b><span>'+stage.style+' · '+stage.terrain+
    '</span><span><b>'+bends.length+'</b> bends</span><span><b>'+bends.filter(t=>t.kind===2).length+
    '</b> hairpins</span><span><b>'+stage.route.peak.toFixed(1)+'%</b> max grade</span>';
  $('gain').textContent='↑ '+Math.round(up)+' m   ↓ '+Math.round(down)+' m';
  paint();
}
function paint() {
  const stage=active(), p=locate(stage,distance);
  const next=stage.bends.find(b=>b.end.d>distance);
  if ($('drive').hidden) path=drawPlan($('map'),stage,p,zoom);
  else {
    driveView($('drive'),stage.route,p.s,undefined,false,false,false);
    $('ahead').textContent=next?next.hint+(next.start.d>distance?' in '+Math.round(next.start.d-distance)+' m':''):
      'Finish in '+Math.round(stage.length-distance)+' m';
  }
  profile($('graph'),stage,distance,p);
  $('seek').value=distance/stage.length*10000;
  $('station').textContent=(distance/1000).toFixed(2)+' / '+stage.km.toFixed(2)+' km';
  $('alt').textContent=(p.z>0?'+':'')+Math.round(p.z)+' m';
  $('metrics').innerHTML='<span>Grade <b>'+p.grade.toFixed(1)+'%</b></span><span>Camber <b>'+
    (Math.abs(p.camber)<.05?'0':Math.abs(p.camber).toFixed(1)+'% '+(p.camber<0?'R':'L'))+
    '</b></span><span>Width <b>'+p.width.toFixed(1)+' m</b></span>';
}
function pause() {
  cancelAnimationFrame(frame);frame=0;
  $('play').innerHTML=icon('play');$('play').setAttribute('aria-label','Play preview');
}
$('play').onclick=()=>{
  if (frame) return pause();
  if (distance>=active().length) distance=0;
  $('play').innerHTML=icon('pause');$('play').setAttribute('aria-label','Pause preview');
  let last=performance.now();
  function tick(now) {
    distance=Math.min(active().length,distance+Math.max(0,Math.min(100,now-last))*Number($('rate').value)/1000);
    last=now;paint();
    if (distance===active().length) pause();else frame=requestAnimationFrame(tick);
  }
  frame=requestAnimationFrame(tick);
};
function view(road) {
  for (const id of ['map','tools','legend']) $(id).hidden=road;
  for (const id of ['drive','ahead']) $(id).hidden=!road;
  $('plan').setAttribute('aria-pressed',!road);$('road').setAttribute('aria-pressed',road);
  paint();
}
$('plan').onclick=()=>view(false);
$('road').onclick=()=>view(true);
$('seek').oninput=()=>{pause();distance=active().length*$('seek').value/10000;paint();};
function jump(x,y) {
  pause();
  let nearest=Infinity;
  path.forEach(([u,v],i)=>{
    const gap=(x-u)**2+(y-v)**2;
    if (gap<nearest) {nearest=gap;distance=active().route.handles[i].d;}
  });
}
$('map').onclick=e=>{jump(e.offsetX,e.offsetY);paint();};
function magnify(value) {zoom=Math.max(1,Math.min(16,value));paint();}
$('plus').onclick=()=>magnify(zoom*2);
$('minus').onclick=()=>magnify(zoom/2);
$('fit').onclick=()=>magnify(1);
$('map').addEventListener('wheel',e=>{
  e.preventDefault();
  if (e.deltaY<0) jump(e.offsetX,e.offsetY);
  magnify(zoom*(e.deltaY<0?2:.5));
},{passive:false});
$('undo').onclick=()=>{
  if (previous) {
    const old=previous;
    replace(old.stages,old.index,old.model);
    previous=null;$('undo').disabled=true;
  }
};
$('settings').onsubmit=e=>{e.preventDefault();generate();};
$('reroll').onclick=()=>reroll(false);
function modal(id) {
  pause();
  for (const key of ['edit','library','about']) $(key).hidden=id!==key;
  $('dialog').showModal();
}
$('help').onclick=()=>modal('about');
$('close').onclick=()=>$('dialog').close();
$('tune').onclick=()=>{
  const {style,terrain,km}=active();
  $('edit-style').value=style;$('edit-terrain').value=terrain;$('edit-length').value=km;
  modal('edit');
};
$('edit').onsubmit=e=>{e.preventDefault();$('dialog').close();reroll(true);};
function download(name,data) {
  pause();
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}));
  link.download=name+'.json';link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),10000);
}
$('export').onclick=()=>download(ss(index)+' '+active().name,active().route.doc);
$('save').onclick=()=>download('Contour Rally '+stages[0].name,{
  format:'contour-rally-preview/1',reference:model===Wales?null:model,
  stages:stages.map(({seed,km,style,terrain,name,route})=>({seed,km,style,terrain,name,sketch:route.doc}))
});
$('open').onclick=()=>{pause();$('file').click();};
function readModel(m) {
  if (m===null) return Wales;
  const quantiles=q=>Array.isArray(q)&&q.length===5&&q.every(v=>Number.isFinite(v)&&v>=0&&v<=1e6);
  if (!Number.isFinite(m.km)||!Number.isInteger(m.bends)||!Number.isFinite(m.flip)||
      ![m.angle,m.grade,m.gap].every(quantiles)||!Array.isArray(m.radius)||m.radius.length!==3||
      !m.radius.every(q=>q===null||quantiles(q))) throw Error('Invalid reference set.');
  return m;
}
$('file').onchange=async()=>{
  const file=$('file').files[0];$('file').value='';
  if (!file) return;
  try {
    if (file.size>12e6) throw Error();
    const data=JSON.parse(await file.text());
    if (data.format!=='contour-rally-preview/1'||!Array.isArray(data.stages)||
        !data.stages.length||data.stages.length>10) throw Error();
    const source=readModel(data.reference);
    const loaded=data.stages.map(({name,seed,km,terrain,style,sketch})=>{
      if (!names.includes(name)||!Rally.styles.includes(style)||!Rally.hills.includes(terrain)||
          !Number.isFinite(km)||km<1||km>15||!Number.isInteger(seed)||
          !Array.isArray(sketch.path)||sketch.path.length>1901||
          !sketch.path.every((p,i)=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)&&
            (!i||Math.hypot(p[0]-sketch.path[i-1][0],p[1]-sketch.path[i-1][1])<=9))) throw Error();
      const stage=review(FreeDraw.build(sketch));
      if (stage.route.warning||Math.abs(stage.length-1000*km)>.25) throw Error();
      return {name,seed,km,terrain,style,...stage};
    });
    replace(loaded,0,source);
  } catch {message('Open a JSON file from Save rally. The current rally is unchanged.');}
};
$('references').onclick=()=>{
  $('summary').textContent=(model===Wales?'Hafren and North Wales':'Your selected roads')+
    ' · '+model.km+' km · '+model.bends+' measured bends';
  $('refError').textContent='';modal('library');
};
function setSource(source) {
  model=source;$('model').textContent=(model===Wales?'Welsh':'Custom')+' references';
  $('dialog').close();message('Reference ready for the next rally or reroll.');
}
$('reset').onclick=()=>setSource(Wales);
$('add').onclick=()=>$('refs').click();
$('refs').onchange=async()=>{
  const files=Array.from($('refs').files);$('refs').value='';
  if (!files.length) return;
  try {
    if (files.reduce((s,f)=>s+f.size,0)>250e6) throw Error('Choose up to 250 MB of reference roads at once.');
    const roads=[];
    for (const file of files) {
      const data=JSON.parse(await file.text());
      if (data.format==='contour-sketch/1') {
        const route=FreeDraw.build(data);
        if (route.warning) throw Error(route.warning);
        roads.push(route.line.map(p=>[p.x,p.y,p.z]));
      } else roads.push(data.center??data.road?.centre);
    }
    setSource(Measure(roads));
  } catch(error) {$('refError').textContent=error instanceof SyntaxError?'Choose a valid JSON road file.':error.message;}
};
generate(true);
new ResizeObserver(()=>{if (active()) {thumbnails();paint();}}).observe($('workspace'));
