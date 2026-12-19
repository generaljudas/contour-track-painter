export const examples=[
 {title:'Split planner',source:`const pace = values[0] ?? 90;
const count = values[1] ?? 6;
const speed = road.map(p =>
  pace / (1 + Math.abs(p.turn)/26 + Math.max(0,p.grade)/40)
);
let t = 0;
const times = road.map((p,i) => {
  const next = road[i+1]?.m ?? length;
  t += (next - p.m)*3.6/speed[i];
  return t;
});
const clock = s => Math.floor(s/60) + ":" +
  String(Math.floor(s%60)).padStart(2,"0");
return {
  title:"Split planner",
  summary:"Estimated speed along the stage. Bends and climbs cost time in this simple model.",
  stats:[
    {name:"Distance",value:(length/1000).toFixed(1)+" km"},
    {name:"Average",value:Math.round(length*3.6/t)+" km/h"},
    {name:"Finish",value:clock(t)}
  ],
  plot:speed.filter((_,i)=>i%3===0),
  sliders:[
    {name:"Pace (km/h)",min:45,max:180,step:5,initial:90},
    {name:"Sectors",min:2,max:12,step:1,initial:6}
  ],
  stops:Array.from({length:count},(_,i)=>{
    const m = length*((i+1)/count);
    const j = road.findLastIndex(p=>p.m<=m);
    const elapsed = (times[j-1] || 0) + (m-road[j].m)*3.6/speed[j];
    return {name:clock(elapsed),m};
  })
};`},
 {title:'Summit hunt',source:`const gap = values[0] ?? 400;
const peaks = [];
for(const p of [...road].sort((a,b)=>b.height-a.height)){
  if(peaks.every(q=>Math.abs(p.m-q.m)>=gap))peaks.push(p);
  if(peaks.length===8)break;
}
const low = Math.min(...road.map(p=>p.height));
const high = peaks[0].height;
const metres = x=>Math.round(x)+" m";
return {
  title:"Summit hunt",
  summary:"Elevation along the route. Find high ground for a new camera angle.",
  stats:[
    {name:"Lowest",value:metres(low)},
    {name:"Highest",value:metres(high)},
    {name:"Range",value:metres(high-low)}
  ],
  plot:road.filter((_,i)=>i%3===0).map(p=>p.height),
  sliders:[{name:"Spacing (m)",min:100,max:1600,step:50,initial:400}],
  stops:peaks.map(p=>({name:metres(p.height),m:p.m}))
};`}
];

// A one-click, offline remix. Keep the resulting source editable like any
// other panel so a first-time contributor can start with a visible change.
export const rain=examples[0].source
 .replace('const speed', 'const rain = values[2] ?? 20;\nconst speed')
 .replace('pace /', 'pace * (1 - rain/100) /')
 .replace('Split planner','Wet stage planner')
 .replace('Estimated speed along the stage. Bends and climbs cost time in this simple model.',
  'What if it rains? Adjust the estimated speed loss and compare your finish time.')
 .replace('initial:6}', 'initial:6},\n    {name:"Rain loss (%)",min:0,max:50,step:5,initial:20}');
