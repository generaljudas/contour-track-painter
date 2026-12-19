import assert from 'node:assert/strict';
import {wizardWelcome} from './ui/wizard_welcome.js';

const saved=new Map(),listeners=new Map();
globalThis.localStorage={getItem:key=>saved.get(key),setItem:(key,value)=>saved.set(key,value)};
let modal=false;
const elements={};
globalThis.document={
 getElementById:id=>elements[id],
 querySelector:selector=>selector==='dialog[open]'&&modal,
 addEventListener:(type,fn)=>listeners.set(type,fn),
 removeEventListener:type=>listeners.delete(type)
};
function start(guideVisible){
 let opened=false,focused=false;
 const card=elements.wizardWelcome={hidden:true};
 elements.firstTrackGuide={hidden:!guideVisible};
 elements.guideExtra={after:element=>{assert.equal(element,card);card.inGuide=true}};
 for(const id of ['guideNext','guideBack','wizardDismiss','wizardTry']){
  elements[id]={addEventListener:(type,fn)=>{elements[id][type]=fn}};
 }
 const intro=wizardWelcome({click(){opened=true;intro.hide()},focus(){focused=true}});
 intro.show();
 return {card,intro,opened:()=>opened,focused:()=>focused};
}
saved.set('contour.firstTrackGuide.v1','already finished');
const returning=start(false);
assert.equal(returning.card.hidden,false);
assert.ok(!returning.card.inGuide);
elements.wizardTry.onclick();
assert.ok(returning.opened()&&returning.card.hidden);
assert.ok(start(false).card.hidden);
assert.equal(saved.get('contour.firstTrackGuide.v1'),'already finished');

saved.clear();modal=true;
const first=start(true);
assert.ok(first.card.hidden);
modal=false;listeners.get('close')();
assert.ok(first.card.inGuide&&!first.card.hidden);
elements.guideNext.click();
assert.ok(first.card.hidden&&!first.opened());
assert.ok(start(true).card.hidden);

saved.clear();
const dismiss=start(false);
elements.wizardDismiss.onclick();
dismiss.intro.show();
assert.ok(dismiss.card.hidden&&dismiss.focused()&&!dismiss.opened());
assert.ok(start(false).card.hidden);
console.log('Contour Wizard introduction, modal deferral, tutorial and returning profiles passed.');
