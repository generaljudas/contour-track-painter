import {execute} from './engine.mjs';

let body='';
process.stdin.setEncoding('utf8');
for await(const chunk of process.stdin)body+=chunk;
const feature=JSON.parse(body);
const road=Array.from({length:250},(_,i)=>({
 m:i*10,x:i*10,y:5*Math.sin(i/5),z:200+25*Math.sin(i/20),
 grade:4*Math.cos(i/20),turn:12*Math.sin(i/4),width:6
}));
const input={road,length:2490,station:1000,painted:0,objects:[],state:{},event:null};
try{
 const {view,state}=await execute(feature,input);
 function firstButton(node){
  if(typeof node==='string')return;
  if(node.tag==='button')return node.props.id;
  for(const child of node.children){
   const id=firstButton(child);
   if(id)return id;
  }
 }
 const id=firstButton(view);
 if(id)await execute(feature,{...input,state,event:{id,value:null}});
 process.stdout.write('ok');
}catch{process.exitCode=1}
