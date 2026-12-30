// Renderer for Contour's private WebView. All geometry stays in survey metres.
const neutralGain = [1,1,1];
const common = `
precision highp float;
precision highp int;
uniform vec3 eye, forward, right, up, lightCentre;
uniform vec2 frustum;
uniform int pass, kind;
uniform bool distant;
const vec3 sun = normalize(vec3(-.44,-.57,.78));
const vec3 lightX = normalize(vec3(-sun.y,sun.x,0.));
const vec3 lightY = cross(sun,lightX);
vec3 shadowCoord(vec3 p) {
 vec3 d=p-lightCentre;
 return vec3(dot(d,lightX)/42.,dot(d,lightY)/42.,-dot(d,sun)/125.);
}
`;

const vertex = `#version 300 es
${common}
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 frame;
layout(location=3) in vec4 origin;
layout(location=4) in mat3 axes;
layout(location=7) in float index;
uniform vec2 outlineOffset;
uniform vec4 bounds;
out vec3 pos, n, uv;
out float room;
uniform bool sketchRoom;
flat out int object;
void main() {
 pos=kind==0 ? origin.xyz+axes*position*origin.w : position;
 n=kind==0 ? axes*normal : normal;
 uv=frame.xyz;
 room=sketchRoom ? frame.w : 1000.;
 if(distant){
  // Choose one of eight angles around the mesh, or its overhead view.
  // The camera direction is measured in local space so painted yaw survives.
  vec3 centre=origin.xyz+axes*bounds.xyz*origin.w;
  vec3 dir=normalize(transpose(axes)*(centre-eye));
  float angle=atan(dir.y,dir.x);
  float tile=mod(floor(angle*1.273239545+.5),8.);
  vec3 side=vec3(-sin(angle),cos(angle),0.);
  vec3 vertical=vec3(0.,0.,1.);
  if(dir.z<-.72){
   tile=8.;side=vec3(0.,1.,0.);vertical=vec3(1.,0.,0.);
  }
  pos=centre+axes*(side*position.x+vertical*position.y)*bounds.w*origin.w;
  uv.xy=(vec2(mod(tile,3.),floor(tile/3.))+mix(vec2(.006),vec2(.994),frame.xy))/3.;
 }
 object=kind==0 ? int(index) : 0;
 vec3 d=pos-eye;
 float z=dot(d,forward);
 gl_Position = pass==1 ? vec4(shadowCoord(pos),1.) :
     vec4(dot(d,right)/frustum.x,dot(d,up)/frustum.y,1.00001*z-.16,z);
 if(pass==4)gl_Position=vec4(dot(d,right),dot(d,up),z,frustum.x);
 if(pass==3)gl_Position.xy+=outlineOffset*gl_Position.w;
}`;

const fragment = `#version 300 es
${common}
in vec3 pos, n, uv;
in float room;
flat in int object;
uniform sampler2D albedo, gravel;
uniform highp sampler2DShadow shadowMap;
uniform vec3 tint, foliageGain;
uniform vec4 brush;
uniform float shoulder, blendRadius;
uniform bool textured, green, eraser, highlighted, pavement, joinedGravel;
out vec4 pixel;
vec3 accent() {
 if(object==-2)return vec3(1.,.26,.14);
 if(object==-1)return vec3(.23,1.,.75);
 return vec3(1.,.76,.21);
}
float visibility() {
 vec3 s=shadowCoord(pos)*.5+.5;
 float edge=max(abs(s.x-.5),abs(s.y-.5));
 if(edge>.498 || s.z>=1. || s.z<=0.)return 1.;
 s.z-=.00026;
 float sum=0.;
 for(int i=-1;i<=1;i++) for(int j=-1;j<=1;j++)
  sum+=texture(shadowMap,s+vec3(float(i),float(j),0.)/2048.);
 return mix(sum/9.,1.,smoothstep(.41,.495,edge));
}
void main() {
 vec4 base=vec4(tint,1.);
 if(kind==0 && textured) {
  base=texture(albedo,uv.xy);
  base.rgb*=foliageGain;
  // Preserve sparse foliage coverage as the mip chain averages the masks.
  float cutoff=distant?.21:(green ? mix(.35,.17,smoothstep(3.,32.,length(pos-eye))) : .35);
  if(base.a<cutoff)discard;
  // Atlas mip levels average opaque samples with transparent black.
  if(distant)base.rgb/=max(base.a,.25);
 }
 if(pass==1){pixel=vec4(1.);return;}
 if(pass==3){pixel=vec4(accent(),1.);return;}
 if(pass==2){
  int id=object<-3?-object-3:object;
  pixel=vec4(float(id&255),float((id>>8)&255),float((id>>16)&255),255.)/255.;
  return;
 }
 if(kind>0) {
  vec2 st=pos.xy*.25;
  vec3 soil=textured ? texture(albedo,st).rgb : tint;
  if(kind==1 || kind==2 || (kind==3 && joinedGravel)) {
   vec2 roadUV=uv.xy/vec2(2.,3.6);
   // Layout preview only. Fine speckle fades before subpixel size.
   vec3 road=texture(gravel,roadUV).rgb;
   if(pavement){
    vec2 cell=floor(uv.xy*52.);
    vec3 noise=fract(vec3(cell.xyx)*vec3(.1031,.11369,.13787));
    noise+=dot(noise,noise.yzx+19.19);
    float fleck=fract((noise.x+noise.y)*noise.z)-.5;
    road=vec3(.32,.325,.33)+.12*fleck*(1.-smoothstep(.006,.027,length(fwidth(uv.xy))));
   }
   road*=.93+.09*smoothstep(.04,.35,abs(abs(uv.x)-.86));
   // Gravel can meet across an inside pocket. Use a shared planar texture
   // there so wheel marks and the two legs' UV directions never cross.
   if(joinedGravel && kind!=1){
    float planar=kind==3 ? 1. : smoothstep(0.,min(room,1.2),uv.z);
    road=mix(road,texture(gravel,pos.xy/vec2(2.,3.6)).rgb,planar);
   }
   float endFade=joinedGravel ? shoulder+blendRadius : min(shoulder+blendRadius,room);
   float blend=kind==1 ? 0. : smoothstep(max(0.,endFade-2.*blendRadius),endFade,uv.z);
   soil=mix(road,soil,blend);
  }
  base.rgb=soil;
 }
 vec3 normal=length(n)>.001 ? normalize(n) : normalize(cross(dFdx(pos),dFdy(pos)));
 float direct=dot(normal,sun);
 if(kind==0)direct=max(direct,-direct*.45);
 float lit=pass==4||distant?1.:visibility();
 float light=.44+.16*max(normal.z,0.)+.68*max(0.,direct)*lit;
 vec3 colour=base.rgb*(vec3(.88,.94,1.04)*.42+vec3(1.09,1.02,.91)*(light-.42));
 if(kind==0 && green) {
  // Soft light transmitted through two-sided foliage cards.
  colour=max(colour,base.rgb*.83)+base.rgb*vec3(.21,.24,.12)*lit;
 }
 if(pass==4){pixel=vec4(colour,1.);return;}
 if(distant)colour=base.rgb;
 float dist=length(pos-eye);
 float haze=1.-exp(-dist*(kind==3?.00064:mix(.00145,.00082,smoothstep(130.,900.,dist))));
 colour=mix(colour,vec3(.79,.84,.87),haze);
 if(object<0)colour=mix(colour,accent(),object==-2?.52:.25);
 else if(kind==0 && highlighted)colour=mix(colour,vec3(.12,.71,1.),.32);
 if(kind>0 && kind!=3 && brush.w>0.) {
  float r=distance(brush.xy,pos.xy);
  float edge=max(.012,fwidth(r));
  float ring=1.-smoothstep(edge,edge*2.2,abs(r-brush.w));
  float centre=1.-smoothstep(edge*2.,edge*3.,r);
  colour=mix(colour,eraser ? vec3(1.,.28,.14):vec3(.96,.92,.55),
             max(max(ring,centre),r<brush.w?.105:0.));
 }
 pixel=vec4(colour,1.);
}`;

const skyVertex = `#version 300 es
out vec2 coord;
void main(){
 coord=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);
 gl_Position=vec4(coord,1.,1.);
}`;
const skyFragment = `#version 300 es
${common}
in vec2 coord;
out vec4 pixel;
float hash(vec2 p){return fract(52.982*fract(dot(p,vec2(.06711,.00584))));}
float noise(vec2 p) {
 vec2 a=floor(p), b=fract(p); b=b*b*(3.-2.*b);
 return mix(mix(hash(a),hash(a+vec2(1,0)),b.x),mix(hash(a+vec2(0,1)),hash(a+1.),b.x),b.y);
}
void main(){
 vec3 ray=normalize(forward+right*coord.x*frustum.x+up*coord.y*frustum.y);
 float h=max(ray.z,0.);
 vec3 col=mix(vec3(.84,.88,.89),vec3(.20,.46,.72),pow(h,.44));
 vec2 p=ray.xy/(h+.08)*2.;
 float cloud=.54*noise(p)+.27*noise(p*2.6)+.13*noise(p*5.5)+.06*noise(p*12.);
 col=mix(col,vec3(1.,.98,.94),smoothstep(.53,.78,cloud)*smoothstep(.015,.19,h)*.75);
 col+=vec3(1.,.88,.66)*pow(max(0.,dot(ray,sun)),22.)*.42;
 if(ray.z<0.)col=mix(col,vec3(.4,.38,.31),smoothstep(0.,.38,-ray.z));
 pixel=vec4(col,1.);
}`;

function program(gl,vs,fs) {
 const p=gl.createProgram();
 for (const [type,code] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]) {
  const shader=gl.createShader(type);
  gl.shaderSource(shader,code);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
  gl.attachShader(p,shader);
  gl.deleteShader(shader);
 }
 gl.linkProgram(p);
 if (!gl.getProgramParameter(p,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p));
 const u={};
 for(let i=0;i<gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i++){
  const name=gl.getActiveUniform(p,i).name;
  u[name]=gl.getUniformLocation(p,name);
 }
 return {p,u};
}

// A direct hit always wins. Tolerate small gaps between thin rails or
// leaves by searching only the visible fragments close to the pointer.
export function nearestPick(bytes,width,x,y,radius){
 let id=0,best=radius*radius+1;
 for(let i=0;i<bytes.length;i+=4){
  const value=bytes[i]+256*bytes[i+1]+65536*bytes[i+2];
  if(!value||value>=0xfffffd)continue; // ground and temporary previews
  const dx=(i/4)%width-x,dy=Math.floor(i/4/width)-y;
  const d=dx*dx+dy*dy;
  if(d<best){id=value;best=d}
 }
 return id;
}

export class Renderer {
 constructor(canvas) {
  const gl=this.gl=canvas.getContext('webgl2',{alpha:false,antialias:true,stencil:true});
  if (!gl) throw Error('WebGL 2 is unavailable');
  this.stencil=gl.getContextAttributes().stencil;
  this.scene=program(gl,vertex,fragment);
  this.sky=program(gl,skyVertex,skyFragment);
  this.fallback=this.texture(null);
  this.blankDepth=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,this.blankDepth);
  gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,1,1);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  this.depth=gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D,this.depth);
  gl.texStorage2D(gl.TEXTURE_2D,1,gl.DEPTH_COMPONENT24,2048,2048);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);
  this.shadow=gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER,this.shadow);
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,this.depth,0);
  gl.drawBuffers([gl.NONE]);
  gl.readBuffer(gl.NONE);
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('Shadow buffer unavailable');
  gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  gl.enable(gl.DEPTH_TEST);
  gl.depthFunc(gl.LEQUAL);
  gl.disable(gl.DITHER);
  // Picking has its own single-sample target. MSAA would blend adjacent IDs.
  this.pick=gl.createFramebuffer();
  this.pickColour=gl.createRenderbuffer();
  this.pickDepth=gl.createRenderbuffer();
 }
 texture(image) {
  const gl=this.gl,t=gl.createTexture();
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D,t);
  if (image) {
   if(image.data)gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,image.width,image.height,0,gl.RGBA,gl.UNSIGNED_BYTE,image.data);
   else gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);
   gl.generateMipmap(gl.TEXTURE_2D);
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
   const ext=gl.getExtension('EXT_texture_filter_anisotropic');
   if(ext)gl.texParameterf(gl.TEXTURE_2D,ext.TEXTURE_MAX_ANISOTROPY_EXT,4);
  } else {
   gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([170,147,111,255]));
  }
  return t;
 }
 geometry(vertices,faces,kind,parts,shared=null,sketchRoom=false) {
  const gl=this.gl, vao=gl.createVertexArray(), indices=gl.createBuffer();
  const buffer=shared || gl.createBuffer(), instances=kind===0 ? gl.createBuffer() : null;
  gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer);
  if(!shared)gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,faces,gl.STATIC_DRAW);
  function attr(i,n,stride,offset,divisor=0) {
   gl.enableVertexAttribArray(i);
   gl.vertexAttribPointer(i,n,gl.FLOAT,false,stride*4,offset*4);
   gl.vertexAttribDivisor(i,divisor);
  }
  const stride=kind===0?8:sketchRoom?10:9;
  attr(0,3,stride,0);attr(1,3,stride,3);attr(2,stride-6,stride,6);
  if(instances) {
   gl.bindBuffer(gl.ARRAY_BUFFER,instances);
   attr(3,4,14,0,1);
   for(let i=0;i<3;i++)attr(i+4,3,14,4+i*3,1);
   attr(7,1,14,13,1);
  }
  gl.bindVertexArray(null);
  return {vao,buffer,parts,kind,sketchRoom,count:1,
   upload(data) {
    gl.bindBuffer(gl.ARRAY_BUFFER,instances);
    gl.bufferData(gl.ARRAY_BUFFER,data,gl.DYNAMIC_DRAW);
    this.count=data.length/14;
   },
   dispose() {
    gl.deleteVertexArray(vao);
    gl.deleteBuffer(indices);
    if(!shared)gl.deleteBuffer(buffer);
    if(instances)gl.deleteBuffer(instances);
   }
  };
 }
 uniforms({p,u},camera) {
  const gl=this.gl;
  gl.useProgram(p);
  for (const key of ['eye','forward','right','up'])gl.uniform3fv(u[key],camera[key]);
  gl.uniform2f(u.frustum,camera.tx,camera.ty);
 }
 // Render a small atlas of the installed mesh once, entirely on the GPU.
 // Alpha cutouts and colour textures come from the same shader as the near mesh.
 makeDistant(geo){
  const gl=this.gl,{u}=this.scene, tile=128, side=3*tile;
  const texture=gl.createTexture(), target=gl.createFramebuffer(), depth=gl.createRenderbuffer();
  gl.activeTexture(gl.TEXTURE0);
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,side,side,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
  gl.bindFramebuffer(gl.FRAMEBUFFER,target);
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,texture,0);
  gl.bindRenderbuffer(gl.RENDERBUFFER,depth);
  gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,side,side);
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth);
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE){
   gl.bindFramebuffer(gl.FRAMEBUFFER,null);
   gl.deleteFramebuffer(target);gl.deleteRenderbuffer(depth);gl.deleteTexture(texture);
   return null;
  }
  gl.clearColor(0,0,0,0);
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  geo.upload(new Float32Array([0,0,0,1,1,0,0,0,1,0,0,0,1,1]));
  gl.useProgram(this.scene.p);
  gl.uniform1i(u.pass,4);
  gl.uniform1i(u.albedo,0);gl.uniform1i(u.gravel,1);gl.uniform1i(u.shadowMap,2);
  gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,this.fallback);
  gl.activeTexture(gl.TEXTURE2);gl.bindTexture(gl.TEXTURE_2D,this.blankDepth);
  gl.activeTexture(gl.TEXTURE0);
  gl.uniform1i(u.kind,0);gl.uniform1i(u.green,geo.green);gl.uniform1i(u.distant,0);
  gl.uniform3fv(u.tint,geo.tint||[.55,.52,.43]);
  gl.bindVertexArray(geo.vao);
  for(let i=0;i<9;i++){
   const a=i*Math.PI/4,c=Math.cos(a),s=Math.sin(a);
   this.uniforms(this.scene,{eye:geo.bounds.slice(0,3),tx:geo.bounds[3],ty:geo.bounds[3],
    forward:i===8?[0,0,-1]:[c,s,0],right:[-s,c,0],up:i===8?[1,0,0]:[0,0,1]});
   gl.viewport(i%3*tile,Math.floor(i/3)*tile,tile,tile);
   let offset=0;
   for(const part of geo.parts){
    const tex=part.texture?.gpu;
    gl.uniform3fv(u.foliageGain,part.foliageGain||neutralGain);
    gl.uniform1i(u.textured,!!tex);
    gl.bindTexture(gl.TEXTURE_2D,tex||this.fallback);
    gl.drawElementsInstanced(gl.TRIANGLES,part.count,gl.UNSIGNED_INT,offset,1);
    offset+=part.count*4;
   }
  }
  gl.bindVertexArray(null);gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  gl.deleteFramebuffer(target);gl.deleteRenderbuffer(depth);
  gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.generateMipmap(gl.TEXTURE_2D);
  // Keep tiny, widely spaced silhouettes from bleeding into adjacent tiles.
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAX_LEVEL,3);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  const vertices=[];
  for(const [x,y] of [[-1,-1],[1,-1],[1,1],[-1,1]])vertices.push(x,y,0,0,0,1,(1+x)/2,(1+y)/2);
  const far=this.geometry(new Float32Array(vertices),new Uint32Array([0,1,2,0,2,3]),0,[{count:6,texture:{gpu:texture}}]);
  far.skipShadow=far.distant=true;
  far.bounds=geo.bounds;
  const dispose=far.dispose;
  far.dispose=()=>{dispose();gl.deleteTexture(texture)};
  return far;
 }
 render(frame,pick=null) {
  const gl=this.gl, {u}=this.scene, {camera,objects,ground}=frame;
  const w=gl.drawingBufferWidth,h=gl.drawingBufferHeight;
  this.uniforms(this.scene,camera);
  gl.uniform1i(u.albedo,0);gl.uniform1i(u.gravel,1);gl.uniform1i(u.shadowMap,2);
  gl.activeTexture(gl.TEXTURE1);
  gl.bindTexture(gl.TEXTURE_2D,frame.gravel || this.fallback);
  gl.uniform1i(u.pavement,!!frame.pavement);
  gl.uniform1i(u.joinedGravel,!frame.pavement&&frame.width>0&&ground.some(item=>item.sketchGravel));
  gl.uniform1f(u.shoulder,frame.width);gl.uniform1f(u.blendRadius,frame.continuous&&!frame.pavement?1.:.08);
  gl.uniform4fv(u.brush,frame.brush || [0,0,0,0]);
  gl.uniform1i(u.eraser,frame.eraser);
  gl.uniform3fv(u.lightCentre,camera.eye.map((v,i)=>v+camera.forward[i]*15));
  const draw=(list,shadow=false,single=false)=>{
   gl.activeTexture(gl.TEXTURE0);
   for(const item of list) {
    if(pick&&item.reference)continue;
    if(shadow && (item.kind>=3 || item.skipShadow || item.shadowCount===0))continue;
    gl.bindVertexArray(item.vao);
    gl.uniform1i(u.kind,item.kind);
    gl.uniform1i(u.sketchRoom,!!item.sketchRoom);
    gl.uniform1i(u.distant,!!item.distant);
    if(item.distant)gl.uniform4fv(u.bounds,item.bounds);
    gl.uniform1i(u.green,!!item.green);
    gl.uniform1i(u.highlighted,!!item.highlighted);
    gl.uniform3fv(u.tint,item.tint || [.55,.52,.43]);
    let offset=0;
    for (const part of item.parts) {
     const tex=part.texture?.gpu;
     gl.uniform3fv(u.foliageGain,part.foliageGain||neutralGain);
     gl.uniform1i(u.textured,!!tex);
     gl.bindTexture(gl.TEXTURE_2D,tex || this.fallback);
     const count=single?item.focusCount:shadow?(item.shadowCount??item.count):item.count;
     gl.drawElementsInstanced(gl.TRIANGLES,part.count,gl.UNSIGNED_INT,offset,count);
     offset+=part.count*4;
    }
   }
   gl.bindVertexArray(null);
  };
  gl.activeTexture(gl.TEXTURE2);
  if(!pick) {
   // A sampler must never read the same depth texture we're drawing into.
   gl.bindTexture(gl.TEXTURE_2D,this.blankDepth);
   gl.bindFramebuffer(gl.FRAMEBUFFER,this.shadow);
   gl.viewport(0,0,2048,2048);
   gl.clear(gl.DEPTH_BUFFER_BIT);
   gl.uniform1i(u.pass,1);
   gl.enable(gl.POLYGON_OFFSET_FILL);gl.polygonOffset(1.3,2);
   draw(ground,true);draw(objects,true);
   gl.disable(gl.POLYGON_OFFSET_FILL);
  }
  gl.activeTexture(gl.TEXTURE2);
  gl.bindTexture(gl.TEXTURE_2D,this.depth);
  gl.viewport(0,0,w,h);
  gl.bindFramebuffer(gl.FRAMEBUFFER,pick?this.pick:null);
  let region,radius;
  if(pick) {
   if(w!==this.pickW || h!==this.pickH) {
    for(const [buffer,format,attachment] of [[this.pickColour,gl.RGBA8,gl.COLOR_ATTACHMENT0],[this.pickDepth,gl.DEPTH_COMPONENT24,gl.DEPTH_ATTACHMENT]]) {
     gl.bindRenderbuffer(gl.RENDERBUFFER,buffer);
     gl.renderbufferStorage(gl.RENDERBUFFER,format,w,h);
     gl.framebufferRenderbuffer(gl.FRAMEBUFFER,attachment,gl.RENDERBUFFER,buffer);
    }
    this.pickW=w;this.pickH=h;
   }
   gl.enable(gl.SCISSOR_TEST);
   radius=Math.ceil(3*w/Math.max(1,gl.canvas.clientWidth));
   const x=Math.max(0,pick[0]-radius),y=Math.max(0,pick[1]-radius);
   region=[x,y,Math.min(w,pick[0]+radius+1)-x,Math.min(h,pick[1]+radius+1)-y];
   gl.scissor(...region);
  }
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.uniform1i(u.pass,pick?2:0);
  draw(ground);draw(objects);
  if(pick) {
   const bytes=new Uint8Array(region[2]*region[3]*4);
   gl.readPixels(...region,gl.RGBA,gl.UNSIGNED_BYTE,bytes);
   gl.disable(gl.SCISSOR_TEST);
   gl.bindFramebuffer(gl.FRAMEBUFFER,null);
   return nearestPick(bytes,region[2],pick[0]-region[0],pick[1]-region[1],radius);
  }
  this.uniforms(this.sky,camera);
  gl.drawArrays(gl.TRIANGLES,0,3);
  if(frame.focus.length&&this.stencil){
   // Mask the visible pixels of every selected instance. Screen-space
   // offsets keep edges thin. Reuse depth and foliage cutouts.
   const single=frame.focus;
   gl.useProgram(this.scene.p);
   gl.enable(gl.STENCIL_TEST);
   gl.clear(gl.STENCIL_BUFFER_BIT);
   gl.stencilFunc(gl.ALWAYS,1,255);
   gl.stencilOp(gl.KEEP,gl.KEEP,gl.REPLACE);
   gl.depthMask(false);
   gl.colorMask(false,false,false,false);
   gl.uniform1i(u.pass,3);
   gl.uniform2f(u.outlineOffset,0,0);
   draw(single,false,true);
   gl.colorMask(true,true,true,true);
   gl.stencilFunc(gl.NOTEQUAL,1,255);
   gl.stencilOp(gl.KEEP,gl.KEEP,gl.KEEP);
   const diameter=3.5*w/Math.max(1,gl.canvas.clientWidth);
   for(let i=0;i<8;i++){
    const a=i*Math.PI/4;
    gl.uniform2f(u.outlineOffset,diameter*Math.cos(a)/w,diameter*Math.sin(a)/h);
    draw(single,false,true);
   }
   gl.disable(gl.STENCIL_TEST);
   gl.depthMask(true);
  }
 }
}
