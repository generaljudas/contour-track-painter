// Compose an editable, point-to-point Free Draw sketch. Angles are in radians,
// positive towards driver right. The ordinary sketch evaluator owns the spline.
function generateStage(g,metres,style,terrain,width,random=Math.random){
  const wild=style==='wild',fast=style==='fast';
  const range=(a,b)=>a+(b-a)*random();
  const rad=Math.PI/180;
  const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
  const angle=(a,b)=>Math.atan2(Math.sin(b-a),Math.cos(b-a));

  function layout(){
    // Keep room for the native approach, the full verge and the braking runout.
    const path=[[0,0],[55,0]],trace=[[-40,0],[-20,0],[0,0],[20,0],[40,0],[55,0]];
    let x=55,y=0,heading=0,distance=55,last=0,bends=0,hairpins=0;
    const clear=([u,v])=>trace.every(([a,b])=>(u-a)**2+(v-b)**2>46**2);
    while(distance<metres-115){
      let accepted=false;
      for(let attempt=0;attempt<22;attempt++){
        const side=!last||random()<.28?(random()<.5?1:-1):-last;
        const hairpin=!fast&&distance>160&&distance<metres-250&&random()<(wild ? .14 : .05);
        const radius=hairpin?range(26,38):fast?range(85,205):wild?range(32,68):range(48,115);
        const sweep=hairpin?Math.PI:rad*(fast?range(18,55):wild?range(38,128):range(28,90));
        const span=hairpin?sweep*radius:Math.min(metres-distance-55,sweep*radius);
        const n=Math.max(2,Math.ceil(span/(fast?40:24)));
        const change=side*span/radius;
        const arc=t=>[x+side*radius*(Math.sin(heading+t*change)-Math.sin(heading)),
                      y+side*radius*(Math.cos(heading)-Math.cos(heading+t*change))];
        const end=arc(1),out=heading+change;
        const ahead=d=>[end[0]+d*Math.cos(out),end[1]+d*Math.sin(out)];
        // Leave an escape at the exit of each bend. Vary the rhythm between
        // linked corners, short breaths and longer acceleration zones.
        const gap=hairpin?range(34,65):random()<.6?0:range(22,fast?105:60);
        let blocked=false;
        for(let d=62;d<span;d+=12)if(!clear(arc(d/span))){blocked=true;break}
        if(blocked)continue;
        for(let d=Math.max(0,62-span);d<=gap+215;d+=12)if(!clear(ahead(d))){blocked=true;break}
        if(blocked)continue;
        // Sample hairpins too so an entry can link directly from another bend.
        if(hairpin)hairpins++;
        for(let i=1;i<=n;i++)path.push(arc(i/n));
        for(let d=12;d<span;d+=12)trace.push(arc(d/span));
        trace.push(end);
        if(gap){
          for(let d=12;d<=gap;d+=12)trace.push(ahead(d));
          path.push(ahead(gap));
        }
        [x,y]=ahead(gap);heading=out;distance+=span+gap;
        last=side;bends++;accepted=true;break;
      }
      if(!accepted)return;
    }
    const finish=Math.max(48,metres-distance);
    path.push([x+finish*Math.cos(heading),y+finish*Math.sin(heading)]);
    return {path,bends,hairpins};
  }

  for(let attempt=0;attempt<20;attempt++){
    const shape=layout();
    if(!shape)continue;
    const draft={...g.blank(),path:shape.path,width:g.constant(width)};
    const scale=metres/g.build(draft).length;
    draft.path=draft.path.map(([x,y])=>[x*scale,y*scale]);
    const {line,length,warning}=g.build(draft);
    if(warning)continue;
    // Use a smoothed signed heading change to bank into corners, with flat
    // timing lines. Check the actual sampled curve, including spline joins.
    if(line.some((p,i)=>i&&Math.abs(angle(line[i-1].heading,p.heading))>(p.s-line[i-1].s)/11))continue;
    const count=Math.ceil(length/21);
    let cursor=0;
    function direction(s){
      while(cursor<line.length-1&&line[cursor].s<s)cursor++;
      return line[cursor].heading;
    }
    const headings=Array.from({length:count+1},(_,i)=>direction(i*length/count));
    draft.camber=headings.map((h,i)=>{
      const delta=angle(headings[Math.max(0,i-1)],headings[Math.min(count,i+1)]);
      return [i/count,i&&i<count?clamp(-delta*7,-9,9):0];
    });
    const hills=Math.ceil(length/80),phase=random()*Math.PI*2;
    let z=0,crest=phase;
    const slope=terrain==='climb'?5:terrain==='descent'?-5:0;
    draft.elevation=[[0,0]];
    draft.left=[];draft.right=[];
    for(let i=0;i<=hills;i++){
      const t=i/hills;
      if(i){
        // Mix longer hills with short crests, independently of the turn sequence.
        crest+=range(.34,1.38);
        const grade=terrain==='flat'?0:slope+Math.sin(crest)*(slope?3:6)+range(-3,3);
        z+=grade*10/hills;
        draft.elevation.push([t,z]);
      }
      const hillside=terrain==='flat'?0:Math.sin(phase+i*.48)*23;
      draft.left.push([t,range(-5,10)+hillside]);
      draft.right.push([t,range(-5,10)-hillside]);
    }
    const road=g.build(draft);
    if(road.warning||road.peak>18)continue;
    return {road,bends:shape.bends,hairpins:shape.hairpins};
  }
  throw Error('I couldn’t fit the bends cleanly. Try another layout.');
}
if(typeof module!=='undefined')module.exports=generateStage;
