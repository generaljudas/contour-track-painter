// Fit population statistics only. All coordinates are local metres, z up.
const Measure = (() => {
  function quantiles(values) {
    values.sort((a,b)=>a-b);
    return [.05,.25,.5,.75,.95].map(t=>Math.round(values[Math.floor(t*values.length)]*100)/100);
  }
  function measure(roads) {
    const angles=[], gaps=[], grades=[], radii=[[],[],[]];
    let flips=0, pairs=0, total=0;
    for (const points of roads) {
      if (!Array.isArray(points) || points.length>100000 ||
          !points.every(p=>Array.isArray(p) && p.length===3 && p.every(Number.isFinite)))
        throw Error('Use a Contour road with centreline heights in metres.');
      const grid=[];
      let distance=0;
      for (let i=1;i<points.length;i++) {
        const a=points[i-1], b=points[i], d=Math.hypot(b[0]-a[0],b[1]-a[1]);
        if (d>100 || Math.abs(b[2]-a[2])>d*.6+.2) throw Error('Check the road spacing and grade.');
        if (!d) continue;
        while (grid.length*10<distance+d) {
          const f=(grid.length*10-distance)/d;
          grid.push(a.map((v,j)=>v+f*(b[j]-v)));
        }
        distance+=d;
        if (distance+total>1e6) throw Error('Limit the reference set to 1,000 km.');
      }
      total+=distance;
      // Group contiguous same-direction deflections above about 1/300 m.
      let bend=0, peak=0, previous=0, end=0, start=0;
      function finish(i) {
        const angle=Math.abs(bend)*180/Math.PI;
        if (angle>=10) {
          if (previous) {
            gaps.push((start-end)*10);
            pairs++;
            if (previous*bend<0) flips++;
          }
          angles.push(angle);
          radii[angle<35?0:angle<80?1:2].push(10/peak);
          previous=bend;
          end=i;
        }
        peak=bend=0;
      }
      for (let i=1;i<grid.length-1;i++) {
        const [x,y]=grid[i], a=grid[i-1], b=grid[i+1];
        const u=Math.atan2(y-a[1],x-a[0]), v=Math.atan2(b[1]-y,b[0]-x);
        const delta=Math.atan2(Math.sin(v-u),Math.cos(v-u));
        grades.push(Math.abs(b[2]-a[2])*5);
        if (Math.abs(delta)<.033 || delta*bend<0) finish(i);
        if (Math.abs(delta)>=.033) {
          if (!bend) start=i;
          bend+=delta;
          peak=Math.max(peak,Math.abs(delta));
        }
      }
      finish(grid.length-1);
    }
    if (pairs<5) throw Error('Include roads with at least six distinct bends.');
    return {km:+(total/1000).toFixed(2), bends:angles.length, flip:+(flips/pairs).toFixed(3),
      angle:quantiles(angles), gap:quantiles(gaps), grade:quantiles(grades),
      radius:radii.map(values=>values.length?quantiles(values):null)};
  }
  return measure;
})();
if (typeof module!=='undefined') module.exports=Measure;
