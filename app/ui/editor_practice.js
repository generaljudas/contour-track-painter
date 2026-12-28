// Injected by EditorExperiment before any generated code. This replaces
// editor data, not the security boundary (which is the separate native host).
(()=>{
 if(!location.hostname.endsWith('.invalid'))return;
 if(window.chrome)Object.defineProperty(window.chrome,'webview',{value:undefined});
 for(const name of ['RTCPeerConnection','webkitRTCPeerConnection','showOpenFilePicker','showSaveFilePicker','showDirectoryPicker'])
  Object.defineProperty(window,name,{value:undefined});
 if(self!==top)return;
 localStorage.setItem('contour.wizardWelcome.v2','seen');
 const road=[],path=[];
 let distance=0;
 for(let i=0;i<=240;i++){
  const x=i*5,y=80*Math.sin(i/22)+20*Math.sin(i/8);
  if(i)distance+=Math.hypot(5,y-road[i-1][1]);
  road.push([x,y,0,6,distance]);
  if(i%15===0)path.push([x,y]);
 }
 const sketch={format:'contour-sketch/1',path,elevation:[[0,0],[1,0]],left:[[0,0],[1,0]],right:[[0,0],[1,0]],
  camber:[[0,0],[1,0]],width:[[0,6],[1,6]]};
 const stage={key:'practice',name:'Juniper Bend · Practice',style:'Free Draw gravel',revision:'practice',road,
  length:distance,plants:[],new_stage:true,official:false,source:{kind:sketch.format},environment:'elatia-gravel-alpha'};
 const catalog=[['Olive tree','Trees'],['Slate','Rocks'],['Meadow grass','Grass'],['Marshals','Spectators']].map(([name,group],i)=>
  ({name,group,path:'/Practice/'+i,source:'Practice',featured:true,bounds:null,rank:i,available:true}));
 const terrain=new ArrayBuffer(8+48+24);
 new Uint32Array(terrain,0,2).set([4,2]);
 new Float32Array(terrain,8,12).set([-300,-450,0,1500,-450,0,1500,450,0,-300,450,0]);
 new Uint32Array(terrain,56).set([0,1,2,0,2,3]);
 const replies={'stage.browse':[{id:stage.key,name:stage.name}],'guide.status':{dismissed:true},'asset.ecosystem':{assets:catalog.map(a=>a.path)},
  'sketch.list':[],'workflow.list':[],'draft.list':[],'workflow.active':null,'stage.get_sketch':sketch};
 window.fetch=async(url,options={})=>{
  const path=new URL(url,location.href).pathname;
  if(path==='/api/terrain')return new Response(terrain);
  if(path==='/api/stage')return Response.json(stage);
  if(path==='/api/catalog')return Response.json(catalog);
  if(path==='/api/project-state')return Response.json({revision:'practice',project:{stage:stage.key,added:[],removed:[]}});
  if(path==='/api/v1/rpc'){
   const {method}=JSON.parse(options.body);
   if(Object.hasOwn(replies,method))return Response.json({result:replies[method]});
  }
  return Response.json({error:'This action requires the regular editor. Practice changes stay in this window.'},{status:403});
 };
 addEventListener('DOMContentLoaded',()=>{
  const style=document.createElement('style');
  // A revision can add controls to the route bar. Let them wrap beside chat.
  style.textContent=`
   #contourWizard, #appUpdate{display:none!important}
   .station{flex-wrap:wrap}
   @media(max-width:1030px){
    .stagebar{flex-wrap:wrap}
    .stagebar>.stage-identity:first-child{flex-basis:175px}
   }`;
  document.head.append(style);
 });
})();
