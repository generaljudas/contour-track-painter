import assert from 'node:assert/strict';
import {assetIndex,findAssets,cardParts} from './ui/asset_finder.js';
import {filtersLabel} from './ui/workbench.js';

const items=[
 ['Ridge farm 01','/Game/Props/ValleyBuildings/Lime/SM_RidgeFarm01','Structures'],
 ['Ridge farm 01','/Game/Props/ValleyBuildings/Brick/SM_RidgeFarm01','Structures'],
 ['Ridge farm 01','/Game/Props/ValleyBuildings/Lime/MI_RidgeFarm01','Terrain'],
 ['Ridge farm 01','/Game/Props/ValleyBuildings/Lime/M_RidgeFarm01','Terrain'],
 ['Ridge farm 01','/Game/Props/ValleyBuildings/Stucco/SM_RidgeFarm01','Structures',false],
 ['High meadow','/Game/Foliage/GroundCover/TrialA/Fern_01','Grass'],
 ['Wheels','/Game/VehiclesShared/Set/SM_Wheels','Props'],
 ['Mûrier','/Game/Foliage/Trees/Mulberry/SM_Mulberry','Trees'],
 ['01','/Game/Props/RidgeFarm01/SM_01','Props']
].map(([name,path,group,available])=>({name,path,group,available}));
const rows=assetIndex(items);
assert.equal(assetIndex(items),rows);
assert.notEqual(assetIndex([...items]),rows);
assert.equal(rows.length,8);
assert.equal(new Set(rows.map(r=>r.asset.name+' '+r.caption)).size,8);
assert.equal(items[0].caption,undefined);
const query=(text,origin,accept)=>findAssets(rows,text,origin,accept).map(r=>items.indexOf(r.asset));
assert.deepEqual(query('Ridge Farm 01'),[0,1,2,3,8]);
assert.deepEqual(query('01    Valley   RIDGE   brick'),[1]);
assert.deepEqual(query('01  farm  material  lime'),[2,3]);
assert.deepEqual(query('sm_ridgefarm01'),[0,1]);
assert.deepEqual(query(items[1].path),[1]);
assert.deepEqual(query('ridge','props',a=>a.group==='Terrain'),[2,3]);
assert.deepEqual(query('farm','vehicle'),[]);
assert.deepEqual(query('wheels','vehicle'),[6]);
assert.deepEqual(query('mesh trial-a','foliage'),[5]);
assert.deepEqual(query('murier'),[7]);
assert.deepEqual(query('/Game/Foliage/'),[5,7]);
assert.deepEqual(query(''),[0,1,2,3,5,6,7,8]);
assert.deepEqual(query('stucco'),[]);
assert.deepEqual(query('01').slice(0,1),[8]);
assert.deepEqual(query('*[]'),[]);
assert.deepEqual(cardParts('Hill North Gravel Bank 0203'),['Hill North Gravel Bank','0203']);
assert.deepEqual(cardParts('Small cabin B'),['Small cabin','B']);
assert.deepEqual(cardParts('Holly bush'),['Holly bush','']);
assert.deepEqual(cardParts('01'),['01','']);
assert.deepEqual(filtersLabel('tested','details','Foliage'),{label:'Filters · 3',description:'Foliage · Tested · Fine only'});
console.log('Asset folder and multi-word search, variant names and duplicate sources passed.');
