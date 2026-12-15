const batchSize=8000;
const yieldToEditor=()=>globalThis.scheduler?.yield?.()??new Promise(resolve=>setTimeout(resolve,0));

export async function draftUpdateBody({params,...envelope}){
 const {project,...draft}=params;
 const {added,removed,...settings}=project;
 await yieldToEditor();
 const parts=[
  JSON.stringify(envelope).slice(0,-1),',"params":',
  JSON.stringify(draft).slice(0,-1),',"project":',
  JSON.stringify(settings).slice(0,-1),
 ];
 // Encode each batch before collecting it so the final Blob does not encode the entire draft in one task.
 for(const [name,rows] of Object.entries({added,removed})){
  parts.push(',"'+name+'":[');
  for(let start=0;start<rows.length;start+=batchSize){
   if(start)parts.push(',');
   parts.push(new Blob([JSON.stringify(rows.slice(start,start+batchSize)).slice(1,-1)]));
   await yieldToEditor();
  }
  parts.push(']');
 }
 parts.push('}}}');
 return new Blob(parts,{type:'application/json'});
}
