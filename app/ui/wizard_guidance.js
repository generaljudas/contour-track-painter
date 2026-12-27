import {ideas,opportunities,guidance,guidanceFor,benefits} from './wizard_brief.js';

export function ideaGuide(root,editor){
 const get=name=>root.querySelector('#feature'+name);
 const prompt=get('Prompt'),help=get('Help'),options=get('Options'),panel=get('Guide');
 let context='';
 function button(label,action){
  const b=document.createElement('button');
  b.type='button';b.textContent=label;b.onclick=action;
  return b;
 }
 function pick(key){
  const [title,example]=ideas[key];
  return button(title,()=>{
   panel.hidden=true;
   prompt.value=example;
   prompt.focus();
   if(key==='problem')prompt.setSelectionRange(example.indexOf('…'),example.indexOf('…')+1);
   else prompt.select();
  });
 }
 function refresh(){
  if(help.hidden)return;
  const [name,...keys]=opportunities(editor.read(),editor.placements().length);
  if(name===context)return;
  context=name;
  get('Context').textContent=name;
  options.replaceChildren(...keys.map(pick),pick('problem'));
 }
 function show(code,text=prompt.value){
  if(!Object.hasOwn(guidance,code))throw Error('Update Contour to see this suggestion.');
  const [title,message,...keys]=guidanceFor(code,editor);
  const heading=document.createElement('strong'),body=document.createElement('p');
  heading.textContent=title;body.textContent=message;
  panel.replaceChildren(heading,body,...keys.map(pick));
  if(code==='tweaks')panel.append(button('Open Quick tweaks',()=>editor.openTweaks(text)));
  if(code==='example')panel.append(button('Try Corner Scout',()=>get('Gallery').querySelector('[data-scout]')?.click()));
  if(code==='slopes'||code==='roughness')panel.append(button('Open Slope Changes · Free',()=>get('Gallery').querySelector('[data-slopes]')?.click()));
  panel.hidden=false;
  panel.scrollIntoView({block:'nearest'});
 }
 prompt.addEventListener('input',()=>{panel.hidden=true});
 return {show,refresh,clear:()=>{panel.hidden=true}};
}

export function reviewCheck(container,send){
 container.innerHTML=`
  <label>What did this improve?<select required><option value="">Choose one…</option></select></label>
  <label><input type="checkbox"> I tried this version in the editor and it worked.</label>
  <p>These two answers will be public. Keep testing if it needs work.</p>`;
 const choice=container.querySelector('select'),tried=container.querySelector('input');
 for(const [key,text] of Object.entries(benefits))choice.add(new Option(text,key));
 function evidence(){return tried.checked&&choice.value?{tested:true,benefit:choice.value}:null}
 function update(){send.disabled=!evidence()}
 container.onchange=update;
 return {evidence,reset(){choice.value='';tried.checked=false;update()}};
}
