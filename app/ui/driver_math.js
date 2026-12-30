// Metres in Contour's survey frame. Positive Y is to the driver's right
// when travelling along +X. Avoid a second reflection in the projection.
export const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
export const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];

export class Camera {
 reset(survey, station) {
  const a = survey.at(Math.max(0, station - 3));
  const b = survey.at(Math.min(survey.stage.length, station + 6));
  const [x, y, z] = survey.at(station);
  const end = station >= survey.stage.length - 1;
  this.eye = [x, y, z+1.55];
  this.yaw = Math.atan2(b[1]-a[1], b[0]-a[0]) + (end ? Math.PI : 0);
  this.pitch = Math.atan2((end ? -1 : 1)*(b[2]-a[2]), Math.hypot(b[0]-a[0], b[1]-a[1])) - .085;
 }
 turn(dx, dy) {
  this.yaw += dx*.004;
  this.pitch = clamp(this.pitch - dy*.004, -1.54, 1.54);
 }
 basis(w, h) {
  const x = Math.cos(this.yaw), y = Math.sin(this.yaw);
  const c = Math.cos(this.pitch), s = Math.sin(this.pitch);
  const ty = Math.tan(Math.PI / 6);
  return {eye:this.eye, forward:[x*c,y*c,s], right:[-y,x,0], up:[-x*s,-y*s,c], tx:ty*w/h, ty};
 }
 fly(f, side, dz, metres) {
  const {forward, right} = this.basis(1,1);
  const step = metres / Math.max(1, Math.hypot(f, side, dz));
  this.eye = this.eye.map((v,i) => v + step*(forward[i]*f + right[i]*side + (i===2 ? dz : 0)));
 }
 ray(x, y, w, h) {
  const {forward, right, up, tx, ty} = this.basis(w,h);
  return forward.map((v,i) => v + (2*x/w-1)*tx*right[i] + (1-2*y/h)*ty*up[i]);
 }
 project(point,w,h) {
  const {forward,right,up,tx,ty}=this.basis(w,h);
  const d=point.map((v,i)=>v-this.eye[i]),depth=dot(d,forward);
  if(depth<=.08)return null;
  return [w*.5*(1+dot(d,right)/(depth*tx)),h*.5*(1-dot(d,up)/(depth*ty))];
 }
}

// Intersect the same triangles used by the renderer. An elevated road or
// foreground bank must block a brush stroke aimed at the opposite verge.
export function hitSurface(survey, eye, ray, limit=160) {
 let distance=limit, point=null;
 const [x,y,z]=eye, [dx,dy,dz]=ray;
 const x1=x+limit*dx, y1=y+limit*dy;
 const {v,f}=survey;
 for (const i of survey.tris.query(Math.min(x,x1),Math.min(y,y1),Math.max(x,x1),Math.max(y,y1))) {
  const a=f[i]*3, b=f[i+1]*3, c=f[i+2]*3;
  const ax=v[a], ay=v[a+1], az=v[a+2];
  const bx=v[b]-ax, by=v[b+1]-ay, bz=v[b+2]-az;
  const cx=v[c]-ax, cy=v[c+1]-ay, cz=v[c+2]-az;
  const px=dy*cz-dz*cy, py=dz*cx-dx*cz, pz=dx*cy-dy*cx;
  const det=bx*px+by*py+bz*pz;
  if (Math.abs(det)<1e-10) continue;
  const ex=x-ax, ey=y-ay, ez=z-az;
  const u=(ex*px+ey*py+ez*pz)/det;
  if (u<0 || u>1) continue;
  const qx=ey*bz-ez*by, qy=ez*bx-ex*bz, qz=ex*by-ey*bx;
  const w=(dx*qx+dy*qy+dz*qz)/det;
  if (w<0 || u+w>1) continue;
  const t=(cx*qx+cy*qy+cz*qz)/det;
  if (t>.08 && t<distance) {
   point=[x+t*dx,y+t*dy,z+t*dz];
   distance=t;
  }
 }
 return point;
}

export function parsePacket(buffer) {
 const bytes = new DataView(buffer).getUint32(0,true);
 const info = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,4,bytes)));
 let offset=bytes+4;
 function take(type,n) {
  const array = new type(buffer,offset,n);
  offset+=n*type.BYTES_PER_ELEMENT;
  return array;
 }
 return {info, floats:n=>take(Float32Array,n), indices:n=>take(Uint32Array,n), bytes:n=>take(Uint8ClampedArray,n)};
}

// Bake a soft fixed light once per surface. The surround already supplies
// vertex normals. For the road and verges, accumulate area-weighted normals.
function surfaceNormals(v,faces){
 const n=new Float32Array(v.length);
 for(let i=0;i<faces.length;i+=3){
  const a=faces[i]*3,b=faces[i+1]*3,c=faces[i+2]*3;
  const x=v[b]-v[a],y=v[b+1]-v[a+1],z=v[b+2]-v[a+2];
  const u=v[c]-v[a],w=v[c+1]-v[a+1],h=v[c+2]-v[a+2];
  const nx=y*h-z*w,ny=z*u-x*h,nz=x*w-y*u;
  const sign=nz<0?-1:1;
  for(let k=i;k<i+3;k++){
   const j=3*faces[k];
   n[j]+=sign*nx;n[j+1]+=sign*ny;n[j+2]+=sign*nz;
  }
 }
 return n;
}

export function surfaceVertices(v, frame, faces, normals=surfaceNormals(v,faces)) {
 const width=frame.length===v.length/3*4?4:3;
 const out=new Float32Array(v.length/3*(4+width));
 for(let i=0;i<v.length/3;i++){
  const base=i*(4+width);
  const x=normals[3*i],y=normals[3*i+1],z=normals[3*i+2];
  const length=Math.sqrt(x*x+y*y+z*z);
  out[base+3]=length?Math.max(.69,Math.min(1.08,.72+(.28*z-.17*x-.21*y)/length)):1;
  for(let j=0;j<3;j++)out[base+j]=v[3*i+j];
  for(let j=0;j<width;j++)out[base+4+j]=frame[i*width+j];
 }
 return out;
}

export function poseOf(p,z,quarterTurn) {
 const a=p.angle+(quarterTurn ? Math.PI/2 : 0), c=Math.cos(a), s=Math.sin(a);
 return [z,c,s,0,-s,c,0,0,0,1];
}

// The cooker assigns the last terrain dab containing a triangle's centroid.
export function paintedFaces(survey, marks) {
 const labels=new Map(), groups=new Map(), {v,f}=survey;
 for (const p of marks) {
  const {x,y,radius:r}=p;
  for (const i of survey.tris.query(x-r,y-r,x+r,y+r)) {
   const a=f[i]*3,b=f[i+1]*3,c=f[i+2]*3;
   const dx=(v[a]+v[b]+v[c])/3-x,dy=(v[a+1]+v[b+1]+v[c+1])/3-y;
   if (dx*dx+dy*dy<=r*r) labels.set(i,p.asset);
  }
 }
 for (const [i,path] of labels) {
  if (!groups.has(path)) groups.set(path,[]);
  groups.get(path).push(f[i],f[i+1],f[i+2]);
 }
 return groups;
}
