const canvas=document.querySelector("#roomCanvas");
const status=document.querySelector("#roomStatus");
const hint=document.querySelector("#roomHint");
function setStatus(message){if(status)status.textContent=message;}
async function loadThree(){
  const sources=[
    "https://cdn.jsdelivr.net/npm/three@0.180.0/build/three.module.js",
    "https://unpkg.com/three@0.180.0/build/three.module.js"
  ];
  let lastError;
  for(const source of sources){
    try{return await import(source);}
    catch(error){lastError=error;console.warn("[Abyssd] Falha ao carregar Three.js:",source,error);}
  }
  throw lastError||new Error("Não foi possível carregar o Three.js.");
}
async function startRoom(){
try{
setStatus("LOADING 3D ENGINE");
const THREE=await loadThree();
if(!canvas) throw new Error("Canvas 3D não encontrado.");
const scene=new THREE.Scene();
scene.background=new THREE.Color(0x070b13);
scene.fog=new THREE.FogExp2(0x070b13,.025);
const camera=new THREE.PerspectiveCamera(74,innerWidth/innerHeight,.08,90);
camera.position.set(0,1.68,4.5);camera.rotation.order="YXZ";
const renderer=new THREE.WebGLRenderer({canvas,antialias:devicePixelRatio<2,powerPreference:"high-performance"});
renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.5));renderer.setSize(innerWidth,innerHeight);
renderer.outputColorSpace=THREE.SRGBColorSpace;renderer.toneMapping=THREE.ACESFilmicToneMapping;renderer.toneMappingExposure=.82;
const room=new THREE.Group();scene.add(room);
const mat={
floor:new THREE.MeshStandardMaterial({color:0x0a111d,roughness:.88,metalness:.18}),
ceiling:new THREE.MeshStandardMaterial({color:0x080e18,roughness:.94,metalness:.08}),
wall:new THREE.MeshStandardMaterial({color:0x0d1726,roughness:.91,metalness:.12}),
side:new THREE.MeshStandardMaterial({color:0x0a1422,roughness:.9,metalness:.12}),
trim:new THREE.MeshStandardMaterial({color:0x14243a,roughness:.58,metalness:.42}),
glow:new THREE.MeshBasicMaterial({color:0x2369ad})};
const W=12,H=5.6,D=12,hw=W/2,hd=D/2;
function box(w,h,d,m,x,y,z){const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),m);o.position.set(x,y,z);o.receiveShadow=true;room.add(o);return o;}
box(W,.22,D,mat.floor,0,-.11,0);box(W,.18,D,mat.ceiling,0,H+.09,0);
box(W,H,.2,mat.wall,0,H/2,-hd);box(W,H,.2,mat.wall,0,H/2,hd);
box(.2,H,D,mat.side,-hw,H/2,0);box(.2,H,D,mat.side,hw,H/2,0);
// Frisos estruturais discretos, sem painéis ou mobiliário.
box(W-.25,.045,.045,mat.trim,0,.12,-hd+.13);box(W-.25,.045,.045,mat.trim,0,.12,hd-.13);
box(.045,.045,D-.25,mat.trim,-hw+.13,.12,0);box(.045,.045,D-.25,mat.trim,hw-.13,.12,0);
const grid=new THREE.GridHelper(W,24,0x1b3b5e,0x14283e);grid.position.y=.008;grid.material.transparent=true;grid.material.opacity=.19;room.add(grid);
scene.add(new THREE.HemisphereLight(0x294568,0x03060b,.42),new THREE.AmbientLight(0x7895b8,.12));
const front=new THREE.PointLight(0x2679d4,34,10,2);front.position.set(0,3.8,-5.45);scene.add(front);
const left=new THREE.PointLight(0x123e75,17,8,2);left.position.set(-5.1,2.7,-1.8);scene.add(left);
const right=new THREE.PointLight(0x174d87,12,7,2);right.position.set(5.1,2.2,1.2);scene.add(right);
function strip(w,h,d,x,y,z){const o=new THREE.Mesh(new THREE.BoxGeometry(w,h,d),mat.glow);o.position.set(x,y,z);room.add(o);}
strip(2.4,.018,.035,0,4.92,-5.86);strip(.025,1.7,.025,-5.86,2.7,-3.6);strip(.025,1.7,.025,5.86,2.7,3.6);
let yaw=0,pitch=0,locked=false,dragging=false,lastX=0,lastY=0;
const touch=matchMedia("(pointer:coarse)").matches;
const keys=new Set(),speed=3;
function look(dx,dy){yaw-=dx*.0022;pitch=THREE.MathUtils.clamp(pitch-dy*.0022,-1.12,1.12);camera.rotation.set(pitch,yaw,0,"YXZ");}
canvas.addEventListener("click",()=>{if(!touch&&!locked)canvas.requestPointerLock?.();});
document.addEventListener("pointerlockchange",()=>{locked=document.pointerLockElement===canvas;hint.textContent=locked?"WASD PARA SE MOVER · MOUSE PARA OLHAR · ESC PARA LIBERAR":"CLIQUE PARA CAPTURAR O MOUSE · WASD PARA SE MOVER · ESC PARA LIBERAR";});
canvas.addEventListener("pointerdown",e=>{if(touch){dragging=true;lastX=e.clientX;lastY=e.clientY;canvas.setPointerCapture?.(e.pointerId);}});
canvas.addEventListener("pointermove",e=>{if(touch&&dragging){look(e.clientX-lastX,e.clientY-lastY);lastX=e.clientX;lastY=e.clientY;}});
canvas.addEventListener("pointerup",()=>dragging=false);canvas.addEventListener("pointercancel",()=>dragging=false);
document.addEventListener("mousemove",e=>{if(locked)look(e.movementX,e.movementY);});
document.addEventListener("keydown",e=>{if(["KeyW","KeyA","KeyS","KeyD"].includes(e.code)){keys.add(e.code);e.preventDefault();}});
document.addEventListener("keyup",e=>keys.delete(e.code));window.addEventListener("blur",()=>keys.clear());
const clock=new THREE.Clock(),forward=new THREE.Vector3(),rightVec=new THREE.Vector3(),move=new THREE.Vector3();
function animate(){requestAnimationFrame(animate);const dt=Math.min(clock.getDelta(),.04);move.set(0,0,0);
if(keys.has("KeyW"))move.z-=1;if(keys.has("KeyS"))move.z+=1;if(keys.has("KeyA"))move.x-=1;if(keys.has("KeyD"))move.x+=1;
if(move.lengthSq()){move.normalize().multiplyScalar(speed*dt);forward.set(-Math.sin(yaw),0,-Math.cos(yaw));rightVec.set(Math.cos(yaw),0,-Math.sin(yaw));camera.position.addScaledVector(forward,-move.z);camera.position.addScaledVector(rightVec,move.x);}
camera.position.x=THREE.MathUtils.clamp(camera.position.x,-hw+.48,hw-.48);camera.position.z=THREE.MathUtils.clamp(camera.position.z,-hd+.48,hd-.48);camera.position.y=1.68;
renderer.render(scene,camera);}
animate();
window.addEventListener("resize",()=>{camera.aspect=innerWidth/innerHeight;camera.updateProjectionMatrix();renderer.setPixelRatio(Math.min(devicePixelRatio||1,1.5));renderer.setSize(innerWidth,innerHeight);});
setStatus("WEBGL / ROOM READY");
}catch(error){
  console.error("[Abyssd] Falha na inicialização da sala:",error);
  const detail=error&&error.message?error.message:String(error);
  setStatus("ROOM ERROR: "+detail.slice(0,110));
  if(hint)hint.textContent="FALHA AO INICIAR O AMBIENTE 3D · ABRA O CONSOLE (F12)";
}
}
startRoom();
