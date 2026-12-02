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
// A câmera permanece fixa. Os controles alternam entre três pontos de visão.
let yaw=0;
let targetYaw=0;
const viewButtons=[...document.querySelectorAll("[data-view]")];
const viewAngles={left:0.78,center:0,right:-0.78};
viewButtons.forEach(button=>{
  button.addEventListener("click",()=>{
    const view=button.dataset.view;
    if(!(view in viewAngles))return;
    targetYaw=viewAngles[view];
    viewButtons.forEach(item=>{
      const active=item===button;
      item.classList.toggle("is-active",active);
      item.setAttribute("aria-pressed",String(active));
    });
  });
});
const clock=new THREE.Clock();
function animate(){requestAnimationFrame(animate);clock.getDelta();
  // Interpolação angular para movimentos suaves entre esquerda, centro e direita.
  yaw+=(targetYaw-yaw)*0.085;
  camera.position.set(0,1.68,4.5);
  camera.rotation.set(0,yaw,0,"YXZ");
  renderer.render(scene,camera);
}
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
