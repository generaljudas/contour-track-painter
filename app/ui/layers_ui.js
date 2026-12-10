const byId = id => document.getElementById(id);

function inventory(placements, assets) {
  const counts = new Map();
  for (const {asset} of placements) counts.set(asset, (counts.get(asset) ?? 0) + 1);
  return [...counts].map(([path, count]) => {
    const asset = assets.get(path);
    const source = asset?.source ?? path.split('/').at(-1);
    return {path, count, asset, source, name: asset?.name ?? source};
  }).sort((a, b) => a.name.localeCompare(b.name) || a.path.localeCompare(b.path));
}

export class LayersUI {
  constructor({current, onTabChange, select, remove, note}) {
    Object.assign(this, {current, onTabChange, select, remove, note});
    this.active = false;
    this.buttons = new Map();
    this.libraryTab = byId('assetLibraryTab');
    this.layersTab = byId('paintLayersTab');
    this.list = byId('paintLayersList');
    this.copyButton = byId('copyPaintLayers');
    this.removeButton = byId('removePaintLayer');
    this.libraryTab.onclick = () => this.show(false);
    this.layersTab.onclick = () => this.show(true);
    this.copyButton.onclick = () => this.copy();
    this.removeButton.onclick = () => this.remove(this.current().chosen);
  }

  show(active) {
    this.active = active;
    this.libraryTab.setAttribute('aria-pressed', String(!active));
    this.layersTab.setAttribute('aria-pressed', String(active));
    byId('assetLibraryPanel').hidden = active;
    byId('paintLayersPanel').hidden = !active;
    this.onTabChange();
    this.refresh();
  }

  refresh() {
    if (!this.active) return;
    const {placements = [], assets} = this.current();
    const rows = inventory(placements, assets);
    const focusedPath = document.activeElement?.dataset.layerPath;
    const fragment = document.createDocumentFragment();
    this.buttons.clear();
    for (const row of rows) {
      const li = document.createElement('li');
      const button = document.createElement('button');
      const name = document.createElement('strong');
      const count = document.createElement('span');
      const source = document.createElement('small');
      button.type = 'button';
      button.className = 'paint-layer-row';
      button.dataset.layerPath = row.path;
      button.title = row.path;
      button.disabled = !row.asset;
      button.onclick = () => this.select(row.asset);
      name.textContent = row.name;
      count.textContent = row.count.toLocaleString();
      source.textContent = row.source;
      button.append(name, count, source);
      li.append(button);
      fragment.append(li);
      this.buttons.set(row.path, button);
    }
    this.list.replaceChildren(fragment);
    const empty = rows.length === 0;
    byId('paintLayersEmpty').hidden = !empty;
    byId('paintLayersCount').textContent =
      `${rows.length.toLocaleString()} ${rows.length === 1 ? 'asset' : 'assets'} · ${placements.length.toLocaleString()} painted`;
    this.copyButton.disabled = empty;
    this.syncSelection();
    if (focusedPath) (this.buttons.get(focusedPath) ?? this.layersTab).focus({preventScroll: true});
  }

  syncSelection() {
    if (!this.active) return;
    const {chosen, assets} = this.current();
    for (const [path, button] of this.buttons) {
      button.setAttribute('aria-pressed', String(path === chosen));
    }
    const selected = this.buttons.has(chosen);
    this.removeButton.disabled = !selected;
    this.removeButton.title = selected ? 'Remove all painted placements of '+assets.get(chosen).name : 'Select a painted asset first';
  }

  async copy() {
    const {placements = [], assets} = this.current();
    const rows = inventory(placements, assets);
    if (!rows.length) return;
    const lines = rows.map(({name, count, path}) => [name, count, path].join('\t'));
    const text = ['Asset\tPlacements\tAsset path', ...lines].join('\r\n');
    try {
      await navigator.clipboard.writeText(text);
      this.note('Asset list copied.');
    } catch {
      const dialog = byId('paintLayersCopyDialog');
      const field = byId('paintLayersCopyText');
      field.value = text;
      if (!dialog.open) dialog.showModal();
      field.focus();
      field.select();
    }
  }
}
