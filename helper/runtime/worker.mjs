import {execute} from './engine.mjs';
self.onmessage=async ({data})=>{
 try{self.postMessage({panel:await execute(data.feature,data.input)})}
 catch(error){self.postMessage({error:String(error?.message||'Panel failed.').slice(0,120)})}
};
