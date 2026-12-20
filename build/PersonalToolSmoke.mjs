import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {Survey} from '../app/ui/map.js';
import {sample} from '../app/ui/feature_contract.js';
import {applyEdit,previewEdit} from '../app/ui/wizard_paint.js';
import {gallery} from '../helper/features.mjs';
import {execute} from '../helper/runtime/engine.mjs';

const read=name=>readFileSync(join(process.argv[2],name));
const stage=JSON.parse(read('survey.json')),data=read('ground.bin');
const survey=new Survey(stage,data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength));
const event={id:'preview',value:null},station=350;
const road=sample(survey);
const ctx={survey,station,doc:{},asset:{path:'/Fixture/Tree',group:'Trees'},serial:1,rows:[],count:0,
 canPlace:(_,x,y)=>survey.clearance(x,y)>2.5&&survey.height(x,y)!==null,occupied:()=>false};
const tool=gallery().find(t=>t.title==='Roadside Rows');
const result=await execute(tool,{road,event,station,length:stage.length,objects:[],painted:0,state:{spacing:17}});
const plan=previewEdit(ctx,result.edit,event);
process.stdout.write(JSON.stringify(applyEdit(plan,ctx)));
