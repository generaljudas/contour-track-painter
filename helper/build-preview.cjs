// Standalone personal preview using only the public El Habal survey.
// Run after building helper/runtime. No desktop bridge, drafts or game files.
const fs=require('node:fs');
const {gunzipSync}=require('node:zlib');
const read=file=>fs.readFileSync((file==='feature_engine.js'?'.local/':'app/ui/')+file,'utf8');
let html=read('index.html').replace(/<link rel="stylesheet" href="\/(.*?)">/g,(_,file)=>'<style>'+read(file)+'</style>');
const {road}=JSON.parse(gunzipSync(fs.readFileSync('app/sample-data/showcases/hafren.extended.survey.json.gz')));
const stage={
 key:'example',name:'El Habal – La Noria',style:'LiDAR gravel alpha',revision:'example',
 road:road.centre.map(([x,y,z],i)=>[x,y,z,road.widths[i],road.station[i]]),length:road.station.at(-1),
 plants:[],new_stage:true,official:false,source:{},environment:'elatia-gravel-alpha'
};
const terrain=Buffer.alloc(8).toString('base64');
const assets=['Olive tree','Rocks','Black pine','Boulder','Aleppo pine','Low boxthorn'].map((name,i)=>({
 name,group:i===1||i===3?'Rocks':'Trees',path:'/Example/'+i,source:'Sample'+i,
 featured:true,bounds:null,rank:i,available:true
}));
const imports={};
for(const file of [...fs.readdirSync('app/ui').filter(f=>f.endsWith('.js')),'feature_engine.js']){
 let js=file==='feature_engine.js'?read(file):read(file).replace(/(from\s*['"])\.\//g,'$1pilot/').replace("import('./feature_engine.js')","import('pilot/feature_engine.js')");
 if(file==='wizard.js')js=js.replace('Share this version publicly?','Test the review flow?').replace('The team will see the generated code on GitHub. Your track stays local. Check the code for personal details before sharing.','This local preview cannot publish or send your idea to the team.').replace('Yes, send it','Rehearse review').replace('Codex receives your idea and previous code. Your road stays on this device.','Uses your local Codex login. Only the prompt and previous code go to Codex. Reviews are simulated.');
 if(file==='helper.js')js=js.replace('Share this layout publicly?','Rehearse sharing?').replace('The team will review these options on public GitHub. Your description, track and painting stay private.','This demo will not send anything to GitHub.').replace("contour.helper.v1","contour.demo.helper.v1");
 if(file==='app.js'){
  js=js.replace('requested:new URLSearchParams(location.search).get(\'stage\')','requested:"example"')
  .replace('img.src="/api/thumb?asset="+encodeURIComponent(a.path)','img.src=window.demoArt(a.group)')
  .replace('await workUI.stageLoaded(key);','await workUI.stageLoaded(key);window.demoDoc=doc;setTimeout(window.demoReady,60);')
  .replace('view.fit();redraw()','view.fit();view.z*=0.75;redraw()')
  .replace("note(s.plants.length.toLocaleString()+' baseline placements · surveyed ground in green')","note('El Habal · Preview only · Welsh Government LiDAR (OGL v3) · Road © OpenStreetMap contributors (ODbL)')");
 }
 if(file==='wizard_guidance.js')js=js.replace('These two answers will be public.','This rehearsal stays local.');
 if(file==='wizard.js')js=js.replace('Sponsored by Contour · No account needed','Personal preview · Uses your Codex login').replace('Your idea and prior code go to the host and OpenAI. Your road stays here.','Your prompt and prior code go to Codex. Reviews are simulated.');
 imports['pilot/'+file]='data:text/javascript;base64,'+Buffer.from(js).toString('base64');
}
const intro=`
<style>
#newTrack,#collaborate,#drafts,#saveDraft,#saveAs,#build,#appUpdate,#driverMode,#menu button:not(:last-child),.far-panel,#guide,#alphaPalette,#assetPath,.library-foot{display:none!important}
#projectMenu{display:none}</style>
<script>
const stage=${JSON.stringify(stage)},assets=${JSON.stringify(assets)};
const terrain=Uint8Array.from(atob('${terrain}'),c=>c.charCodeAt(0));
const apiFetch=window.fetch.bind(window);
window.fetch=async(url,opts)=>{
 const path=url.split('?')[0];
 if(path==='/api/terrain')return new Response(terrain);
 if(path==='/api/stage')return Response.json(stage);
 if(path==='/api/catalog')return Response.json(assets);
 if(path==='/api/project-state')return Response.json({revision:'trial',project:{stage:'example',added:[],removed:[]}});
 const data=opts?.body?JSON.parse(opts.body):{};
 if(path==='/api/helper'){
  if(location.origin==='http://127.0.0.1:4185')return apiFetch(url,{...opts,headers:{...opts.headers,'X-Contour-Preview':'1'}});
  return Response.json({});
 }
 if(path==='/api/v1/rpc'){
  const responses={'stage.browse':[{id:'example',name:stage.name}],'guide.status':{dismissed:true},'asset.ecosystem':{assets:assets.map(a=>a.path)},'workflow.list':[],'draft.list':[],'workflow.active':null};
  if(Object.hasOwn(responses,data.method))return Response.json({result:responses[data.method]});
 }
 return Response.json({error:'This operation requires desktop Contour.'},{status:400});
};
window.demoArt=group=>'data:image/svg+xml,'+encodeURIComponent('<svg viewBox="0 0 130 80" xmlns="http://www.w3.org/2000/svg"><ellipse cx="68" cy="69" rx="38" ry="5" fill="#c2c6af"/>'+(group!=='Rocks'?'<path d="M66 68 59 34 72 35Z" fill="#82583f"/><circle cx="49" cy="39" r="18" fill="#637f41"/><circle cx="78" cy="33" r="22" fill="#507743"/><circle cx="60" cy="22" r="16" fill="#8aa856"/>':'<path d="M22 64 33 42 56 40 70 64M66 68 76 31 94 19 111 66" fill="#948d7b"/><path d="M25 57 33 42 56 40 48 52M71 50 76 31 94 19 84 42" fill="#b8b199"/>')+'</svg>');
window.demoReady=()=>{
 document.getElementById('saveStatus').textContent='Personal preview · sample scenery';
 document.getElementById('fit').click();
};
</script>
<script type="importmap">${JSON.stringify({imports})}</script>
<script type="module">import 'pilot/app.js'</script>
`;
html=html.replace('<script src="/app.js" type="module"></script>',()=>intro);
fs.writeFileSync('.local/Wizard.html',html);
