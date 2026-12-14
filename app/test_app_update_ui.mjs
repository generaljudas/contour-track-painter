import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('./ui/app.js',import.meta.url),'utf8');
const ids=['appUpdate','appUpdateDialog','appUpdateStatus','appUpdateName','appUpdateSave','appUpdateDiscard','appUpdateCancel','appUpdateNameRow'];
function start({pending=false,build=false,named=true,saveFails=false}={}){
 const messages=[],notes=[],saves=[];
 const elements=new Map(ids.map(id=>[id,{hidden:true,open:false,showModal(){this.open=true;},close(){this.open=false;},focus(){},select(){},addEventListener(){}}]));
 const webview={postMessage(message){messages.push(message.type);},addEventListener(_,callback){this.receive=callback;}};
 const scope={window:{chrome:{webview}},document:{querySelector(){return null;}},$:id=>elements.get(id),
  loading:false,creatingTrack:false,loadingPhotoRequest:null,gesture:null,pendingChanges:pending,saveChain:Promise.resolve(),
  stage:{name:'Hafren'},note:message=>notes.push(message),stopNavigation(){},rpc:async method=>{assert.equal(method,'workflow.active');return build;},
  workUI:{editingDraft:()=>named,async updateDraft(){saves.push('existing');if(saveFails)throw Error('Draft conflict');scope.pendingChanges=false;return true;},
   async saveDraft(name){saves.push(name);scope.pendingChanges=false;return true;}}};
 vm.runInNewContext(source.slice(source.indexOf('let installingAppUpdate=')),scope);
 webview.receive({data:{type:'desktop-update',state:'available',detail:'0.3.0-beta.6'}});
 assert.equal(elements.get('appUpdate').hidden,false);
 elements.get('appUpdate').onclick();
 webview.receive({data:{type:'desktop-update',state:'ready',detail:'0.3.0-beta.6'}});
 return {elements,messages,notes,saves,scope};
}
const tick=()=>new Promise(setImmediate);
let test=start();await tick();
assert.deepEqual(test.messages,['update-check','update-prepare','update-install']);
test=start({pending:true,build:true});await tick();
assert.match(test.notes.at(-1),/wait for the stage build/i);assert.equal(test.messages.includes('update-install'),false);
test=start({pending:true});await tick();
test.elements.get('appUpdateCancel').onclick();assert.equal(test.scope.pendingChanges,true);
assert.equal(test.messages.includes('update-install'),false);
test=start({pending:true});await tick();
test.elements.get('appUpdateDiscard').onclick();assert.equal(test.messages.at(-1),'update-install');assert.deepEqual(test.saves,[]);
test=start({pending:true});await tick();
await test.elements.get('appUpdateSave').onclick();assert.deepEqual(test.saves,['existing']);assert.equal(test.messages.at(-1),'update-install');
test=start({pending:true,named:false});await tick();
test.elements.get('appUpdateName').value='Roadside';
await test.elements.get('appUpdateSave').onclick();assert.deepEqual(test.saves,['Roadside']);assert.equal(test.messages.at(-1),'update-install');
test=start({pending:true,saveFails:true});await tick();
await test.elements.get('appUpdateSave').onclick();assert.equal(test.scope.pendingChanges,true);
assert.match(test.elements.get('appUpdateStatus').textContent,/draft conflict/i);assert.equal(test.messages.includes('update-install'),false);
console.log('Contour update UI passed clean restart, active build, cancel, discard, first save and save-conflict scenarios.');
