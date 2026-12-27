// Store indices in painting order. Placements are immutable after insertion.
// Undo, erase, draft loads and layer removal replace the array. Painting appends.
export class PlacementIndex {
 constructor(placements, extent) {
  this.placements = placements;
  this.extent = extent;
  this.bins = new Map();
  this.count = 0;
  this.margin = 0;
  this.extend();
 }
 extend() {
  for (; this.count < this.placements.length; this.count++) {
   const p = this.placements[this.count];
   const x = Math.floor(p.x / 32), y = Math.floor(p.y / 32);
   let column = this.bins.get(x);
   if (!column) this.bins.set(x, column = new Map());
   let bin = column.get(y);
   if (!bin) column.set(y, bin = []);
   bin.push(this.count);
   this.margin = Math.max(this.margin, this.extent(p));
  }
 }
 // A transform replaces exactly one immutable row with the same asset and ID.
 // Avoid rebuilding the entire spatial index on every rotation or nudge.
 transform(placements,i,previous=this.placements[i]) {
  const a=previous,b=placements[i];
  if(!a||!b||a.id!==b.id||a.asset!==b.asset||this.count!==placements.length)return false;
  const x=Math.floor(a.x/32),y=Math.floor(a.y/32);
  const u=Math.floor(b.x/32),v=Math.floor(b.y/32);
  if(x!==u||y!==v){
   const column=this.bins.get(x),bin=column.get(y);
   const pos=bin.indexOf(i);
   if(pos<0)return false;
   // Invalidate cached scenery groups even if two moves swap occupants
   // of a cell between redraws and its final count stays the same.
   if(bin.length===1)column.delete(y);
   else column.set(y,bin.filter(id=>id!==i));
   if(!column.size)this.bins.delete(x);
   if(!this.bins.has(u))this.bins.set(u,new Map());
   const target=this.bins.get(u);
   target.set(v,[...(target.get(v)||[]),i]);
   this.revision=(this.revision||0)+1;
  }
  this.margin=Math.max(this.margin,this.extent(b));
  this.placements=placements;
  return true;
 }
 query(x0, y0, x1, y1) {
  const result = [];
  for (let x = Math.floor(x0 / 32); x <= Math.floor(x1 / 32); x++) {
   const column = this.bins.get(x);
   if (!column) continue;
   for (let y = Math.floor(y0 / 32); y <= Math.floor(y1 / 32); y++) {
    const bin = column.get(y);
    if (!bin) continue;
    for (const i of bin) {
     const p = this.placements[i];
     if (p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1) result.push(i);
    }
   }
  }
  return result.sort((a, b) => a - b);
 }
}

// Map tiles share a world-aligned physical pixel grid. Adjacent tiles meet at
// integer device pixels, even at fractional Windows display scaling.
export class PlanTiles {
 constructor() { this.tiles = new Map(); }
 draw(ctx, view, state, render) {
  const {w, h, x, y, z, dpr, survey} = view;
  const key = [survey, z, dpr, state.base, state.edits, state.contour,
   state.highlightedAsset, state.doc.added, state.doc.added.length, state.removed,
   state.removed?.size, state.doc.road_texture_width_m, state.doc.pavement];
  if (!this.key || key.some((v, i) => v !== this.key[i])) {
   this.tiles.clear();
   this.key = key;
  }
  const size = Math.round(256 * dpr), scale = z * dpr;
  const left = Math.round(x * scale - w * dpr / 2), top = Math.round(y * scale - h * dpr / 2);
  const right = left + ctx.canvas.width, bottom = top + ctx.canvas.height;
  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  for (let ty = Math.floor(top / size); ty * size < bottom; ty++) {
   for (let tx = Math.floor(left / size); tx * size < right; tx++) {
    const id = tx + ',' + ty;
    let tile = this.tiles.get(id);
    if (tile) this.tiles.delete(id);
    else {
     tile = document.createElement('canvas');
     tile.width = tile.height = size;
     const painter = tile.getContext('2d', {alpha:false});
     painter.setTransform(dpr, 0, 0, dpr, 0, 0);
     render(painter, tx * size / scale, ty * size / scale, size / dpr);
    }
    this.tiles.set(id, tile);
    ctx.drawImage(tile, tx * size - left, ty * size - top);
   }
  }
  ctx.restore();
  // Keep at most 64 MiB of nearby tiles in addition to the visible viewport.
  const visible = (Math.ceil(ctx.canvas.width / size) + 1) * (Math.ceil(ctx.canvas.height / size) + 1);
  const limit = visible + Math.floor(64 * 1024 * 1024 / (4 * size * size));
  while (this.tiles.size > limit) this.tiles.delete(this.tiles.keys().next().value);
 }
}
