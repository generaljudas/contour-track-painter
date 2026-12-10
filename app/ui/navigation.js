export function navigationDelta(keys, seconds, speed, zoom) {
 const x=Number(keys.has('d'))-Number(keys.has('a'));
 const y=Number(keys.has('s'))-Number(keys.has('w'));
 const length=Math.hypot(x,y)||1;
 const distance=600*speed*Math.max(0,Math.min(.05,seconds))/zoom;
 return {x:x*distance/length,y:y*distance/length};
}
