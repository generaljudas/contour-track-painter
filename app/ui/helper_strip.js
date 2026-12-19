import {stepTo} from './helper_model.js';

// Read-only route information and navigation. This component has no painting
// methods and uses the same survey station as the existing route slider.
export function routeStrip({read,jump}){
 const strip=document.createElement('div');
 strip.id='helperStrip';
 strip.innerHTML=`<div id="helperSteps"><button id="stepBack"></button>
  <button id="stepNext"></button></div>
  <canvas id="helperPlot" width="1100" height="90" aria-label="Elevation profile. Click to go to a position, or use the route slider below."></canvas>
  <output id="helperHeight"></output>`;
 document.querySelector('#mapPanel .station').before(strip);
 const [steps,plot,height]=strip.children;
 const [back,next]=steps.children;
 const c=plot.getContext('2d');
 let mode,previous,position,line,low,range;
 function refresh(){
  if(strip.hidden)return;
  const {survey,station}=read();
  if(!survey||!Number.isFinite(station))return;
  const length=survey.stage.length;
  if(!length||previous===survey&&position===station)return;
  back.disabled=station<=0;next.disabled=station>=length;
  if(mode.profile){
   if(previous!==survey){
    line=Array.from({length:301},(_,i)=>survey.at(length*i/300)[2]);
    low=Math.min(...line);range=Math.max(...line)-low||1;
   }
   const left=Math.max(0,station-10),right=Math.min(length,station+10);
   const grade=(survey.at(right)[2]-survey.at(left)[2])*100/Math.max(1,right-left);
   height.textContent=Math.round(survey.at(station)[2])+' m  ·  '+(grade>0?'+':'')+grade.toFixed(1)+'%';
   height.title='Survey elevation and grade at the route slider';
   c.clearRect(0,0,1100,90);
   c.beginPath();line.forEach((v,i)=>c.lineTo(i*1100/300,78-(v-low)*68/range));
   c.lineWidth=4;c.strokeStyle='#a9d8a8';c.stroke();
   c.lineTo(1100,90);c.lineTo(0,90);c.fillStyle='#a9d8a833';c.fill();
   c.fillStyle='#ffca54';c.fillRect(Math.max(0,Math.min(1094,station*1100/length-3)),0,6,90);
  }
  previous=survey;position=station;
 }
 function move(direction){
  const {survey,station}=read();
  if(survey)jump(stepTo(station,direction*mode.step,survey.stage.length));
 }
 back.onclick=()=>move(-1);
 next.onclick=()=>move(1);
 plot.onclick=e=>{
  const {survey}=read();
  if(survey)jump(Math.round(e.offsetX/plot.clientWidth*survey.stage.length));
 };
 return {
  apply(options){
   mode=options;previous=null;
   strip.hidden=!mode.step&&!mode.profile;
   steps.hidden=!mode.step;
   back.textContent='−'+mode.step+' m';
   next.textContent='+'+mode.step+' m';
   plot.hidden=height.hidden=!mode.profile;
   refresh();
  },refresh
 };
}
