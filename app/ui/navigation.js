export function navigationDelta(keys, seconds, speed, zoom) {
 const x=Number(keys.has('d'))-Number(keys.has('a'));
 const y=Number(keys.has('w'))-Number(keys.has('s'));
 const length=Math.hypot(x,y)||1;
 const distance=600*speed*Math.max(0,Math.min(.05,seconds))/zoom;
 return {x:x*distance/length,y:y*distance/length};
}
