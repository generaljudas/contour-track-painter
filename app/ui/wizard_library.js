import {checkFeature} from './feature_contract.js';

const key='contour.wizard.library.v1';
export function library(storage){
 function read(){
  const saved=JSON.parse(storage.getItem(key)||'[]');
  if(!Array.isArray(saved)||saved.length>20)throw Error('Invalid tool library.');
  return saved.map(checkFeature);
 }
 function same(item,feature){
  return item.title===feature.title&&item.source===feature.source;
 }
 function keep(feature){
  const item=checkFeature(feature),saved=read();
  if(saved.some(f=>same(item,f)))return;
  if(saved.length>=20)throw Error('You have 20 tools. Remove one to make room.');
  storage.setItem(key,JSON.stringify([item,...saved]));
 }
 function remove(feature){
  storage.setItem(key,JSON.stringify(read().filter(f=>!same(f,feature))));
 }
 return {read,keep,remove,same};
}
