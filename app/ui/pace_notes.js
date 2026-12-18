const $ = id => document.getElementById(id);
const turns = ['Left', 'Right'].flatMap(side => ['HP',1,2,3,4,5,6].map(rank => side + rank));
const cues = [...turns, 'Crest', 'KinksStartingLeft', 'KinksStartingRight'];
const baseCue = tokens => tokens.find(token => cues.includes(token));

function label(token) {
 if (token == null) return 'Skip call';
 if (token.startsWith('KinksStarting')) return 'Kinks starting ' + token.slice(13).toLowerCase();
 if (token.endsWith('HP')) return 'Hairpin ' + token.slice(0,-2).toLowerCase();
 return token.replace(/([a-z])([1-6])/, '$1 $2').replace('VeryLong','Very long');
}

function spoken(call, cue) {
 if (turns.includes(cue) && turns.includes(baseCue(call.expected))) {
  return call.expected.map(t => label(turns.includes(t) ? cue : t)).join(' ');
 }
 return label(cue);
}

export class PaceNotesUI {
 constructor({current, preview, jump, change}) {
  Object.assign(this, {current, preview, jump, change});
  this.panel = $('pacePanel');
  this.panel.ontoggle = () => { if (this.panel.open) this.load(); };
  $('paceRetry').onclick = () => this.load();
  $('paceList').onchange = e => this.select(Number(e.target.value));
  $('pacePrev').onclick = () => this.select(this.index - 1);
  $('paceNext').onclick = () => this.select(this.index + 1);
  $('paceCue').replaceChildren(...[...cues, null].map(cue => new Option(label(cue), cue ?? '')));
  $('paceCue').onchange = e => this.edit(e.target.value || null, e.target.value ? this.offset : 0);
  $('paceEarlier').onclick = () => this.edit(this.cue, Math.max(this.call.limits[0], this.offset - 5));
  $('paceLater').onclick = () => this.edit(this.cue, Math.min(this.call.limits[1], this.offset + 5));
  $('paceReset').onclick = () => this.edit(baseCue(this.call.expected), 0);
 }

 sync() {
  const {doc, stage} = this.current();
  this.panel.hidden = !stage?.supports_dressing || !!stage.official || !!doc?.test_window;
  if (this.doc !== doc) {
   this.token = null;
   this.doc = doc;
   this.data = null;
   this.panel.open = false;
   $('paceControls').hidden = true;
  } else if (this.panel.open && this.data && this.edits !== doc.pace_note_edits) {
   this.renderList();
  }
 }

 async load() {
  const {stage, doc, loading} = this.current();
  if (this.panel.hidden || loading || !doc) return;
  if (this.data) {
   this.nearest(true);
   return;
  }
  const token = this.token = {};
  $('paceControls').hidden = $('paceRetry').hidden = true;
  $('paceStatus').textContent = 'Reading generated calls…';
  try {
   const data = await this.preview(stage.key);
   if (this.token !== token || this.current().doc !== doc) return;
   this.data = data;
   this.index = 0;
   this.renderList();
   if (this.panel.open) this.nearest(true);
  } catch (error) {
   if (this.token !== token) return;
   $('paceStatus').textContent = error.message;
   $('paceRetry').hidden = false;
  }
 }

 renderList() {
  this.edits = this.doc.pace_note_edits;
  this.byStation = new Map((this.edits || []).map(e => [Math.fround(e.station_m), e]));
  const calls = this.data.calls;
  $('paceList').replaceChildren(...calls.map((call, i) => {
   const edit = this.byStation.get(Math.fround(call.station_m));
   const metres = Math.round(call.station_m + (edit?.offset_m || 0) - this.data.start_m);
   return new Option(metres + ' m · ' + spoken(call, edit ? edit.cue : baseCue(call.expected)), i);
  }));
  $('paceControls').hidden = !calls.length;
  $('paceStatus').textContent = calls.length ? 'Choose a call or use the route position slider to find one.' : 'No calls on this timed route.';
  if (calls.length) this.select(this.index, false);
 }

 nearest(jump = false) {
  if (!this.panel.open || !this.data?.calls.length) return;
  const {station} = this.current();
  let distance = Infinity, index = 0;
  this.data.calls.forEach((call, i) => {
   const edit = this.byStation.get(Math.fround(call.station_m));
   const gap = Math.abs(call.station_m + (edit?.offset_m || 0) - station);
   if (gap < distance) { index = i; distance = gap; }
  });
  this.select(index, jump);
 }

 select(index, jump = true) {
  const call = this.data.calls[index];
  if (!call) return;
  this.call = call;
  this.index = index;
  const edit = this.byStation.get(Math.fround(call.station_m));
  this.cue = edit ? edit.cue : baseCue(call.expected);
  this.offset = edit?.offset_m || 0;
  $('paceList').value = String(index);
  $('paceCue').value = this.cue ?? '';
  $('pacePrev').disabled = index === 0;
  $('paceNext').disabled = index === this.data.calls.length - 1;
  $('paceEarlier').disabled = !this.cue || this.offset <= call.limits[0];
  $('paceLater').disabled = !this.cue || this.offset >= call.limits[1];
  $('paceOffset').textContent = !this.offset ? 'Original timing' : Math.abs(this.offset) + ' m ' + (this.offset < 0 ? 'earlier' : 'later');
  $('paceReset').disabled = !edit;
  if (jump) this.jump(call.station_m + this.offset);
 }

 edit(cue, offset) {
  if (this.current().doc !== this.doc || this.current().loading || this.panel.hidden) return;
  const {station_m, expected} = this.call;
  const edits = (this.doc.pace_note_edits || []).filter(e => Math.fround(e.station_m) !== Math.fround(station_m));
  if (cue !== baseCue(expected) || offset) {
   if (edits.length >= 256) {
    this.select(this.index, false);
    $('paceStatus').textContent = 'This draft has 256 edited calls. Restore one to edit another.';
    return;
   }
   edits.push({station_m, expected, cue, ...(offset ? {offset_m:offset} : {})});
  }
  this.change(edits.sort((a,b) => a.station_m - b.station_m));
  this.jump(station_m + offset);
 }
}
