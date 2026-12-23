// Re-encode pixels on the device. File names, paths and metadata never enter chat.
function encode(source){
 const canvas=document.createElement('canvas');
 if(!source.width||!source.height)throw Error('Wait for the view to finish loading.');
 for(const size of [1600,1280,960]){
  const scale=Math.min(1,size/Math.max(source.width,source.height));
  canvas.width=Math.max(1,Math.round(source.width*scale));
  canvas.height=Math.max(1,Math.round(source.height*scale));
  canvas.getContext('2d').drawImage(source,0,0,canvas.width,canvas.height);
  const image=canvas.toDataURL('image/jpeg',.86);
  if(image.startsWith('data:image/jpeg;')&&image.length<=1050000)return image;
 }
 throw Error('Choose a smaller screenshot.');
}

export function imageTray(root,editor,update,status){
 const get=id=>root.querySelector('#helper'+id);
 const files=get('Files'),tray=get('Images'),attach=get('Attach'),share=get('View');
 const images=[];
 let loading=false,busy=false;
 function render(){
  tray.replaceChildren();
  for(const [index,src] of images.entries()){
   const thumb=document.createElement('img'),button=document.createElement('button');
   thumb.src=src;thumb.alt='Image '+(index+1);
   button.type='button';button.title='Remove image '+(index+1);
   button.setAttribute('aria-label',button.title);button.disabled=busy||loading;
   button.append(thumb,'×');
   button.onclick=()=>{images.splice(index,1);render()};
   tray.append(button);
  }
  attach.disabled=share.disabled=busy||loading||images.length>=2;
  tray.hidden=!images.length;
  update();
 }
 async function add(items){
  if(busy||loading)return;
  status('');
  if(images.length+items.length>2)return status('Attach up to two images per message.');
  loading=true;render();
  try{
   for(const file of items){
    if(!file){images.push(encode(editor.capture()));continue}
    if(!/^image\/(png|jpeg|webp)$/.test(file.type)||file.size>20*1024*1024)
     throw Error('Choose PNG, JPEG or WebP up to 20 MB.');
    const bitmap=await createImageBitmap(file).catch(()=>{throw Error('Couldn’t read that image.')});
    try{images.push(encode(bitmap))}finally{bitmap.close()}
   }
  }catch(error){status(error.message)}
  finally{loading=false;render()}
 }
 attach.onclick=()=>files.click();
 files.onchange=()=>{add([...files.files]);files.value=''};
 share.onclick=()=>add([null]);
 root.addEventListener('paste',event=>{
  const pasted=[...event.clipboardData.files];
  if(pasted.length){event.preventDefault();add(pasted)}
 });
 return {get loading(){return loading},get images(){return images.slice()},
  lock(value){busy=value;render()},clear(){images.length=0;render()}};
}
