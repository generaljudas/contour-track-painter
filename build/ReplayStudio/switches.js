/* Integer frame operations shared by the local multicamera viewer and its tests. */
function switchTools(project) {
  const cameras=project.cameras, count=project.frames;
  const clone=cut=>JSON.parse(JSON.stringify(cut));
  function at(cuts,frame) {
    let a=0,b=cuts.length;
    while(a+1<b){const m=(a+b)>>1;if(cuts[m].frame<=frame)a=m;else b=m}
    return a;
  }
  const last=(cuts,i)=>i+1<cuts.length?cuts[i+1].frame:count;
  function validate(cut) {
    const source=project.cut;
    if(!cut||cut.format!==source.format||cut.project!==source.project||!Array.isArray(cut.cuts)
      ||cut.cuts.length>count||!cut.cuts.length||cut.cuts[0]?.frame!==0)
      throw Error('Choose a cut saved from this camera project.');
    if(typeof cut.sound!=='boolean'||(cut.sound&&!project.sound)
      ||![cut.in,cut.out].every(Number.isInteger)||cut.in<0||cut.in>=cut.out||cut.out>count)
      throw Error('Invalid trim or soundtrack.');
    for(let i=0;i<cut.cuts.length;i++){
      const c=cut.cuts[i],next=last(cut.cuts,i);
      if(!c||!Number.isInteger(c.camera)||!Number.isInteger(c.frame)||!cameras[c.camera-1]
        ||c.frame>=next||c.frame<cameras[c.camera-1].first||next>cameras[c.camera-1].stop)
        throw Error('This camera is unavailable during part of the shot.');
    }
    return {format:source.format,project:source.project,in:cut.in,out:cut.out,sound:cut.sound,
      cuts:cut.cuts.map(c=>({frame:c.frame,camera:c.camera}))};
  }
  function normalize(cut) {
    const next=[];
    for(let c of cut.cuts)if(!next.length||next.at(-1).camera!==c.camera)next.push(c);
    return validate({...cut,cuts:next});
  }
  // Punch in at the cursor. If the view runs out early, fall back to the previous angle.
  function insert(cut,frame,camera,whole=false) {
    const out=clone(cut), row=cameras[camera-1], i=at(out.cuts,frame), previous=out.cuts[i];
    if(!row||frame<row.first||frame>=row.stop)throw Error('That view has no picture here.');
    const start=whole?previous.frame:frame,end=last(out.cuts,i);
    if(whole&&(row.first>start||row.stop<end))throw Error('Choose a camera that covers this whole shot.');
    const action=[{frame:start,camera}];
    if(row.stop<end)action.push({frame:row.stop,camera:previous.camera});
    if(start===previous.frame)out.cuts.splice(i,1,...action);else out.cuts.splice(i+1,0,...action);
    return normalize(out);
  }
  function remove(cut,i) {
    if(!i)throw Error('The opening shot must begin at frame zero.');
    const out=clone(cut);
    out.cuts.splice(i,1);
    return normalize(out);
  }
  function move(cut,i,frame) {
    if(i<=0||i>=cut.cuts.length)throw Error('Select a cut after the first shot.');
    const out=clone(cut);
    const lo=Math.max(out.cuts[i-1].frame+1,cameras[out.cuts[i].camera-1].first);
    const hi=Math.min(last(out.cuts,i)-1,cameras[out.cuts[i-1].camera-1].stop);
    out.cuts[i].frame=Math.min(hi,Math.max(lo,frame));
    return validate(out);
  }
  return {validate,at,last,insert,remove,move,clone};
}
if(typeof module!=='undefined')module.exports=switchTools;
