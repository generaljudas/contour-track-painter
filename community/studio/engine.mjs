import variant from '@jitl/quickjs-singlefile-cjs-release-sync';
import {newQuickJSWASMModuleFromVariant} from 'quickjs-emscripten-core';
import {checkSource,validatePanel} from '../../app/ui/studio_contract.js';

// Called only inside a disposable worker. No JS host functions or module loader
// are given to the QuickJS context. Only read a bounded JSON string back.
export async function execute(source,input){
 checkSource(source);
 const code=JSON.stringify(input);
 if(!code||code.length>80000)throw Error('Road sample too large.');
 const module=await newQuickJSWASMModuleFromVariant(variant);
 const vm=module.newContext();
 try{
  vm.runtime.setMemoryLimit(8*1024*1024);
  vm.runtime.setMaxStackSize(256*1024);
  const deadline=Date.now()+150;
  vm.runtime.setInterruptHandler(()=>Date.now()>deadline);
  const script='"use strict"; JSON.stringify((function({road,length,values}){\n'+source+'\n})('+code+'))';
  const result=vm.evalCode(script,'panel.js',{type:'global'});
  if(result.error){
   result.error.dispose();
   throw Error(Date.now()>=deadline?'Panel timed out.':'Panel failed. Check syntax, limits and returned values.');
  }
  let json;
  try{
   if(vm.typeof(result.value)!=='string')throw Error('Return a panel object.');
   json=vm.getString(result.value);
  }finally{result.value.dispose()}
  if(json.length>16000)throw Error('Panel output too large.');
  return validatePanel(JSON.parse(json),input.length);
 }finally{vm.dispose()}
}
