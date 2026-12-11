// At overview zoom, a tile can contain hundreds of thousands of unoutlined
// foliage symbols. Draw the same twelve vertices for each instance in one call.
// Detailed and mixed-shape tiles use the regular canvas glyph renderer.
const vertexSource = `#version 300 es
in vec2 vertex;
in vec2 center;
in vec2 rotationScale;
in vec3 color;
uniform float tileSize;
out vec3 tint;
void main() {
 vec2 v = vertex * rotationScale.x + vec2(-vertex.y, vertex.x) * rotationScale.y;
 vec2 point = (center + v) * (2.0 / tileSize) - 1.0;
 gl_Position = vec4(point.x, -point.y, 0.0, 1.0);
 tint = color;
}`;
const fragmentSource = `#version 300 es
precision mediump float;
in vec3 tint;
out vec4 pixel;
void main() { pixel = vec4(tint, 1.0); }`;

export class SmallMarkers {
 constructor() {
  this.canvas = document.createElement('canvas');
  const gl = this.canvas.getContext('webgl2', {depth:false, stencil:false, antialias:true});
  if (!gl || !gl.getContextAttributes()?.antialias) return;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER,vertexSource],[gl.FRAGMENT_SHADER,fragmentSource]]) {
   const shader = gl.createShader(type);
   gl.shaderSource(shader, source);
   gl.compileShader(shader);
   gl.attachShader(program, shader);
   gl.deleteShader(shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return;
  gl.useProgram(program);
  const shape = [0,0];
  for (let i=0; i<=12; i++) {
   const angle=i*Math.PI/6, radius=i%2?.8:1;
   shape.push(radius*Math.cos(angle), radius*Math.sin(angle));
  }
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(shape),gl.STATIC_DRAW);
  const vertex = gl.getAttribLocation(program,'vertex');
  gl.enableVertexAttribArray(vertex);
  gl.vertexAttribPointer(vertex,2,gl.FLOAT,false,0,0);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
  for (const [name,width,offset] of [['center',2,0],['rotationScale',2,8],['color',3,16]]) {
   const location=gl.getAttribLocation(program,name);
   gl.enableVertexAttribArray(location);
   gl.vertexAttribPointer(location,width,gl.FLOAT,false,28,offset);
   gl.vertexAttribDivisor(location,1);
  }
  this.gl=gl;
  this.tileSize=gl.getUniformLocation(program,'tileSize');
  this.data=new Float32Array(0);
  this.styles=new Map();
 }

 draw(c,s,visible,x0,y0,z,size,colors) {
  const gl=this.gl;
  if (!gl || gl.isContextLost()) return false;
  if (this.data.length<visible.length*7) this.data=new Float32Array(visible.length*7);
  let count=0;
  const selected=s.highlightedAsset;
  for (let pass=0;pass<(selected?2:1);pass++) {
   for (const index of visible) {
    const p=s.doc.added[index],highlight=selected===p.asset;
    if (highlight!==(pass===1)) continue;
    let style=this.styles.get(p.asset);
    if (!style) {
     const asset=s.assets.get(p.asset);
     if (!asset || asset.group==='Terrain') continue;
     if (!['Grass','Trees','Bushes','Rocks'].includes(asset.group)) return false;
     const rgb=parseInt(colors[asset.group].slice(1),16);
     style={r:s.radiusFor(asset),red:(rgb>>16)/255,green:((rgb>>8)&255)/255,blue:(rgb&255)/255};
     this.styles.set(p.asset,style);
    }
    const radius=Math.max(highlight?2.4:1.2,style.r*p.scale*z);
    if (radius>=2.8) return false;
    const at=count++*7;
    this.data[at]=(p.x-x0)*z;
    this.data[at+1]=(p.y-y0)*z;
    this.data[at+2]=Math.cos(p.angle)*radius;
    this.data[at+3]=Math.sin(p.angle)*radius;
    this.data[at+4]=highlight?0:style.red;
    this.data[at+5]=highlight?109/255:style.green;
    this.data[at+6]=highlight?156/255:style.blue;
   }
  }
  if (count) {
   const pixels=c.canvas.width;
   if(this.canvas.width!==pixels||this.canvas.height!==pixels)this.canvas.width=this.canvas.height=pixels;
   gl.viewport(0,0,pixels,pixels);
   gl.uniform1f(this.tileSize,size);
   gl.clear(gl.COLOR_BUFFER_BIT);
   gl.bufferData(gl.ARRAY_BUFFER,this.data.subarray(0,count*7),gl.STREAM_DRAW);
   gl.drawArraysInstanced(gl.TRIANGLE_FAN,0,14,count);
   if(gl.isContextLost())return false;
   c.drawImage(this.canvas,0,0,size,size);
  }
  return true;
 }
}
