// Run only on the sponsor's Windows PC. Expose just the helper, never the editor.
import {createHash} from 'node:crypto';
import {execFileSync,spawn} from 'node:child_process';
import {existsSync,mkdirSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {DatabaseSync} from 'node:sqlite';
import {pilot} from './server.mjs';

const tunnel=process.argv[2]==='--public';
if(!tunnel&&process.argv[2]!=='--local')throw Error('Choose --local or --public.');
const config={
 HELPER_ACCESS:'sponsored',HELPER_CODE:'enabled',
 HELPER_TRUST_PROXY:tunnel?'ngrok':'',
 HELPER_BUDGET_CENTS:process.env.HELPER_BUDGET_CENTS,
 OPENAI_API_KEY:process.env.OPENAI_API_KEY
};
delete process.env.OPENAI_API_KEY;
if(!config.OPENAI_API_KEY||!(Number(config.HELPER_BUDGET_CENTS)>0))throw Error('Set an API key and positive budget.');
const here=fileURLToPath(new URL('../.local/helper/',import.meta.url));
mkdirSync(here,{recursive:true});
const db=new DatabaseSync(join(here,'pilot.sqlite'));
const server=pilot(config,db);
const count=db.prepare("SELECT coalesce(sum(CASE action WHEN 'screen' THEN 1 WHEN 'code' THEN 15 WHEN 'idea' THEN 2 ELSE 0 END),0) AS used FROM usage");
console.log('Reserved budget units: '+count.get().used+' of '+config.HELPER_BUDGET_CENTS+' cents. Ledger persists across restarts.');
if(count.get().used>=Number(config.HELPER_BUDGET_CENTS))throw Error('Shared allowance exhausted.');
server.requestTimeout=15000;
server.headersTimeout=10000;
server.on('error',()=>{console.error('Cannot start Wizard. Check for another running instance.');process.exit(1)});
server.listen(4181,'127.0.0.1',()=>{
 console.log('Contour Wizard listening on this PC only. Press Ctrl+C to stop.');
 if(!tunnel)return;
 const host='connect.us.ngrok-agent.com';
 const tools=join(process.env.SystemRoot,'System32','OpenSSH');
 const home=join(process.env.LOCALAPPDATA,'ContourWizardHost');
 const key=join(home,'wizard_ed25519');
 if(!existsSync(key))throw Error('Set up the dedicated tunnel key before public hosting.');
 const env={SystemRoot:process.env.SystemRoot,USERPROFILE:process.env.USERPROFILE};
 // Verify the US endpoint against the published ngrok RSA fingerprint.
 // https://ngrok.com/docs/gateway/agent/ssh-reverse-tunnel-agent
 const records=execFileSync(join(tools,'ssh-keyscan.exe'),['-T','10','-t','rsa',host],
  {env,windowsHide:true,timeout:25000,encoding:'utf8',stdio:['ignore','pipe','ignore']});
 const record=records.split(/\r?\n/).find(line=>{
  if(!line.startsWith(host+' ssh-rsa '))return false;
  const bytes=Buffer.from(line.split(' ')[2],'base64');
  return createHash('sha256').update(bytes).digest('base64')==='WuVeeGNOGVrcMe/GcdsTUB135MFCe1/aaVYXrpCxSEM=';
 });
 if(!record)throw Error('Tunnel identity check failed. Check the published US fingerprint.');
 writeFileSync(join(home,'wizard_known_hosts'),record+'\n');
 console.log('Connecting the public HTTPS tunnel. Check the address below.');
 const child=spawn(join(tools,'ssh.exe'),[
  '-F','none','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','ExitOnForwardFailure=yes',
  '-o','ServerAliveInterval=30','-o','ServerAliveCountMax=3','-o','ConnectTimeout=15',
  '-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=wizard_known_hosts',
  '-o','GlobalKnownHostsFile=none','-i',key,'-R','443:127.0.0.1:4181','v2@'+host,'http'
 ],{cwd:home,env,stdio:['ignore','inherit','inherit'],windowsHide:true});
 child.on('exit',()=>{console.error('Tunnel closed. The public Wizard has stopped.');process.exit(1)});
 process.on('exit',()=>{if(child.exitCode===null)child.kill()});
 process.on('SIGINT',()=>process.exit(0));
});
