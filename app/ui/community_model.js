import {defaults} from './community_defaults.js';

export const choices = {
 tools: ['normal','large'],
 assets: ['normal','large','compact'],
 contrast: ['normal','strong'],
 labels: ['normal','large'],
 zoom: ['normal','slow','fast']
};

export function wheelZoom(delta,pace){
 const step=pace==='slow'?.07:pace==='fast'?.27:.16;
 return Math.exp(-Math.sign(delta)*step);
}

export function settings(input, partial=false) {
 if(!input || typeof input!=='object' || Array.isArray(input) ||
    Object.keys(input).some(k=>!Object.hasOwn(choices,k))) throw Error('Unknown control.');
 const result={};
 for(const [key,values] of Object.entries(choices)){
  if(partial && !Object.hasOwn(input,key)) continue;
  if(!values.includes(input[key])) throw Error('Unsupported setting.');
  result[key]=input[key];
 }
 if(!Object.keys(result).length) throw Error('No supported change.');
 return result;
}

export function describe(input){
 return Object.entries(settings(input)).filter(([k,v])=>v!==defaults[k])
  .map(([k,v])=>k+' · '+v).join(', ');
}

// Only exact UI options reach the editor or the publisher. Never parse CSS or code.
export function localIdea(text){
 const change={};
 for(const clause of text.toLowerCase().split(/[,.;]|\band\b/)){
  const reset=/normal|default|reset|restore/.test(clause);
  const bigger=/bigger|big|larg|bolder|tall|huge|easier|readable/.test(clause);
  if(/tool|brush|button/.test(clause) && (reset||bigger)) change.tools=reset?'normal':'large';
  if(/asset|thumbnail|tile|card/.test(clause)){
   if(reset) change.assets='normal';
   else if(/compact|small|more|dense/.test(clause)) change.assets='compact';
   else if(bigger) change.assets='large';
  }
  if(/contrast|highlight/.test(clause)) change.contrast=reset?'normal':'strong';
  if(/zoom|wheel/.test(clause)){
   if(reset) change.zoom='normal';
   else if(/slow|fine|gentle|less|too fast|precise/.test(clause)) change.zoom='slow';
   else if(/fast|quick|more/.test(clause)) change.zoom='fast';
  }
  if(/label|font|text/.test(clause) && (reset||bigger)) change.labels=reset?'normal':'large';
 }
 return change;
}

export const objects={
 tree:'/Game/Foliage/Trees/Olivetree/SM_Olivetree01',
 stones:'/Game/Props/Rocks/SM_Rocks14'
};

export function readPin(value){
 const match=typeof value==='string' && /^EH1 (0|[1-9]\d{0,3}) (L|R) (tree|stones|finish|spectators|turn)$/.exec(value.trim());
 if(!match || +match[1]>6200) throw Error('Use an El Habal pin such as EH1 3042 R tree.');
 const [,metres,side,kind]=match;
 return {metres:+metres,side,kind,station:40+Number(metres),asset:objects[kind]};
}

export function locate(pin,survey){
 const stage=survey?.stage;
 if(stage?.showcase!=='hafren' || stage.official!==false || stage.length<6240 ||
    stage.source?.showcase_edition!=='ab4cd6bf379fc13922f79e3b249a43de7764f92772618b1a7293d382fb651ee8')
  throw Error('Open an editable copy of the 6.20 km El Habal showcase first.');
 const s=pin.station, [x,y,,width]=survey.at(s), a=survey.at(s-1), b=survey.at(s+1);
 const dx=b[0]-a[0],dy=b[1]-a[1],norm=Math.hypot(dx,dy);
 if(!norm) throw Error('No road direction at this pin.');
 const distance=(width/2+8)*(pin.side==='R'?1:-1);
 return {x:x-dy*distance/norm,y:y+dx*distance/norm};
}
