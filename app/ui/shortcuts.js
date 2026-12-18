// Use the physical number row even on layouts with symbols above WASD.
export function toolKey(event){
 if(event.isComposing||event.ctrlKey||event.altKey||event.metaKey||event.shiftKey)return '';
 return /^Digit[1-4]$/.test(event.code)?event.code.slice(-1):event.key.toLowerCase();
}

const common={'1':'paint','2':'dropper','3':'erase','4':'pan',b:'paint',i:'dropper',h:'pan'};
const plan={e:'erase'};
const driver={v:'select',c:'stamp',p:'stamp',x:'erase'};

export function paintingTool(event,live){
 const key=toolKey(event);
 return common[key]??(live?driver:plan)[key];
}

export function brushWheel(event,tool){
 if(event.shiftKey||event.metaKey||!event.deltaY||!(event.ctrlKey||event.altKey))return;
 if(tool!=='paint'&&tool!=='erase')return;
 if(event.ctrlKey)return 'radius';
 if(tool==='paint')return 'density';
}
