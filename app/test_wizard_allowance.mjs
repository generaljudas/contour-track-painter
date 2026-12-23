import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {guardrails} from '../helper/guardrails.mjs';
import {spent} from '../helper/reasoning.mjs';

const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE usage(member,action,at,fingerprint)');
let now=Date.now();
const guard=guardrails({},db,{},()=>true,()=>now);
for(let i=0;i<510;i++){
 for(const chat of [true,false]){
  assert.equal(guard.begin('creator','127.0.0.1',chat),null);
  guard.end('creator');
 }
 db.prepare("INSERT INTO usage VALUES ('creator','code',?,NULL)").run(now);
 now+=61000;
}
assert.equal(spent(db),510*15);
for(let i=0;i<4;i++){
 assert.equal(guard.begin('creator','127.0.0.1'),null);
 guard.end('creator');
}
assert.equal(guard.begin('creator','127.0.0.1').status,429);
db.close();
console.log('Repeated Wizard planning and generation retain burst protection and shared accounting.');
