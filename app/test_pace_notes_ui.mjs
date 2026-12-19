import assert from 'node:assert/strict';
import {PaceNotesUI} from './ui/pace_notes.js';

const elements = new Map();
function el(id) {
 if (!elements.has(id)) elements.set(id, {replaceChildren(...children) {this.children = children;}});
 return elements.get(id);
}
globalThis.document = {getElementById:el};
globalThis.Option = class {constructor(text, value) {Object.assign(this, {text, value});}};
const state = {stage:{key:'route', supports_dressing:true}, doc:{}, station:95};
const data = {start_m:40, calls:[
 {station_m:40, expected:['Crest'], limits:[0,24]},
 {station_m:90, expected:['Into','Left4','Long'], limits:[-24,10]}
]};
let resolve, position, changes = 0;
const ui = new PaceNotesUI({
 current:() => state,
 preview:() => new Promise(r => {resolve = r;}),
 jump:station => {position = station;},
 change:edits => {
  changes++;
  if (edits.length) state.doc.pace_note_edits = edits;
  else delete state.doc.pace_note_edits;
  ui.sync();
 }
});
ui.sync();
el('pacePanel').open = true;
const loaded = ui.load();
resolve(data);
await loaded;
assert.equal(el('paceList').value, '1');
assert.equal(position, 90);
assert.equal(changes, 0);
el('paceCue').onchange({target:{value:'Right3'}});
assert.equal(el('paceList').children[1].text, '50 m · Into Right 3 Long');
el('paceLater').onclick();
el('paceLater').onclick();
assert.equal(position, 100);
assert.equal(el('paceLater').disabled, true);
assert.deepEqual(state.doc.pace_note_edits, [{station_m:90,expected:data.calls[1].expected,cue:'Right3',offset_m:10}]);
el('paceCue').onchange({target:{value:''}});
assert.equal(el('paceEarlier').disabled, true);
assert.equal(state.doc.pace_note_edits[0].cue, null);
el('paceReset').onclick();
assert.deepEqual(state.doc, {});
el('pacePrev').onclick();
assert.equal(position, 40);
assert.equal(el('paceEarlier').disabled, true);
state.station = 92;
ui.nearest();
assert.equal(el('paceList').value, '1');
assert.equal(position, 40);

state.doc = {};
ui.sync();
el('pacePanel').open = true;
const pending = ui.load();
state.doc = {};
state.stage.official = true;
ui.sync();
resolve(data);
await pending;
assert.equal(el('pacePanel').hidden, true);
assert.equal(el('paceControls').hidden, true);
console.log('Pace note selection, wording, timing, reset and stale preview passed.');
