export function allowancePanel(root,request){
 root.innerHTML=`
  <div class="helper-row">
   <span id="allowanceCount"></span><button type="button" id="allowanceRefresh">Refresh</button>
  </div>
  <p id="allowanceStatus" role="status" hidden></p>
  <button type="button" id="allowanceCopy" hidden>Copy request reference</button>
  <button type="button" id="allowanceAsk" hidden>Request more attempts</button>
  <form id="allowanceForm" hidden>
   <label for="allowanceNickname">Your Discord name or nickname</label>
   <input id="allowanceNickname" maxlength="40" required>
   <label for="allowanceNote">What have you made, and what do you want to try next?</label>
   <textarea id="allowanceNote" rows="3" maxlength="480" required placeholder="Describe your progress or include a link to a screenshot or contribution."></textarea>
   <p>Your note is sent to the Contour team for review.</p>
   <div class="helper-row"><button type="submit" class="primary" id="allowanceSend">Send request</button>
    <button type="button" id="allowanceCancel">Cancel</button></div>
  </form>`;
 const get=id=>root.querySelector('#allowance'+id);
 let connected=false,sequence=0,sending=false,pendingReference=null;
 function message(text){
  get('Status').textContent=text;get('Status').hidden=!text;
 }
 function render(info){
  if(!info||!Number.isInteger(info.limit)||!Number.isInteger(info.remaining)){root.hidden=true;return}
  root.hidden=false;
  get('Count').textContent=(info.trusted?'Trusted · ':'')+info.remaining+' of '+info.limit+' attempts left';
  get('Ask').hidden=!info.canRequest||!get('Form').hidden;
  if(!info.canRequest&&!sending)get('Form').hidden=true;
  const result=info.request;
  pendingReference=!info.suspended&&result?.status==='pending'?result.reference:null;
  get('Copy').hidden=!pendingReference;
  if(info.suspended)message('Your invitation is suspended. Contact the Contour team.');
  else if(result?.status==='pending')message('Request sent. Share reference '+result.reference+' with the Contour team. Refresh to check for approval.');
  else if(info.expires)message('Extra attempts approved until '+new Date(info.expires).toLocaleString()+'.');
  else if(result?.status==='declined'&&!info.canRequest)message('Your last request was declined. Contact the Contour team if you want to discuss it.');
  else if(!info.remaining)message('Daily limit reached. You can ask the team for extra attempts.');
  else message('');
 }
 async function refresh(){
  if(!connected||sending)return;
  const version=++sequence;
  try{
   const info=await request('quota',{});
   if(version===sequence&&connected)render(info);
  }catch{
   if(version===sequence)root.hidden=true;
  }
 }
 get('Refresh').onclick=refresh;
 get('Copy').onclick=async()=>{
  if(!pendingReference)return;
  try{
   await navigator.clipboard.writeText('Contour Wizard request '+pendingReference);
   message('Reference copied. Send it to the Contour team in Discord.');
  }catch{message('Share request reference '+pendingReference+' with the Contour team.')}
 };
 get('Ask').onclick=()=>{get('Form').hidden=false;get('Ask').hidden=true;get('Nickname').focus()};
 get('Cancel').onclick=()=>{get('Form').hidden=true;get('Ask').hidden=false};
 get('Form').onsubmit=async event=>{
  event.preventDefault();
  if(sending)return;
  sending=true;sequence++;
  get('Send').disabled=get('Cancel').disabled=true;
  try{
   const info=await request('requestAllowance',{nickname:get('Nickname').value.trim(),note:get('Note').value.trim()});
   get('Form').hidden=true;get('Note').value='';render(info);
  }catch(error){message(error.message)}
  finally{sending=false;get('Send').disabled=get('Cancel').disabled=false}
 };
 return {connect(config){connected=!!(config.ai||config.coding);if(connected)refresh();else root.hidden=true},refresh};
}
