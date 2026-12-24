// Run with Node from a source checkout. No survey coordinates go into the page.
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');
const {gunzipSync}=require('node:zlib');
const measure=require('./measure.js');
const dir=path.join(__dirname,'../../app/sample-data/showcases');
const roads=['hafren','north-wales'].map(key=>{
  const {survey}=require(path.join(dir,'catalog.json')).find(entry=>entry.id===key);
  const bytes=fs.readFileSync(path.join(dir,survey.file));
  if (createHash('sha256').update(bytes).digest('hex')!==survey.sha256) throw Error(key);
  return JSON.parse(gunzipSync(bytes)).road.centre;
});
const data='// Welsh Government LiDAR and © OpenStreetMap contributors. See README.md.\n'+
  'const Wales = '+JSON.stringify(measure(roads),null,2)+';\n'+
  "if (typeof module!=='undefined') module.exports=Wales;\n";
if (process.argv.includes('--write')) fs.writeFileSync(path.join(__dirname,'wales.js'),data);
else require('node:assert/strict').deepEqual(measure(roads),require('./wales.js'));
