// The host, the original desktop and the owner review tool must agree on the
// exact same UTF-8 sources. No path or code is supplied by a proposal client.
export const files=['index.html','style.css','app.js','map.js','navigation.js','shortcuts.js','layers_ui.js','road_editor.js','workflow_ui.js'];
export const normalized=text=>text.replace(/\r\n?/g,'\n');
export async function fingerprint(value){
 const bytes=new TextEncoder().encode(JSON.stringify(value));
 const digest=await crypto.subtle.digest('SHA-256',bytes);
 return Array.from(new Uint8Array(digest),v=>v.toString(16).padStart(2,'0')).join('');
}
export function applyEdits(base,edits){
 if(!Array.isArray(edits)||!edits.length||edits.length>60||
    new TextEncoder().encode(JSON.stringify(edits)).length>45000)throw Error('Shorten the change or start a new version.');
 const result={...base};
 for(const edit of edits){
  const {file,find,replace}=edit;
  if(!files.includes(file)||typeof find!=='string'||!find.trim()||typeof replace!=='string'||
     find===replace||Object.keys(edit).length!==3||/[\r\0\u202a-\u202e\u2066-\u2069]/.test(find+replace))
   throw Error('Invalid editor change.');
  const text=result[file],at=text.indexOf(find);
  if(at<0||text.indexOf(find,at+1)>=0)throw Error('Could not locate that change exactly. Try a more specific request.');
  result[file]=text.slice(0,at)+replace+text.slice(at+find.length);
 }
 const changed=Object.fromEntries(files.filter(name=>result[name]!==base[name]).map(name=>[name,result[name]]));
 if(!Object.keys(changed).length||!result['index.html'].includes('<script src="/app.js" type="module"></script>'))
  throw Error('Missing editor or unchanged version.');
 return changed;
}
