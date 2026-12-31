import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
import {setBackground} from './ui/greece_fill_ui.js';

const code=await readFile(new URL('./ui/app.js',import.meta.url),'utf8');
const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
assert.doesNotMatch(code+html,/getImperial|Verify Imperial survey|Apply Imperial Dunes/);
const part=(a,b)=>code.slice(code.indexOf(a),code.indexOf(b,code.indexOf(a)));
const status={textContent:''},select={value:'imperial_360'};
const doc={stage:'lidar-123456789abc',added:[{id:'manual'}],far_away:{preset:'elatia_360',variation:5}};
let calls=0,resolve,reject,history=[];
const env={doc,stage:{},setBackground,syncRoadWidth(){},loading:false,loadToken:1,setTimeout,clearTimeout,
 $:id=>id==='farPreset'?select:status,
 rpc:method=>{
  assert.equal(method,'far_away.prepare_imperial');
  calls++;
  return new Promise((ok,fail)=>{resolve=ok;reject=fail});
 },
 snapshot:()=>structuredClone(doc),syncFar(){},record:s=>history.push(s)};
vm.runInNewContext(part('let surveyRequest=', 'bindDressing(()=>')+part('function changeFar()', 'for(const id of'),env);
assert.equal(calls,0);
env.changeFar();
assert.equal(history.length,0);
assert.equal(doc.far_away.variation,5);
assert.equal(calls,0);
// Short paint tests have no Autofill and retain the legacy selector.
env.stage.test_window={from_m:20,to_m:45};
env.changeFar();
assert.equal(doc.far_away.preset,'imperial_360');
assert.equal(history[0].far_away.variation,5);
assert.deepEqual(doc.added,[{id:'manual'}]);
const pending=env.prepareImperial();
assert.equal(calls,1);
select.value='elatia_360';env.changeFar();
reject(Error('offline'));
await pending;
assert.equal(status.textContent,'');
assert.equal(doc.far_away.preset,'elatia_360');
select.value='imperial_360';env.changeFar();
const failed=env.prepareImperial();
reject(Error('offline'));
await failed;
assert.equal(status.textContent,'offline');
const retry=env.prepareImperial();
resolve({ready:true});
await retry;
assert.equal(status.textContent,'');
assert.equal(history.length,3);
await env.prepareImperial();
assert.equal(calls,3);
console.log('Automatic Imperial preparation, shared download, stale results, undo snapshot and retry passed.');
