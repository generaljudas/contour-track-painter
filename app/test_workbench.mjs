import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {filtersLabel,nextCard,readFavourites} from './ui/workbench.js';
import {fitWidths} from './ui/panel_widths.js';
import {searchTools} from './ui/tool_finder.js';

assert.deepEqual([...readFavourites('["/Tree",null,4,{},false,"/Tree","/Rock"]')],['/Tree','/Rock']);
for(const raw of ['oops',null,'false','"a"','{}','[null,""]'])
 assert.equal(readFavourites(raw).size,0);
assert.equal(filtersLabel('all','standard').label,'Filters');
assert.equal(filtersLabel('untested','details').label,'Filters · 2');
assert.equal(filtersLabel('all','details').description,'Fine only');
assert.equal(filtersLabel('tested','standard').description,'Tested · Fine details hidden');
for(const columns of [1,2,3,4,6]){
 assert.equal(nextCard(0,14,columns,'ArrowDown'),columns);
 assert.equal(nextCard(13,14,columns,'ArrowUp'),13-columns);
 assert.equal(nextCard(0,14,columns,'ArrowLeft'),0);
 assert.equal(nextCard(13,14,columns,'ArrowDown'),13);
 assert.equal(nextCard(0,14,columns,'End'),13);
 assert.equal(nextCard(13,14,columns,'Home'),0);
 assert.equal(nextCard(0,14,columns,'Enter'),undefined);
 assert.equal(nextCard(0,0,columns,'ArrowRight'),undefined);
}
const rows=[['Stage','360° background',''],['Project','Save As','Ctrl Shift S'],['Brush','Paint','1']];
assert.deepEqual(searchTools('  BACK   360 ',rows),[rows[0]]);
assert.deepEqual(searchTools('Shift ctrl',rows),[rows[1]]);
assert.deepEqual(searchTools('PAINT Brush',rows),[rows[2]]);
assert.deepEqual(searchTools('  ',rows),rows);
assert.deepEqual(searchTools('background brush',rows),[]);

for(const invalid of [null,{},['99',2],[1,2,3],[1,NaN],[Infinity,5]])
 assert.equal(fitWidths(834,invalid),undefined);
assert.deepEqual(fitWidths(1920,[999,1]),[420,210]);
assert.deepEqual(fitWidths(1400,[300,287]),[300,287]);
for(let w=790;w<=2000;w++){
 const [left,right]=fitWidths(w,[320,350]);
 assert(left>=188&&right>=210);
 assert(w-left-right>=390);
}
const html=await readFile(new URL('./ui/index.html',import.meta.url),'utf8');
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(match=>match[1]);
assert.equal(new Set(ids).size,ids.length,'duplicate ID');
for(const [,controls] of html.matchAll(/aria-controls="([^"]+)"/g))
 for(const id of controls.split(' '))assert.ok(ids.includes(id),'Missing controlled panel '+id);
console.log('Workbench filter descriptions, favourites, grid navigation, command search and panel identities passed.');
