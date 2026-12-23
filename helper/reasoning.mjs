// The response schema stays identical when a more capable model takes over.
// Values are cents per million tokens. Reserve before I/O, then reconcile
// against reported usage. Keep the full reservation on an unknown outcome.
export const models={
 sol:{id:'gpt-6.2-sol',effort:'medium',input:200,output:1000},
 astra:{id:'gpt-6.3-astra',effort:'high',input:800,output:4000}
};
export class AllowanceError extends Error{
 constructor(){super('The sponsor’s remaining shared budget cannot cover this request.')}
}
export async function structured({tier,key,input,instructions,schema,name,limit,timeout,fetcher=fetch,meter,images=[]}){
 const model=models[tier];
 const content=images.length?[{role:'user',content:[
  {type:'input_text',text:input},...images.map(image_url=>({type:'input_image',image_url,detail:'high'}))
 ]}]:input;
 const body=JSON.stringify({model:model.id,store:false,max_output_tokens:limit,
  reasoning:{effort:model.effort},instructions,input:content,
  text:{format:{type:'json_schema',name,strict:true,schema}}});
 const cost=(i,o)=>Math.max(1,Math.ceil((i*model.input+o*model.output)/1e6));
 // Reserve for vision separately from the JPEG transport encoding.
 const size=Buffer.byteLength(body)-images.reduce((n,image)=>n+image.length,0);
 const settle=meter?.(cost(size+512+images.length*8192,limit));
 if(meter&&!settle)throw new AllowanceError();
 const response=await fetcher('https://api.openai.com/v1/responses',{
  method:'POST',redirect:'error',signal:AbortSignal.timeout(timeout),
  headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body
 });
 if(!response.ok){
  if(response.status>=400&&response.status<500)settle?.(0);
  throw Error('The model was unavailable ('+response.status+').');
 }
 const data=await response.json();
 if(Number.isSafeInteger(data.usage?.input_tokens)&&Number.isSafeInteger(data.usage.output_tokens))
  settle?.(cost(data.usage.input_tokens,data.usage.output_tokens));
 if(data.status!=='completed')throw Error('The model did not finish.');
 const answer=data.output.flatMap(item=>item.content||[]).find(item=>item.type==='output_text');
 if(!answer)throw Error('The model did not return a result.');
 return JSON.parse(answer.text);
}

// Keep pre-upgrade reservations and the host's lifetime ceiling. Automatic
// retries have their own cost but never consume another creator build.
export function spent(db){
 return db.prepare("SELECT coalesce(sum(CASE action WHEN 'screen' THEN 1 WHEN 'plan' THEN 5 WHEN 'code' THEN CASE fingerprint WHEN 'editor' THEN 45 WHEN 'metered' THEN 0 ELSE 15 END WHEN 'idea' THEN 2 WHEN 'model' THEN CAST(fingerprint AS INTEGER) ELSE 0 END),0) AS used FROM usage").get().used;
}
export function reserveModel(db,budget,member,cents){
 if(spent(db)+cents>budget)return false;
 const row=db.prepare("INSERT INTO usage VALUES (?, 'model', ?, ?)").run(member,Date.now(),String(cents)).lastInsertRowid;
 return actual=>db.prepare("UPDATE usage SET fingerprint=? WHERE rowid=? AND action='model'").run(String(actual),row);
}
