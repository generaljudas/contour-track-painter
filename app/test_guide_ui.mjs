import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

const elements=new Map(), listeners={};
class Element{
 constructor(id){this.id=id;this.hidden=false;this.open=false;this.dataset={};this.style={};this.attributes={};this.parentElement=null;this.classList={add:()=>{},remove:()=>{},contains:()=>false};}
 appendChild(el){el.parentElement=this;}
 contains(el){return el===this||el.parentElement===this;}
 setAttribute(k,v){this.attributes[k]=v;}
 removeAttribute(k){delete this.attributes[k];}
 closest(){return this;}
 getBoundingClientRect(){return {right:100,bottom:100};}
}
for(const id of ['firstTrackGuide','guideBack','guideNext','guideDismiss','guideProgress','guideTitle','guideText','guideExtra','startGuide','startNew','newTrack','createSample','assetList','viewport','saveDraft','build','runBuild','installBuild','toolTip'])elements.set(id,new Element(id));
const body=new Element('body'),dialogs=[new Element('newTrackDialog'),new Element('buildDialog'),new Element('saveAsDialog')];
const documentMock={body,getElementById:id=>elements.get(id),querySelectorAll:selector=>selector==='dialog'?dialogs:[],addEventListener:(type,fn)=>{(listeners[type]??=[]).push(fn);}};
globalThis.document=documentMock;globalThis.window={innerWidth:1000,innerHeight:700,addEventListener:()=>{}};
const saved=new Map();globalThis.localStorage={getItem:k=>saved.get(k)||null,setItem:(k,v)=>saved.set(k,v)};
let observer;globalThis.MutationObserver=class{constructor(fn){observer=fn;}observe(){}};
let timers=new Map(),nextTimer=0;globalThis.setTimeout=(fn,ms)=>{const id=++nextTimer;timers.set(id,{fn,ms});return id;};globalThis.clearTimeout=id=>timers.delete(id);
const source=await readFile(new URL('./ui/guide.js',import.meta.url),'utf8');
const {FirstTrackGuide,installToolTips}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
body.classList.contains=name=>name==='at-start';
const guide=new FirstTrackGuide();await guide.start();assert.equal(elements.get('guideTitle').textContent,'Try the practice road');
assert.equal(guide.el.parentElement,elements.get('startGuide'));
elements.get('guideNext').onclick();assert.equal(guide.step,1);
assert.match(elements.get('guideExtra').textContent,/Free Draw tutorial/);
dialogs[0].open=true;observer([{target:dialogs[0]}]);guide.event('new-track');assert.equal(guide.step,2);assert.equal(guide.el.parentElement,dialogs[0]);
body.classList.contains=()=>false;
dialogs[0].open=false;observer([{target:dialogs[0]}]);guide.event('sample-ready');assert.equal(guide.step,3);assert.equal(guide.el.parentElement,body);
guide.go(5);guide.event('saved');assert.equal(guide.step,6);dialogs[1].open=true;observer([{target:dialogs[1]}]);guide.event('build-open');assert.equal(guide.step,7);assert.match(elements.get('guideText').textContent,/Choose Build current draft/);
dialogs[2].open=true;observer([{target:dialogs[2]}]);assert.equal(guide.el.parentElement,dialogs[2]);dialogs[2].open=false;observer([{target:dialogs[2]}]);assert.equal(guide.el.parentElement,dialogs[1]);
guide.event('build-ready');assert.equal(guide.step,8);guide.event('installed');assert.equal(guide.step,9);
const resumed=new FirstTrackGuide();await resumed.start();assert.equal(resumed.step,9);await elements.get('guideDismiss').onclick();const dismissed=new FirstTrackGuide();await dismissed.start();assert.equal(dismissed.enabled,false);
installToolTips();const paint=new Element('paint');paint.dataset.tool='paint';const dispatch=(type,event)=>listeners[type].forEach(fn=>fn(event));
dispatch('pointerover',{target:paint,clientX:10,clientY:20});assert.equal(elements.get('toolTip').hidden,true);assert.equal([...timers.values()][0].ms,900);[...timers.values()][0].fn();assert.equal(elements.get('toolTip').hidden,false);assert.match(elements.get('toolTip').textContent,/Paint/);dispatch('pointerdown',{});assert.equal(elements.get('toolTip').hidden,true);
console.log('First-run progression, dialog stacking, resume, dismissal and delayed tooltips passed.');
