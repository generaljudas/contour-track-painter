// Optional headless desktop layout check. No Contour process, real profile,
// stage writes, assistant requests or network requests leave this fixture.
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const {chromium}=require('playwright');

const ui=path.join(__dirname,'../app/ui');
const draw=path.join(__dirname,'../experiments/free-draw');
const sizes=[[834,561],[960,600],[1024,640],[1152,648],[1280,680],[1366,768],[1400,900],[1920,1050]];
const stage='lidar-010203040506';
const origin='https://workspace.invalid';
const practice=fs.readFileSync(path.join(ui,'editor_practice.js'),'utf8')
 .replace("key:'practice'","key:'"+stage+"',supports_dressing:true")
 .replace("project:{stage:stage.key","project:{stage:stage.key,stage_dressing:{density:'auto'}")
 .replace('const terrain=new ArrayBuffer',`for(let i=0;i<105;i++){
  const n=String(i).padStart(3,'0');
  catalog.push({name:'Transmission tower '+n,source:'SM_Tower'+n,group:'Props',path:'/Game/Props/Valley/SM_Tower'+n});
 }
 const terrain=new ArrayBuffer`)
 .replace("addEventListener('DOMContentLoaded',()=>{","return;addEventListener('DOMContentLoaded',()=>{")
 .replace("localStorage.setItem('contour.wizardWelcome.v2','seen');",'');
// The browser-only practice page has no driver backend. Supply one strip
// above the four-vertex ground in the same packet format as driver_math.
function surfaceFixture(){
 if(self!==top)return;
 const fallback=window.fetch;
 const current='lidar-010203040506';
 const drafts=Array.from({length:360},(_,i)=>({
  id:'draft-'+i,stage:i%4===0?current:'lidar-valley'+(i%12),
  route:i%4===0?'Juniper Bend · Practice':'Pánuco Canyon '+(i%12),
  name:'Painted variation '+String(i).padStart(3,'0'),
  created_at:new Date(Date.UTC(2026,0,1)+i*3600000).toISOString(),
  painted:i*100,removed:i,revision:'r'+i
 }));
 drafts[12].name='Dawn · Éperon West';
 drafts[12].revision='practice';
 drafts[77].name='Twilight · Éperon West';
 window.fetch=(url,options)=>{
  if(String(url)==='/api/v1/rpc'){
   const method=JSON.parse(options.body).method;
   if(method==='draft.browse')return Promise.resolve(Response.json({result:drafts}));
   if(method==='draft.restore')return Promise.resolve(Response.json({result:{
    draft:drafts[12],revision:'practice',project:{stage:current,added:[],removed:[]}
   }}));
   if(method==='draft.trashed')return Promise.resolve(Response.json({result:[{...drafts[12],name:'Earlier Éperon'}]}));
  }
  if(!String(url).startsWith('/api/driver/surface?'))return fallback(url,options);
  const json=JSON.stringify({vertices:4,indices:6,ground:4});
  const header=new TextEncoder().encode(json.padEnd(Math.ceil(json.length/4)*4));
  return Promise.resolve(new Response(new Blob([
   new Uint32Array([header.length]),header,
   new Float32Array([0,-3,0,1200,-3,0,1200,3,0,0,3,0]),
   new Uint32Array([0,1,2,0,2,3]),new Float32Array(24)
  ])));
 };
}
const failures=[];
async function run(){
 const browser=await chromium.launch({channel:process.env.CONTOUR_TEST_CHANNEL||'msedge',headless:true});
 try{
  const page=await browser.newPage({serviceWorkers:'block',acceptDownloads:false});
  page.setDefaultTimeout(8000);
  page.on('pageerror',e=>failures.push(e.message));
  await page.addInitScript({content:practice+'\n('+surfaceFixture.toString()+')()'});
  await page.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.origin!==origin)return route.abort();
   const resource=url.pathname.replace(/^\//,'')||'index.html';
   if(resource==='api/thumb')return route.fulfill({status:404,body:'Fixture has no game artwork'});
   const sketch=resource.startsWith('api/free-draw/');
   const name=sketch?resource.slice('api/free-draw/'.length):resource;
   if(!/^[a-z0-9_.-]+\.(?:js|css|html)$/.test(name))return route.abort();
   const file=path.join(sketch?draw:ui,name);
   if(!fs.existsSync(file)||name==='feature_engine.js')return route.fulfill({status:404,body:'Not bundled'});
   return route.fulfill({path:file});
  });
  const get=id=>page.locator('#'+id);
  const click=id=>get(id).click();
  const key=k=>page.keyboard.press(k);
  const visible=id=>get(id).waitFor({state:'visible'});
  await page.goto(origin+'/?stage='+stage);
  await visible('ecosystem');await visible('wizardDismiss');
  await click('ecosystem');
  await visible('chooseDesert');await visible('chooseForest');await visible('chooseImperial');
  await click('ecosystemManual');
  await click('advancedMode');
  await page.locator('#assetList .card').first().waitFor();
  const focus=()=>page.evaluate(()=>document.activeElement.id);
  const evidence=[];
  async function sweep(mode,targets){
   for(const [width,height] of sizes){
    await page.setViewportSize({width,height});
    const result=await page.evaluate(async selectors=>{
     await document.fonts.ready;
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
     const find=id=>document.querySelector(id.startsWith('.')?id:'#'+id);
     const errors=[];
     for(const id of selectors){
      const target=find(id);
      if(!target?.checkVisibility()){errors.push(id+' hidden');continue}
      const {x,y,width:w,height:h}=target.getBoundingClientRect();
      if(x<-.5||y<-.5||x+w>innerWidth+.5||y+h>innerHeight+.5)errors.push(id+' clipped');
      const element=document.elementFromPoint(x+w/2,y+h/2);
      if(!target.contains(element))errors.push(id+' covered by '+(element?.id||element?.tagName));
     }
     const list=find('assetList'),map=find('viewport');
     return {errors,list:list.clientHeight,map:[map.clientWidth,map.clientHeight]};
    },targets);
    evidence.push({mode,width,height,...result});
    if(result.errors.length)failures.push([mode,width,...result.errors].join(' '));
   }
  }
  const base=['quickSave','projectMenu','build','ecosystem','openCamber','editRoad','routeStart','routeFinish',
   'station','driverMode','planMode','navigationSpeed','assetLibraryTab','paintLayersTab','assetFilters',
   'brushTab','stageTab','findTools','.tools [data-tool=paint]','.tools [data-tool=erase]'];
  await sweep('Plan',[...base,'wizardDismiss','wizardTry','focusMap','fit','pinAsset','bigIcon',
   '.card','ctl-radius','ctl-density','ctl-randomness','ctl-size','seed']);
  await click('wizardDismiss');
  const widths=()=>page.evaluate(()=>['libraryPane','inspectorPane','mapPanel'].map(id=>document.getElementById(id).offsetWidth));
  const initial=await widths();
  await get('libraryEdge').focus();await key('ArrowRight');
  let panes=await widths();assert.equal(panes[0],initial[0]+12);
  const edge=await get('inspectorEdge').boundingBox();
  await page.mouse.move(edge.x+3,edge.y+40);await page.mouse.down();
  await page.mouse.move(edge.x-33,edge.y+40,{steps:4});await page.mouse.up();
  const custom=await widths();
  assert.equal(custom[1],initial[1]+36);
  await page.setViewportSize({width:834,height:561});await page.waitForFunction(()=>document.getElementById('mapPanel').offsetWidth>=390);
  await page.setViewportSize({width:1920,height:1050});
  await page.reload();await visible('ecosystem');await click('advancedMode');await visible('assetLibraryTab');
  await page.waitForFunction(w=>document.getElementById('libraryPane').offsetWidth===w,custom[0]);
  assert.deepEqual(await widths(),custom);
  await get('libraryEdge').focus();await key('Home');assert.deepEqual(await widths(),initial);
  assert.equal(await get('saveStatus').innerText(),'Manual save');
  await click('recentNotes');await visible('noteDialog');await visible('noteList');
  assert.ok(await page.locator('#noteList li').count());
  await key('Escape');
  await click('stageTab');
  await sweep('Stage',[...base,'dressingDensity','showDressing','chooseLoadingPhoto']);
  await click('brushTab');await click('assetFilters');
  await sweep('Filters',['assetFilters','clearFilters','assetOrigin','testingFilter','sizeFilter','filterDone']);
  await key('Escape');assert.equal(await focus(),'assetFilters');
  await key('Control+f');assert.equal(await focus(),'search');
  const cards=page.locator('#assetList .card');
  const currentCard=()=>page.evaluate(()=>document.activeElement.dataset.path);
  await get('collection').selectOption('local');
  await get('search').fill('valley tower');
  assert.equal(await cards.count(),36);
  await click('assetLayout');
  await sweep('Asset list',['assetLayout','assetCount','.asset-details .card','.asset-details .asset-caption']);
  const first=await cards.first().elementHandle();
  const right=await cards.nth(1).getAttribute('data-path');
  await get('search').focus();await key('ArrowDown');await key('Shift+Enter');
  assert.equal(await cards.first().getAttribute('data-pinned'),'true');
  await key('Space');await visible('previewNotice');
  await sweep('Asset preview',['pinPreview','previewTitle','previewPath','previewNext','previewIndex','usePreview']);
  await key('ArrowRight');
  assert.equal(await get('previewPath').textContent(),right);
  await key('Escape');await page.waitForFunction(value=>document.activeElement.dataset.path===value,right);
  await cards.nth(35).press('Space');await click('previewNext');await key('Escape');
  await cards.nth(36).waitFor();
  assert.equal(await currentCard(),await cards.nth(36).getAttribute('data-path'));
  assert.equal(await cards.count(),84);
  await page.locator('#assetList .more').click();
  assert(await first.evaluate(e=>e.isConnected));
  assert.equal(await currentCard(),await cards.nth(84).getAttribute('data-path'));
  // Close is queued. A search before delivery must not expand the previous
  // asset's page or pull focus back into the card grid.
  await get('search').fill('Tower104');
  assert.equal(await cards.count(),1);
  await cards.first().press('Space');await visible('previewNotice');
  await page.evaluate(async()=>{
   const dialog=document.getElementById('previewDialog'),search=document.getElementById('search');
   const closed=new Promise(resolve=>dialog.addEventListener('close',resolve,{once:true}));
   dialog.close();search.focus();search.value='';search.dispatchEvent(new Event('input'));
   await closed;
  });
  assert.equal(await cards.count(),36);assert.equal(await focus(),'search');
  await get('search').fill('tower 001');await cards.first().press('Shift+Enter');
  await get('search').fill('');await get('collection').selectOption('pinned');
  assert.equal(await cards.count(),2);
  await cards.first().click({button:'right'});await click('pinPreview');
  await click('previewNext');await key('Escape');
  await page.waitForFunction(value=>document.activeElement.dataset.path===value,right);
  await key('Shift+Enter');assert.equal(await focus(),'search');
  await get('collection').selectOption('ecosystem');await click('assetLayout');
  await get('search').fill('Olive');await key('ArrowDown');await key('Enter');
  await get('pinAsset').focus();await key('Space');
  assert.equal(await get('pinAsset').getAttribute('aria-pressed'),'true');
  await get('collection').selectOption('pinned');
  assert.equal(await page.locator('#assetList .card').count(),1);
  await click('bigIcon');await visible('previewNotice');
  await key('Control+s');assert(!await get('saveAsDialog').isVisible());
  await click('pinPreview');
  assert.equal(await get('pinPreview').getAttribute('aria-pressed'),'false');
  await click('pinPreview');
  await key('Escape');await key('Control+k');
  await get('findToolQuery').fill('background');await key('Enter');
  await visible('ecosystemDialog');
  assert(!await get('farPreset').isVisible());
  assert(await get('farPreset').isDisabled());
  assert.equal(await page.locator('#autofillType').count(),0);
  await visible('chooseDesert');await visible('chooseForest');await visible('chooseImperial');
  await click('ecosystemManual');
  await get('driverMode').focus();await key('Space');
  await visible('driverHUD').catch(async err=>{throw Error((await get('status').innerText())+' '+err.message)});
  await key('c');await visible('objectBar');
  await sweep('Place',[...base,'objectSize','objectAngle','resetObject','keepPlacing','sceneDistance','eyeLevel',
   'raiseCamera','wideCamera','stamp','selectObject']);
  await page.evaluate(()=>{
   document.body.dataset.helpertools='large';
   document.getElementById('routeHalfway').hidden=false;
  });
  await sweep('Large tools',[...base,'objectAngle','sceneDistance','wideCamera','selectObject','routeHalfway','undo','redo']);
  await click('wideCamera');
  await sweep('Expanded',['objectSize','objectAngle','sceneDistance','wideCamera','routeStart','routeFinish']);
  await click('planMode');await click('contourWizard');
  await sweep('Chat',['helperPrompt','helperClose','assetName','routeStart','routeFinish','routeHalfway',
   'driverMode','.tools [data-tool=paint]','undo','redo','fit']);
  await key('Control+f');await visible('search');
  await click('quickSave');await visible('saveAsDialog');await key('Escape');
  await click('projectMenu');
  await sweep('Project',['drafts','saveDraft','saveAs','collaborate','open','download','exportScene','recoverPublished']);
  await click('drafts');await visible('draftCount');
  const draftCards=page.locator('#draftList .draft-card');
  const firstDraft=await draftCards.first().elementHandle();
  await sweep('Drafts',['draftSearch','draftScope','saveAsDraft','.draft-card','.draft-card [data-open-draft]','deletedDrafts summary']);
  assert.equal(await draftCards.count(),24);
  assert.equal(await get('draftCount').innerText(),'Showing 24 of 360 drafts');
  await click('draftMore');
  assert.equal(await draftCards.count(),48);
  assert(await firstDraft.evaluate(e=>e.isConnected));
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),'Open draft');
  await key('Control+f');assert.equal(await focus(),'draftSearch');
  await get('draftSearch').fill('Panuco eperon');assert.equal(await draftCards.count(),1);
  assert.match(await draftCards.first().innerText(),/Twilight/);
  await key('ArrowDown');assert.equal(await page.evaluate(()=>document.activeElement.textContent),'Open draft');
  await get('draftScope').selectOption('current');assert.equal(await draftCards.count(),0);
  assert.match(await get('draftList').textContent(),/No saved drafts on this route match/);
  await get('draftSearch').fill('Juniper eperon');assert.equal(await draftCards.count(),1);
  assert.match(await draftCards.first().innerText(),/Dawn/);
  assert.equal(await draftCards.first().locator('[data-open-draft]').getAttribute('aria-label'),'Open draft “Dawn · Éperon West”');
  await page.locator('#deletedDrafts summary').click();
  await page.locator('#deletedDraftList .draft-card').waitFor();
  assert.match(await get('deletedDraftList').textContent(),/Earlier Éperon/);
  await page.locator('#deletedDrafts summary').click();
  await draftCards.first().locator('[data-open-draft]').click();
  await get('draftDialog').waitFor({state:'hidden'});
  assert.equal(await get('currentDraftName').textContent(),'Dawn · Éperon West');
  await click('projectMenu');await click('drafts');await visible('draftCount');
  assert.equal(await get('draftSearch').inputValue(),'');
  await get('draftSearch').fill('juniper eperon');
  assert.match(await draftCards.first().innerText(),/Current draft/);
  await get('draftSearch').fill('');
  await key('Escape');await get('draftDialog').waitFor({state:'hidden'});
  if(process.env.CONTOUR_DRAFT_LAYOUT){
   await click('projectMenu');await click('drafts');await visible('draftCount');
   for(const [width,height] of [[834,561],[1366,768]]){
    await page.setViewportSize({width,height});
    await page.screenshot({path:path.join(process.env.CONTOUR_DRAFT_LAYOUT,'drafts-'+width+'.png')});
   }
   await key('Escape');
  }
  await click('projectMenu');await click('newTrack');await click('openFreeDraw');
  await page.locator('#roadFrame iframe[data-ready]').waitFor();
  const frame=page.frameLocator('#roadFrame iframe');
  await frame.locator('#demo').click();
  for(const [width,height] of sizes){
   await page.setViewportSize({width,height});
   const bounds=await frame.locator('#graph').evaluate(async graph=>{
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const map=document.getElementById('map');
    return {map:map.clientHeight,graph:graph.clientHeight,bottom:graph.getBoundingClientRect().bottom,h:innerHeight};
   });
   if(bounds.graph<65||bounds.map<135||bounds.bottom>bounds.h+.5)
    failures.push('Free Draw '+width+' '+JSON.stringify(bounds));
  }
  const plan=evidence.filter(row=>row.mode==='Plan');
  assert.ok(plan.every(row=>row.list>=210&&row.map[0]>=380&&row.map[1]>=300));
  console.table(plan.map(({width,height,list,map})=>({width,height,library:list,map:map.join(' × ')})));
  assert.deepEqual(failures,[]);
  console.log('Checked '+evidence.length+' editor layouts and '+sizes.length+' embedded sketch layouts.');
 }finally{await browser.close()}
}
run().catch(error=>{console.error(error);process.exitCode=1});
