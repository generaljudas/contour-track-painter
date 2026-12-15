import assert from 'node:assert/strict';
import {startScreen} from './ui/start.js';

function element(){
 return {value:'',children:[],dataset:{},append(...nodes){this.children.push(...nodes);},
  replaceChildren(){this.children=[];this.textContent='';},scrollIntoView(){}};
}
const tracks=element(),search=element(),notice=element();
const elements={trackList:tracks,trackSearch:search,startNotice:notice};
globalThis.document={getElementById:id=>elements[id],createElement:element};
const saved=[{id:'b',name:'River',modified:12},{id:'a',name:'Hill',modified:1},
 {id:'c',name:'Forest',modified:null}];
const opened=[];
async function start(rows,remembered,requested){
 globalThis.localStorage={getItem:key=>key==='contour.lastStage'?remembered:null};
 await startScreen({list:async()=>[...rows],open:async key=>opened.push(key),requested});
}

await start([]);
assert.match(tracks.textContent,/New Track/);
await start(saved,'gone');
assert.deepEqual(tracks.children.map(button=>button.children[0].textContent),['River','Hill','Forest']);
await start(saved,'a');
assert.equal(tracks.children[0].children[0].textContent,'Hill');
assert.equal(tracks.children[0].children[1].textContent,'Last opened');
assert.deepEqual(opened,[]);
await tracks.children[1].onclick();
assert.deepEqual(opened,['b']);
await start(saved,'a','missing');
assert.match(notice.textContent,/unavailable/);
assert.deepEqual(opened,['b']);
await start(saved,'a','c');
assert.deepEqual(opened,['b','c']);
await start([...saved,...saved.map(row=>({...row,id:row.id+'2'}))]);
assert.equal(search.hidden,false);
search.value='HILL';search.oninput();
assert.equal(tracks.children.length,2);
search.value='missing';search.oninput();
assert.match(tracks.textContent,/No tracks match/);
assert.deepEqual(opened,['b','c']);
console.log('Empty and returning workspaces, explicit opening, stale routes and track search passed.');
