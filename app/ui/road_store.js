import {driveMemory,rememberTurn} from './road_memory.js';

// Persist descriptions and measurements only. Never revive actionable previews,
// images, tool requests, planner programs, or another editor's chat.
export function compactRoad(turns){
 const pin=turns.findLast(t=>t.protect!==undefined);
 return turns.flatMap(t=>{
  if(t.preference)return [{preference:t.preference.slice(0,300)}];
  if(t===pin&&t.protect)return [{protect:t.protect}];
  if(!['Applied as an unsaved edit.','Saved edit.'].includes(t.outcome))return [];
  const a=t.actions?.[0];
  const record={request:t.request.slice(0,350),measurements:t.measurements?.slice(0,280),
   feel:t.feel,anchor:t.anchor};
  if(t.target?.number){
   const {number,goal,dimension,before,after,peak,bankBefore,widthBefore,widthAfter,heightAfter}=t.target;
   record.corner={number,goal,dimension,before,after,peak,bankBefore,widthBefore,widthAfter,heightAfter};
  }
  if(a?.value==='stage')Object.assign(record,{settings:a.detail,drive:t.drive,
   originalBrief:(t.originalBrief??t.request).slice(0,1200)});
  return [record];
 });
}

export function restoredRoad(records){
 return records.map(r=>{
  if(r.preference)return {request:'Remember '+r.preference,preference:r.preference};
  if(r.protect)return {request:'Keep that corner',protect:r.protect};
  return {...r,outcome:'Saved edit.',actions:r.settings?[{op:'roadEdit',value:'stage',detail:r.settings}]:[],
   target:r.corner??(r.anchor?{}:undefined)};
 });
}

export function sketchScope(saved){
 return {sketch:saved.id,revision:saved.revision};
}

export function stageScope(stage,draft){
 return draft?.id&&draft.stage===stage?{stage,draft:draft.id}:{stage};
}

export async function roadStore(rpc,scope=null){
 const data=scope?await rpc('wizard.memory.get',{scope}):{version:'',records:[]};
 return localRoadStore(rpc,scope,data);
}

export function localRoadStore(rpc,scope=null,data={version:'',records:[]}){
 let version=data.version,records=data.records;
 const turns=restoredRoad(records);
 let chain=Promise.resolve();
 function write(next,destination){
  if(!destination&&!scope)return Promise.resolve();
  const task=chain.then(async()=>{
   destination??=scope;
   const same=scope&&destination.sketch===scope.sketch&&destination.revision===scope.revision&&
    destination.stage===scope.stage&&destination.draft===scope.draft;
   if(typeof next==='function')next=next(records);
   const saved=await rpc('wizard.memory.save',{scope:destination,records:next,expected:same?version:''});
   records=saved.records;version=saved.version;scope=destination;
  });
  chain=task.catch(()=>{});
  return task;
 }
 return {
  turns,
  get scope(){return scope},
  get brief(){return driveMemory(restoredRoad(records))},
  async save(destination){
   await write(compactRoad(turns),destination);
  },
  // An explicit note must not checkpoint any unsaved changes to the road.
  async note(preference,replaceNote){
   if(!scope)return;
   await write(current=>{
    const old=current.filter(r=>r.preference)[replaceNote];
    if(replaceNote!==undefined&&!old)throw Error('That note changed. Check your brief first.');
    return [...current.filter(r=>r!==old),{preference}];
   });
   rememberTurn(turns,{request:'Remember '+preference,preference,replaceNote});
  },
  async clear(){
   await write([]);
   turns.length=0;
  },
  flush:()=>chain
 };
}
