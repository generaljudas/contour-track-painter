// Freeze public Git blobs, never the operator's working directory or ignored files.
import {execFileSync} from 'node:child_process';
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';

const cwd=fileURLToPath(new URL('../',import.meta.url));
const git=(args,input)=>execFileSync('git',args,{cwd,input,maxBuffer:64*1024*1024});
const revision=git(['rev-parse','HEAD']).toString().trim();
const entries=git(['ls-tree','-rz',revision]).toString().split('\0')
 .map(row=>row.match(/^100(?:644|755) blob ([a-f0-9]{40})\t(.+)$/))
 .filter(m=>m&&/\.(?:md|py|js|mjs|cjs|html|css|cs|ps1|cmd|json|txt|toml|ya?ml|svg)$/i.test(m[2]));
const blobs=git(['cat-file','--batch'],entries.map(m=>m[1]+'\n').join(''));
let pos=0;
const files=entries.map(([,id,path])=>{
 const end=blobs.indexOf(10,pos);
 const [hash,kind,size]=blobs.toString('ascii',pos,end).split(' ');
 if(hash!==id||kind!=='blob')throw Error('Missing source '+path);
 pos=end+1+Number(size)+1;
 return [path,blobs.toString('utf8',end+1,pos-1).replaceAll('\r\n','\n')];
});
writeFileSync(process.argv[2]||new URL('./public-source.json',import.meta.url),JSON.stringify({revision,files}));
console.log('Indexed',files.length,'public source and documentation files from',revision);
