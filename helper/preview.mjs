// Start only on a trusted personal machine. This adapter never binds the
// sponsor's CLI to the shared service or enables real publication.
import {createServer} from 'node:http';
import {randomBytes,createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {pilot} from './server.mjs';
import {localCodex,localScope} from './local-codex.mjs';

const port=Number(process.env.CONTOUR_PREVIEW_PORT||4185);
if(!Number.isInteger(port)||port<1024||port>65535)throw Error('Invalid preview port.');
const origin='http://127.0.0.1:'+port;
const token=randomBytes(32).toString('hex');
const html=readFileSync(new URL('../.local/Wizard.html',import.meta.url),'utf8').replace("location.origin==='http://127.0.0.1:4185'","location.origin==='"+origin+"'");
const host=pilot({
 HELPER_INVITES:createHash('sha256').update(token).digest('hex'),
 HELPER_CODE:'enabled',HELPER_BUDGET_CENTS:'300',HELPER_PUBLISH:'drafts',HELPER_GITHUB_TOKEN:'rehearsal'
},new DatabaseSync(':memory:'),{
 generate:localCodex,classify:localScope,publish:async()=>null,publishFeature:async()=>null
});
const server=createServer((req,res)=>{
 const deny=()=>{res.writeHead(403);res.end()};
 if(req.headers.host!=='127.0.0.1:'+port||req.headers.forwarded||req.headers['x-forwarded-for'])return deny();
 if(req.url==='/'&&req.method==='GET'){
  res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
   'Content-Security-Policy':"frame-ancestors 'none'; base-uri 'none'; connect-src 'self'; object-src 'none'; form-action 'none'",
   'X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'});
  return res.end(html);
 }
 if(req.method!=='POST'||req.url!=='/api/helper'||req.headers.origin!==origin||
   req.headers['sec-fetch-site']!=='same-origin'||req.headers['x-contour-preview']!=='1')return deny();
 req.headers.authorization='Bearer '+token;
 host.emit('request',req,res);
});
server.listen(port,'127.0.0.1',()=>console.log('Personal wizard rehearsal at '+origin));
