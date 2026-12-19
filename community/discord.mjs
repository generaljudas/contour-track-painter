import {createPublicKey,verify,randomUUID} from 'node:crypto';
import {readPin} from '../app/ui/community_model.js';

const message=(content,components=[],privateReply=true)=>({
 type:4,data:{content,components,allowed_mentions:{parse:[]},flags:privateReply?64:0}
});

export function discord(db,{publicKey,guild,channel,board}){
 if(!/^[a-f0-9]{64}$/i.test(publicKey)||!guild||!channel)throw Error('Set Discord key, guild and channel together.');
 const key=createPublicKey({key:Buffer.from('302a300506032b6570032100'+publicKey,'hex'),type:'spki',format:'der'});
 db.exec('CREATE TABLE IF NOT EXISTS pins(id TEXT PRIMARY KEY, author TEXT, code TEXT, created INTEGER, accepted INTEGER)');
 return (headers,raw)=>{
  const timestamp=headers['x-signature-timestamp'],signature=headers['x-signature-ed25519'];
  const now=Date.now();
  if(!/^\d+$/.test(timestamp)||Math.abs(now-Number(timestamp)*1000)>180000||
   !/^[a-f0-9]{128}$/i.test(signature)||
   !verify(null,Buffer.concat([Buffer.from(timestamp),raw]),key,Buffer.from(signature,'hex')))return null;
  const event=JSON.parse(raw);
  if(event.type===1)return {type:1};
  const user=event.member?.user?.id;
  if(!user||event.guild_id!==guild||event.channel_id!==channel)return message('Use the designated stage channel.');
  db.prepare('DELETE FROM pins WHERE (accepted IS NULL AND created<?) OR accepted<?')
   .run(now-600000,now-30*86400000);
  if(board&&event.type===2&&event.data.name==='pit'){
   return message('**What’s missing on El Habal?**\nPlant a tree or flag a tricky bend. Try it privately, then share a pin with the crew. No install.',
    [{type:1,components:[{type:2,style:1,label:'Try a change',custom_id:'pit'}]}],false);
  }
  if(board&&event.type===3&&event.data.custom_id==='pit'){
   return message('Your private link lasts 15 minutes. Keep it to yourself. Shared pins appear on the crew map and in Contour for review. The host records your Discord ID with the pin. Pins expire after 30 days.',
    [{type:1,components:[{type:2,style:5,label:'Open the bend',url:board.link(user)}]}]);
  }
  if(event.type===2 && event.data.name==='stage'){
   const values=Object.fromEntries((event.data.options||[]).map(o=>[o.name,o.value]));
   const code=['EH1',values.metres,values.side,values.idea].join(' ');
   const pin=readPin(code);
   if(db.prepare('SELECT count(*) AS n FROM pins WHERE author=? AND created>?').get(user,now-3600000).n>=12)
    return message('Try again later. The pilot allows 12 pins per hour.');
   const id=randomUUID();
   db.prepare('INSERT INTO pins VALUES (?,?,?,?,NULL)').run(id,user,code,now);
   const note=typeof values.note==='string'?values.note.slice(0,160):'';
   return message('**El Habal · '+(pin.metres/1000).toFixed(3)+' km · '+(pin.side==='R'?'right':'left')+
    '**\n'+(pin.asset?'Suggest '+pin.kind+' 8 m beyond the road edge.':'Request a '+pin.kind+' review.')+
    '\nYour pin and note will be visible in this channel. Your note stays in Discord.\n'+note,
    [{type:1,components:[{type:2,style:1,label:'Share pin',custom_id:'share:'+id}]}]);
  }
  if(event.type===3 && event.data.custom_id?.startsWith('share:')){
   const id=event.data.custom_id.slice(6);
   const pin=db.prepare('UPDATE pins SET accepted=? WHERE id=? AND author=? AND accepted IS NULL RETURNING code')
    .get(now,id,user);
   if(!pin)return message('Already shared or expired. Use /stage for another pin.');
   const note=event.message?.content?.split('Your note stays in Discord.\n').slice(1).join('Your note stays in Discord.\n').slice(0,160);
   return message('**El Habal** · '+pin.code+' · proposed by <@'+user+'>\n'+(note||'')+
    '\nCreator · Open Workshop → Stage pins. Pending review.',[],false);
  }
  return message('Use /stage to mark El Habal.');
 };
}
