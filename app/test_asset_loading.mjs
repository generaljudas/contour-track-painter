import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

class Element {
 constructor(tag){this.tag=tag;this.children=[];this.parent=null;}
 setAttribute(name,value){this[name]=value;}
 append(...children){for(const child of children){child.remove();child.parent=this;this.children.push(child);}}
 remove(){if(this.parent){this.parent.children.splice(this.parent.children.indexOf(this),1);this.parent=null;}}
 replaceWith(next){const parent=this.parent,index=parent.children.indexOf(this);this.parent=null;next.parent=parent;parent.children[index]=next;}
}
const source=await readFile(new URL('./ui/app.js',import.meta.url),'utf8');
const start=source.indexOf('function assetArt(a)');
const end=source.indexOf('\nlet ecosystemAssets=',start);
assert.ok(start>=0&&end>start);
const assetArt=vm.runInNewContext('('+source.slice(start,end)+')',{document:{createElement:tag=>new Element(tag)},encodeURIComponent});
const asset={name:'Tree',path:'/some asset'};
let shell=assetArt(asset),[image,spinner]=shell.children;
assert.equal(image.src,'/api/thumb?asset=%2Fsome%20asset');
assert.equal(spinner.className,'asset-loading');
image.onload();
assert.deepEqual(shell.children,[image]);

shell=assetArt(asset);[image,spinner]=shell.children;
const selected=new Element('div');selected.append(...shell.children.slice());
image.onerror();
assert.equal(selected.children.length,1);
assert.equal(selected.children[0].textContent,'Preview unavailable');
assert.equal(spinner.parent,null);
console.log('Asset previews show loading indicators and resolve on success or failure.');
