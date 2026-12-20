// Local operator only. The public service never receives a GitHub token.
// Publishing creates a real same-repository branch. Inspect the complete diff
// for unsafe behavior, accidental private data and CI implications first.
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {sources,checkSyntax,requestText} from './editor.mjs';
import {repo} from './providers.mjs';
import {applyEdits,fingerprint,normalized} from '../app/ui/editor_patch.js';
import {benefits} from '../app/ui/wizard_brief.js';

export async function publishEditor(row,token,fetcher=fetch){
 const legacy=row.request_text==null;
 const valid=legacy?Object.hasOwn(benefits,row.benefit):requestText(row.request_text)&&row.benefit==null;
 if(!token||row.pr||!/^[a-f0-9-]{36}$/.test(row.id)||!valid)throw Error('Invalid proposal or publisher.');
 const version=JSON.parse(row.version),base=sources();
 if(await fingerprint(version)!==row.digest||await fingerprint(base)!==version.base)throw Error('Source changed. Review against the correct host version.');
 const changed=applyEdits(base,version.edits);
 checkSyntax(changed);
 async function api(path,body){
  const response=await fetcher('https://api.github.com/repos/'+repo+path,{
   method:body?'POST':'GET',headers:{Authorization:'Bearer '+token,'User-Agent':'Contour-Editor-Review','Content-Type':'application/json'},
   redirect:'error',signal:AbortSignal.timeout(20000),body:body?JSON.stringify(body):undefined
  });
  if(!response.ok)throw Error('Check the public repository before retrying. GitHub returned '+response.status);
  return response.json();
 }
 const main=await api('/commits/main');
 for(const [name,text] of Object.entries(base)){
  const original=await api('/contents/app/ui/'+name+'?ref='+main.sha);
  if(normalized(Buffer.from(original.content,'base64').toString('utf8'))!==text)
   throw Error('The editor changed on main. Review this proposal manually.');
 }
 const branch='feature/editor-'+row.id;
 // Free-form requests are private to the host. Only reviewed editor changes go to GitHub.
 const message='Contour Wizard · '+(legacy?benefits[row.benefit]:'Editor improvement');
 const tree=await api('/git/trees',{base_tree:main.commit.tree.sha,tree:Object.entries(changed).map(([name,content])=>({
  path:'app/ui/'+name,mode:'100644',type:'blob',content
 }))});
 const commit=await api('/git/commits',{message,tree:tree.sha,parents:[main.sha]});
 await api('/git/refs',{ref:'refs/heads/'+branch,sha:commit.sha});
 const pr=await api('/pulls',{head:branch,base:'main',draft:true,title:message,
  body:'A creator reports testing this version on the practice road. Generated editor source needs independent review before merging. Check the diff, real editor workflows, manual saving, recovery and automated tests. No game or driving acceptance implied.\n\nVersion '+row.digest});
 if(!Number.isSafeInteger(pr.number))throw Error('Check GitHub for the draft.');
 return pr.number;
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [command,id,digest]=process.argv.slice(2);
 const db=new DatabaseSync(fileURLToPath(new URL('../.local/helper/pilot.sqlite',import.meta.url)));
 try{
  if(command==='list'){
  const upgraded=db.prepare('PRAGMA table_info(editor_inbox)').all().some(column=>column.name==='request_text');
  const column=upgraded?'request_text':'NULL';
  console.table(db.prepare('SELECT id,created,benefit,pr,'+column+' AS message FROM editor_inbox ORDER BY created DESC').all()
   .map(({id,created,benefit,pr,message})=>({id,created,request:requestText(message)?.slice(0,80)||benefits[benefit],pr})));
 }
  else{
   const row=db.prepare('SELECT * FROM editor_inbox WHERE id=?').get(id||'');
   if(!row)throw Error('Unknown proposal.');
   if(command==='inspect'){
    console.log(JSON.stringify({request:row.request_text??benefits[row.benefit],digest:row.digest,...JSON.parse(row.version)},null,2));
   }else if(command==='publish'&&digest===row.digest){
    const number=await publishEditor(row,process.env.HELPER_GITHUB_TOKEN);
    db.prepare('UPDATE editor_inbox SET pr=? WHERE id=?').run(number,id);
    console.log('https://github.com/'+repo+'/pull/'+number);
   }else throw Error('Use list, inspect ID or publish ID REVIEWED_DIGEST.');
  }
 }finally{db.close()}
}
