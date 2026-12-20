// Run only on the sponsor's Windows PC. Expose just the helper, never the editor.
import {spawn} from 'node:child_process';
import {existsSync,mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {DatabaseSync} from 'node:sqlite';
import {pilot} from './server.mjs';

const tunnel=process.argv[2]==='--public';
if(!tunnel&&process.argv[2]!=='--local')throw Error('Choose --local or --public.');
const config={
 HELPER_ACCESS:'sponsored',HELPER_EDITOR:'enabled',HELPER_CODE:'enabled',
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
const count=db.prepare("SELECT coalesce(sum(CASE action WHEN 'screen' THEN 1 WHEN 'plan' THEN 5 WHEN 'code' THEN CASE WHEN fingerprint='editor' THEN 45 ELSE 15 END WHEN 'idea' THEN 2 ELSE 0 END),0) AS used FROM usage");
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
 const domain=readFileSync(join(home,'domain.txt'),'utf8').trim();
 if(!/^[a-z0-9][a-z0-9-]{0,62}\.ngrok-free\.(app|dev)$/.test(domain))throw Error('Check the public domain in domain.txt.');
 const key=join(home,'wizard_ed25519');
 if(!existsSync(key))throw Error('Set up the dedicated tunnel key before public hosting.');
 // Windows OpenSSH also requires ProgramData, even with -F none.
 const env={SystemRoot:process.env.SystemRoot,USERPROFILE:process.env.USERPROFILE,ProgramData:process.env.ProgramData};
 // Verify the US endpoint against the published ngrok RSA fingerprint.
 // https://ngrok.com/docs/gateway/agent/ssh-reverse-tunnel-agent
 // SHA256:WuVeeGNOGVrcMe/GcdsTUB135MFCe1/aaVYXrpCxSEM
 const record='connect.us.ngrok-agent.com ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQDbjGdaiFPk2k+akAjj7DJK8gGTzxAvFTNrDBWsbHMVMWdLZO9dWNhi97Akhem4rA4y6trqxiOM7aIFibqyCyQ1CpLQBqKOeUIy842RjIIjGcB+htnHtp5z0rPCHp6/Rw7udWu8R8yx4NjDBsNNeCIfGP9Y1Pm4g9eCi+ikqliQqq8oVwKcis65EBMHEWRZLqewkGpA1l0cS0GOVMEzxaapKJeJut2iOZwJSvakn53cl3QeNvc7HjVVhGClXcU/outfL+qFEp7veLAQzsPYoUL5G0RnjscYBW2wWctIu/ETuaLHJKvSO72fR8WEwbS+ml8/HljY0N1voA4HjFCjb+OD';
 writeFileSync(join(home,'wizard_known_hosts'),record+'\n');
 console.log('Connecting the public HTTPS tunnel. Check the address below.');
 const child=spawn(join(tools,'ssh.exe'),[
  '-F','none','-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','ExitOnForwardFailure=yes',
  '-o','ServerAliveInterval=30','-o','ServerAliveCountMax=3','-o','ConnectTimeout=15',
  '-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=wizard_known_hosts','-o','HostKeyAlgorithms=rsa-sha2-512,rsa-sha2-256',
  '-o','GlobalKnownHostsFile=none','-i',key,'-R',domain+':443:127.0.0.1:4181','v2@'+host,'http'
 ],{cwd:home,env,stdio:['ignore','inherit','inherit'],windowsHide:true});
 child.on('exit',()=>{console.error('Tunnel closed. The public Wizard has stopped.');process.exit(1)});
 process.on('exit',()=>{if(child.exitCode===null)child.kill()});
 process.on('SIGINT',()=>process.exit(0));
});
