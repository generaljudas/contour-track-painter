// Keep the installed catalog immutable. The cache follows the catalog's lifetime.
const indexes=new WeakMap();
const fold=value=>value.normalize('NFKD').replace(/\p{M}/gu,'').toLowerCase();
const compact=value=>fold(value).replace(/[\s_-]/g,'');
const readable=value=>value.replace(/_/g,' ').replace(/([a-z0-9])([A-Z])/g,'$1 $2').trim();

function describe(asset){
 const {path,name,group=''}=asset;
 const parts=path.split('/').filter(Boolean);
 const source=parts.pop()||'';
 if(parts[0]==='Game')parts.shift();
 const [root,home,model]=parts;
 const family=({Foliage:'foliage',Environments:'environment',Props:'props',Vehicles:'vehicle',
  VehiclesShared:'vehicle',Data:['Crowd','Marshals'].includes(home)?'crowd':'other'})[root]||'other';
 const mesh=!/^(MI|M)_/.test(source);
 const location=(root==='Vehicles'||home===group)?model:home||root;
 const caption=[mesh?group:'Material',location&&location!==group&&readable(location)].filter(Boolean).join(' · ');
 return {asset,family,caption,parts,source,mesh,
  label:compact(name),id:compact(source),path:fold(path),raw:fold(name)};
}

// Prefer a short, distinct folder. The full path also handles duplicate source IDs.
function distinguish(set){
 if(set.length<2)return;
 const depth=Math.max(...set.map(row=>row.parts.length));
 for(let i=0;i<=depth;i++){
  const aliases=set.map(row=>i===depth?row.source:row.parts[i]&&readable(row.parts[i]));
  if(aliases.every(Boolean)&&new Set(aliases).size===set.length){
   set.forEach((row,j)=>{row.caption+=' · '+aliases[j]});
   return;
  }
 }
 for(const row of set)row.caption+=' · '+row.asset.path;
}

export function assetIndex(catalog){
 if(indexes.has(catalog))return indexes.get(catalog);
 const rows=[],captions=new Map();
 for(const asset of catalog.values()){
  if(asset.available===false)continue;
  const row=describe(asset);
  const key=asset.name+'\n'+row.caption;
  if(!captions.has(key))captions.set(key,[]);
  captions.get(key).push(row);rows.push(row);
 }
 for(const set of captions.values())distinguish(set);
 for(const row of rows){
  row.words=compact([row.asset.path,row.caption,row.mesh?'mesh':'material'].join('|'));
  delete row.parts;
 }
 indexes.set(catalog,rows);
 return rows;
}

export function findAssets(rows,text,origin='',accept=()=>true){
 const query=fold(text.trim()),joined=compact(query);
 const terms=query.split(/\s+/).map(raw=>({raw,key:compact(raw)}));
 const matches=[];
 for(const row of rows){
  if((origin&&origin!==row.family)||!accept(row.asset))continue;
  if(!query){matches.push({row,score:0});continue}
  let score=0;
  for(const {raw,key} of terms){
   if(key&&(row.label.includes(key)||row.id.includes(key)))continue;
   if((key&&row.words.includes(key))||row.path.includes(raw)||row.raw.includes(raw)){score++;continue}
   score=-1;break;
  }
  if(score<0)continue;
  if(row.path===query||row.id===joined||row.label===joined)score=-1;
  matches.push({row,score});
 }
 // Stable ties retain the local kit and catalog order.
 if(query)matches.sort((a,b)=>a.score-b.score);
 return matches.map(match=>match.row);
}

// On compact cards reserve space for the trailing model or variant number.
export function cardParts(name){
 const tail=/\s+([^\s]{1,7})$/.exec(name);
 return tail&&/\d|^[A-Z]$/.test(tail[1])?[name.slice(0,tail.index),tail[1]]:[name,''];
}

const layoutKey='contour.assetLayout.v1';
export function bindAssetLayout(list,button){
 function layout(detail){
  list.classList.toggle('asset-details',detail);
  button.textContent=detail?'Grid':'List';
  button.title=detail?'Show thumbnail grid':'Show full names and folders';
  button.setAttribute('aria-label',button.title);
 }
 let saved;
 try{saved=localStorage.getItem(layoutKey)}catch{}
 layout(saved==='list');
 button.onclick=()=>{
  const top=list.getBoundingClientRect().top;
  const first=[...list.querySelectorAll('.card')].find(card=>card.getBoundingClientRect().bottom>top+8);
  const detail=!list.classList.contains('asset-details');
  layout(detail);
  first?.scrollIntoView({block:'start'});
  try{localStorage.setItem(layoutKey,detail?'list':'grid')}catch{}
 };
}

export function markFavourite(button,pinned){
 button.dataset.pinned=String(pinned);
 button.setAttribute('aria-description',(pinned?'Favourite. ':'')+'Space to preview. Shift+Enter to '+(pinned?'unstar.':'star.'));
}

export function cardContent(button,row,pinned,art,fine){
 const {asset,caption}=row,document=button.ownerDocument;
 const [name,tail]=cardParts(asset.name);
 const label=asset.name+' · '+caption+(fine?' · Fine detail':'');
 button.title=label+'\n'+asset.path+'\nSpace or right-click to preview · Shift+Enter to star';
 button.setAttribute('aria-label',label);
 button.setAttribute('aria-keyshortcuts','Space Shift+Enter');
 markFavourite(button,pinned);
 const title=document.createElement('strong'),start=document.createElement('span');
 start.textContent=name;
 title.append(start);
 if(tail){
  const code=document.createElement('span');
  code.className='variant';code.textContent=' '+tail;title.append(code);
 }
 const hint=document.createElement('span');
 hint.className='asset-caption';hint.textContent=caption;
 button.append(art,title,hint);
 if(fine){
  const tag=document.createElement('span');tag.className='detail-badge';tag.textContent='Fine detail';button.append(tag);
 }
}
