import {execute} from './engine.mjs';

let source='';
for await(const chunk of process.stdin)source+=chunk;
const length=1800;
const road=Array.from({length:180},(_,i)=>({
 m:i*10,height:200+25*Math.sin(i/20),grade:4*Math.cos(i/20),turn:10*Math.sin(i/4),width:6
}));
try{
 const panel=await execute(source,{road,length,values:[]});
 for(const field of ['min','max']){
  await execute(source,{road,length,values:panel.sliders.map(s=>s[field])});
 }
 process.stdout.write(JSON.stringify({title:panel.title}));
}catch{
 process.exitCode=1;
}
