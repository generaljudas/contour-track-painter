import variant from '@jitl/quickjs-singlefile-cjs-release-sync';
import {newQuickJSWASMModuleFromVariant} from 'quickjs-emscripten-core';
import {checkFeature,checkResult} from '../../app/ui/feature_contract.js';

// Called only inside a disposable worker. No JS host functions or module loader
// are given to the QuickJS context. Only read a bounded JSON string back.
export async function execute(feature,input){
 const {source}=checkFeature(feature);
 const code=JSON.stringify(input);
 if(!code||code.length>160000)throw Error('Road sample too large.');
 const module=await newQuickJSWASMModuleFromVariant(variant);
 const vm=module.newContext();
 try{
  vm.runtime.setMemoryLimit(8*1024*1024);
  vm.runtime.setMaxStackSize(256*1024);
  const deadline=Date.now()+150;
  vm.runtime.setInterruptHandler(()=>Date.now()>deadline);
  const script='"use strict"; JSON.stringify((function({road,length,station,painted,objects,state,event}){\n'+
   'const h=(tag,props,...children)=>({tag,props:props||{},children:children.flat().filter(x=>x!=null&&x!==false)});\n'+
   source+'\n})('+code+'))';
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
  if(json.length>32000)throw Error('Feature output too large.');
  return checkResult(JSON.parse(json),input.length,input.event);
 }finally{vm.dispose()}
}
