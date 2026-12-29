// Part of CheckEditorLayout, entirely synthetic and local. Render both 3D and a missing-survey fallback.
const assert=require('node:assert/strict');

module.exports=async function checkReplay(page,sweep){
 const el=id=>page.locator('#film'+id);
 const click=id=>el(id).click(), key=k=>page.keyboard.press(k);
 const distance=async()=>Number(await el('Distance').inputValue());
 const at=async d=>page.waitForFunction(target=>Math.abs(document.querySelector('#filmDistance').valueAsNumber-target)<.001,d);
 const waitFrame=async()=>page.waitForFunction(()=>document.querySelector('#filmMessage').hidden&&
  document.querySelector('#filmMode').textContent.startsWith('Framing preview'));
 await page.evaluate(async()=>{
  const {reviewCameras}=await import('/replay_ui.js');
  const original=window.fetch;
  const shots=Array.from({length:12},(_,i)=>{
   const start=i*100;
   return {number:i+1,keys_m:[0,25,50,75,100].map(x=>x+start),lens_mm:[90,42,12,36,72],
    eye_m:[start+50,5,4],start_m:start,pass_m:start+50,end_m:start+100,rise_m:0,turn_deg:30,
    sweep_deg:i===2?75:36,events:i===0?2:0,review_m:i===0?[[0,0],[77,79]]:[],
    sites:[2,5].includes(i)?[{kind:'field',at_m:start+33,target_m:[start+25,15,3],side:'right',distance_m:38}]:[]};
  });
  const plan_id='practice',id='exercise';
  const info={id,plan_id,shots,stage:'lidar-010203040506',revision:'practice',surface:{road_texture_width_m:0},
   coverage:{state:'measured'},length_m:1200,points:2,sensor_width_mm:23.76,target_height_m:.85,site_check:'projection'};
  const packet=(data,tail=[])=>{
   const header=new TextEncoder().encode(JSON.stringify(data));
   const n=4*Math.ceil(header.length/4);
   return new Response(new Blob([new Uint32Array([n]),header,new Uint8Array(n-header.length).fill(32),new Float32Array(tail)]));
  };
  Object.defineProperty(navigator,'clipboard',{configurable:true,value:{
   writeText:async text=>{if(window.denyCopy)throw Error('offline');window.copiedShots=JSON.parse(text)}
  }});
  window.sceneCalls=[];
  window.fetch=async(url,options)=>{
   const path=new URL(url,location.href);
   if(path.pathname==='/api/driver/replay-line'){
    if(window.failLine)return Response.json({error:'No build'},{status:404});
    return packet({...info,revision:window.wrongSurvey?'other':info.revision},[0,0,0,0,1200,1200,0,0]);
   }
   if(path.pathname==='/api/driver/replay-scene'){
    const shot=Number(path.searchParams.get('shot'));
    window.sceneCalls.push(shot);
    if(window.failScene)return Response.json({error:'No cell'},{status:404});
    return packet({shot,plan_id,parts:[],wires:[]});
   }
   return original(url,options);
  };
  const rpc=async(method,args)=>{
   if(method!=='replay.review'||args.id!==id||args.check_sites!==true)throw Error('Unexpected request');
   return {...info,site_check:'sightlines',shots:shots.map(s=>({...s,sites:s.number===3?s.sites:[]}))};
  };
  window.testReview=()=>reviewCameras({id,draft_name:'First pass',plan:{plan_id},status:'ready'},null,rpc);
 });
 const open=()=>page.evaluate(()=>window.testReview());
 await open();await waitFrame();
 await sweep('Replay',['filmDone','filmKeys','filmCanvas','filmPlay','filmPass','filmPrev','filmNext',
  'filmLoop','filmSpeed','filmDistance','filmStrip','filmLane','filmCar','filmWide','filmPin','filmActors',
  'filmPlan','filmCheck','filmFilter','filmFind','filmCopy','filmRoute','.filmRow']);
 await click('Check');await at(0);await click('Check');await at(78);
 await key('Shift+ArrowLeft');await at(77.75);
 await click('Pin');
 await el('Filter').selectOption('sites');await page.locator('.filmRow').first().click();await at(233);
 await sweep('Replay sites',['filmScout','filmSite','filmCheck','filmPass','filmPin','filmPlay','filmDistance','filmFilter','.filmRow']);
 await click('Next');await at(533);await click('Prev');await at(233);
 await click('Scout');await page.waitForFunction(()=>document.querySelectorAll('.filmRow').length===1);
 await click('Copy');
 assert.equal(await page.evaluate(()=>window.copiedShots.site_check),'sightlines');
 assert.equal(await page.evaluate(()=>window.copiedShots.shots[0].cue_m),233);
 await click('Pass');await at(250);await key('s');
 await el('Filter').selectOption('stars');await click('Copy');
 assert.deepEqual(await page.evaluate(()=>window.copiedShots.shots.map(s=>s.cue_m)),[77.75,250]);
 await page.evaluate(()=>{window.denyCopy=true});await click('Copy');await el('Clipboard').waitFor({state:'visible'});
 assert.equal(JSON.parse(await el('Clipboard').inputValue()).shots.length,2);
 await key('Escape');assert(!await el('Clipboard').isVisible());
 await click('Plan');await el('Map').waitFor({state:'visible'});
 await click('Loop');await key('End');await at(300);await key('Space');
 await page.waitForFunction(()=>document.querySelector('#filmDistance').valueAsNumber<240);
 await key('Space');assert.ok((await distance())>=200);
 await click('Wide');assert(!await el('List').isVisible());
 await click('Keys');await key('Escape');assert(!await el('Help').isVisible());
 await key('Escape');await el('Review').waitFor({state:'hidden'});
 await page.evaluate(()=>{window.wrongSurvey=true});await open();await el('Map').waitFor({state:'visible'});
 assert(await el('Plan').isDisabled());await el('Filter').selectOption('stars');
 assert.equal(await page.locator('.filmRow').count(),2);
 await page.locator('.filmRow').first().click();await at(77.75);
 await el('Find').fill('#88');assert(await el('Copy').isDisabled());
 await page.locator('.filmEmpty button').click();assert.equal(await page.locator('.filmRow').count(),12);
 await el('Distance').fill('1199');await key('Enter');await at(1199);
 await key('ArrowRight');await at(1200);await click('Done');
 await page.evaluate(()=>{window.wrongSurvey=false;window.failLine=true});await open();
 assert.equal(await el('MessageText').textContent(),'No build');
 await page.evaluate(()=>{window.failLine=false;window.failScene=true});await click('Retry');
 await page.waitForFunction(()=>document.querySelector('#filmMessageText').textContent==='No cell');
 await page.evaluate(()=>{window.failScene=false});await click('Retry');await waitFrame();
 await click('Done');await el('Review').waitFor({state:'hidden'});
 assert.equal(await page.locator('#saveStatus').innerText(),'Manual save');
};
