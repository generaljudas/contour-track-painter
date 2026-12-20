import assert from 'node:assert/strict';
import {checkEdit,checkResult} from './ui/feature_contract.js';
import {previewEdit,applyEdit} from './ui/wizard_paint.js';
import {library,exportTool,importTool} from './ui/wizard_library.js';

const click={id:'preview',value:null};
const point={m:50,offset:6};
const edit={version:1,kind:'place',items:[point]};
for(const wrong of [null,{id:'a',value:1},{}])assert.throws(()=>checkEdit(edit,100,wrong));
for(const invalid of [{...edit,version:2},{...edit,kind:'save'},{...edit,path:'file'},
 {...edit,items:[]},{...edit,items:Array(129).fill(point)},
 ...[{m:-1},{offset:0},{scale:11},{angle:Infinity},{asset:'other'},{m:101},{maxSlope:91}].map(p=>({...edit,items:[{...point,...p}]})),
 ...[[500],[-1],[1,1],[.5]].map(items=>({...edit,kind:'remove',items}))])
 assert.throws(()=>checkEdit(invalid,100,click));
assert.throws(()=>checkResult({view:'hello',edit,jump:10},100,click));
const survey={stage:{length:100},at:m=>[m,0,0,6],height:(x,y)=>y<0?null:x/2};
const ctx={survey,doc:{},rows:[],serial:7,station:5,count:0,asset:{path:'tree',group:'Trees'},
 canPlace:(_,x,y)=>x<90&&y>0,occupied:x=>x===1};
const plan=previewEdit(ctx,{...edit,items:[point,point,{...point,m:95},{...point,m:1},
 {...point,offset:-2},{...point,m:4,maxSlope:20}]},click);
assert.equal(plan.skipped,5);
assert.equal(ctx.rows.length,0);
assert.equal(plan.points[0].y,9);
assert.equal(plan.points[0].x,50);
for(const stale of [{serial:8},{rows:[]},{station:6},{doc:{}},{asset:{...ctx.asset}},{blocked:true},{survey:{...survey}}])
 assert.throws(()=>applyEdit(plan,{...ctx,...stale}));
for(const invalid of [{blocked:true},{asset:{group:'Terrain'}},{asset:{available:false}},{survey:{stage:{official:true}}}])
 assert.throws(()=>previewEdit({...ctx,...invalid},edit,click));
const rows=applyEdit(plan,ctx);
assert.match(rows[0].id,/^paint-/);
assert.equal(ctx.rows.length,0);
const originals=[{id:'original'},...Array.from({length:497},(_,i)=>({id:String(i)})),...rows,
 {id:'event-1',asset:'tree'},{id:'other',asset:'stone'}];
const painted={...ctx,rows:originals,count:501};
const cleanup=previewEdit(painted,{version:1,kind:'remove',items:[497,498,499]},click);
assert.equal(cleanup.skipped,2);
assert.deepEqual(applyEdit(cleanup,painted),originals.filter(p=>p!==rows[0]));
assert.equal(originals.length,501);

const feature={title:'Rows',source:'return {view:"Rows"}'};
const storage=new Map([['contour.wizard.library.v1',JSON.stringify([feature])]]);
const shelf=library({getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)});
const old=shelf.list()[0];
assert.deepEqual(old.feature,feature);
const updated={...feature,title:'Wide rows'};
shelf.keep(updated,'private goal',old);
const newer=shelf.list()[0];
assert.equal(newer.history.length,1);
assert.throws(()=>shelf.keep(updated,'',old));
assert.deepEqual(importTool(exportTool({...updated,goal:'private',road:[1]})),updated);
assert.throws(()=>importTool('{"format":"contour-tool/1","api":2}'));
shelf.change(newer,'toggle');
assert.equal(shelf.list()[0].enabled,false);
shelf.change(newer,'revert');
assert.deepEqual(shelf.read(),[feature]);
assert.deepEqual(JSON.parse(storage.get('contour.wizard.library.v1')),[feature]);
shelf.change(old,'toggle');
shelf.change(old,'shortcut','3');
shelf.change(old,'settings',{spacing:15,road:[1,2],id:'do not store'});
assert.deepEqual(shelf.shortcut('3').settings,{spacing:15});
shelf.keep(updated);
assert.throws(()=>shelf.change(shelf.list()[0],'shortcut','3'),/belongs/);
assert.throws(()=>shelf.change(old,'shortcut','S'));
shelf.change(old,'toggle');
assert.equal(shelf.shortcut('3'),undefined);
const key='contour.wizard.library.v2';
storage.set(key,JSON.stringify([null,{...old,api:2}]));
assert.equal(shelf.list()[0].broken,true);
assert.throws(()=>shelf.change(old,'toggle'));
shelf.keep(updated,'repair',old);
assert.equal(shelf.list()[1].api,1);
assert.equal(JSON.parse(storage.get(key))[0],null);
console.log('Personal tool proposals, stale edits, locked items, storage, sharing, repair and rollback passed.');
