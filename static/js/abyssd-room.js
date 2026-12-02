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
// Painel físico de pesquisa: objeto 3D fixado na parede frontal.
const searchPanel=new THREE.Group();
searchPanel.position.set(0,2.18,-5.72);
room.add(searchPanel);
const panelFrame=new THREE.Mesh(
  new THREE.BoxGeometry(3.85,2.25,.16),
  new THREE.MeshStandardMaterial({color:0x101d2d,metalness:.72,roughness:.34,emissive:0x071a30,emissiveIntensity:.55})
);
searchPanel.add(panelFrame);
const panelScreen=new THREE.Mesh(
  new THREE.PlaneGeometry(3.62,2.02),
  new THREE.MeshBasicMaterial({color:0x071421})
);
panelScreen.position.z=.087;
searchPanel.add(panelScreen);
const panelAccent=new THREE.Mesh(
  new THREE.BoxGeometry(3.5,.018,.025),
  new THREE.MeshBasicMaterial({color:0x318de0})
);
panelAccent.position.set(0,.94,.105);
searchPanel.add(panelAccent);
// Interface gráfica desenhada na textura do próprio objeto 3D.
const panelCanvas=document.createElement("canvas");
panelCanvas.width=1024;panelCanvas.height=576;
const panelCtx=panelCanvas.getContext("2d");
panelCtx.fillStyle="#071421";panelCtx.fillRect(0,0,1024,576);
panelCtx.fillStyle="#68b4ff";panelCtx.font="700 22px Arial";panelCtx.fillText("ABYSSD  /  LINK INSPECTOR",58,78);
panelCtx.fillStyle="#e3efff";panelCtx.font="600 48px Arial";panelCtx.fillText("CONSULTA DE CONTEÚDO",58,176);
panelCtx.fillStyle="#8ba9c8";panelCtx.font="26px Arial";panelCtx.fillText("ANALISE LINKS PUBLICOS EM UM UNICO AMBIENTE",58,228);
panelCtx.strokeStyle="#23486b";panelCtx.lineWidth=2;panelCtx.strokeRect(58,300,908,92);
panelCtx.fillStyle="#9bb8d8";panelCtx.font="25px Arial";panelCtx.fillText("TOQUE PARA ABRIR O TERMINAL",86,357);
panelCtx.fillStyle="#367fbd";panelCtx.fillRect(58,445,908,3);
panelCtx.fillStyle="#6686a8";panelCtx.font="18px Arial";panelCtx.fillText("SYSTEM READY  /  ENVIRONMENT 001",58,493);
const panelTexture=new THREE.CanvasTexture(panelCanvas);
panelTexture.colorSpace=THREE.SRGBColorSpace;
panelScreen.material=new THREE.MeshBasicMaterial({map:panelTexture});

const carouselFrame=new THREE.Group();
carouselFrame.position.set(5.72,2.28,0);
carouselFrame.rotation.y=-Math.PI/2;
room.add(carouselFrame);
const carouselShell=new THREE.Mesh(
  new THREE.BoxGeometry(4.15,2.75,.17),
  new THREE.MeshStandardMaterial({color:0x101d2d,metalness:.72,roughness:.36,emissive:0x071a30,emissiveIntensity:.5})
);
carouselFrame.add(carouselShell);
const carouselSurface=new THREE.Mesh(
  new THREE.PlaneGeometry(3.94,2.54),
  new THREE.MeshBasicMaterial({color:0x071421})
);
carouselSurface.position.z=.091;
carouselFrame.add(carouselSurface);
const carouselHeaderCanvas=document.createElement("canvas");
carouselHeaderCanvas.width=1024;carouselHeaderCanvas.height=660;
const carouselHeaderCtx=carouselHeaderCanvas.getContext("2d");
function drawCarouselHeader(count=0){
  const c=carouselHeaderCtx;
  c.clearRect(0,0,1024,660);
  c.fillStyle="#071421";c.fillRect(0,0,1024,660);
  c.fillStyle="#68b4ff";c.font="700 25px Arial";c.fillText("ABYSSD  /  MEDIA CAROUSEL",54,65);
  c.fillStyle="#e3efff";c.font="600 43px Arial";c.fillText("RESULTADOS ENCONTRADOS",54,132);
  c.fillStyle="#8ba9c8";c.font="25px Arial";c.fillText(count?String(count).padStart(2,"0")+" ITENS DISPONÍVEIS":"AGUARDANDO CONSULTA",56,178);
  c.strokeStyle="#23486b";c.lineWidth=2;c.strokeRect(54,215,916,2);
  c.fillStyle="#6686a8";c.font="18px Arial";c.fillText("SELECIONE UM ITEM PARA EXAMINAR",54,625);
}
drawCarouselHeader();
const carouselTexture=new THREE.CanvasTexture(carouselHeaderCanvas);
carouselTexture.colorSpace=THREE.SRGBColorSpace;
carouselSurface.material=new THREE.MeshBasicMaterial({map:carouselTexture});
const carouselHit=new THREE.Mesh(new THREE.PlaneGeometry(4.15,2.75),new THREE.MeshBasicMaterial({transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));
carouselHit.position.z=.115;carouselFrame.add(carouselHit);
const carouselCards=new THREE.Group();carouselCards.position.set(0,-.02,.13);carouselFrame.add(carouselCards);
const carouselTargets=[];
let carouselItems=[];
let carouselPage=0;
let selectedCarouselItem=null;
function makeCarouselArrow(label,x){
  const group=new THREE.Group();group.position.set(x,-1.08,.17);carouselFrame.add(group);
  const face=new THREE.Mesh(new THREE.BoxGeometry(.34,.25,.035),new THREE.MeshBasicMaterial({color:0x15385a}));
  group.add(face);
  const hit=new THREE.Mesh(new THREE.BoxGeometry(.42,.32,.08),new THREE.MeshBasicMaterial({transparent:true,opacity:0,depthWrite:false}));
  hit.userData.carouselAction=label;group.add(hit);carouselTargets.push(hit);
  const labelCanvas=document.createElement("canvas");labelCanvas.width=128;labelCanvas.height=96;
  const ctx=labelCanvas.getContext("2d");ctx.fillStyle="#a9d4ff";ctx.font="bold 72px Arial";ctx.textAlign="center";ctx.fillText(label==="next"?"›":"‹",64,76);
  const labelTexture=new THREE.CanvasTexture(labelCanvas);labelTexture.colorSpace=THREE.SRGBColorSpace;
  const labelMesh=new THREE.Mesh(new THREE.PlaneGeometry(.22,.18),new THREE.MeshBasicMaterial({map:labelTexture,transparent:true}));
  labelMesh.position.z=.021;group.add(labelMesh);
  return group;
}
const carouselPrev=makeCarouselArrow("prev",-1.72);
const carouselNext=makeCarouselArrow("next",1.72);
function makeCardTexture(item,index){
  const c=document.createElement("canvas");c.width=420;c.height=520;
  const g=c.getContext("2d");
  g.fillStyle="#0b1b2c";g.fillRect(0,0,420,520);
  g.fillStyle="#153656";g.fillRect(0,0,420,310);
  g.fillStyle="#6eb8ff";g.font="700 22px Arial";g.fillText("ABYSSD / "+String(index+1).padStart(2,"0"),22,42);
  g.fillStyle="#dcecff";g.font="600 25px Arial";
  const title=String(item.title||item.description||item.name||"Conteúdo sem título");
  const words=title.split(/\s+/);let line="",y=365,lines=0;
  for(const word of words){const next=line?line+" "+word:word;if(g.measureText(next).width>370){g.fillText(line,22,y);line=word;y+=34;lines++;if(lines>=3)break;}else line=next;}
  if(line&&lines<4)g.fillText(line.slice(0,34),22,y);
  g.fillStyle="#79a4ce";g.font="19px Arial";g.fillText(String(item.platform||"MEDIA").toUpperCase(),22,480);
  const texture=new THREE.CanvasTexture(c);texture.colorSpace=THREE.SRGBColorSpace;
  const thumb=item.thumbnail||item.thumbnail_url||item.thumbnailUrl||item.image||item.cover;
  if(thumb){
    new THREE.TextureLoader().load(thumb,loaded=>{
      loaded.colorSpace=THREE.SRGBColorSpace;
      g.drawImage(loaded.image,0,0,420,310);
      g.fillStyle="rgba(4,12,22,.72)";g.fillRect(0,0,420,65);
      g.fillStyle="#8fc5ff";g.font="700 22px Arial";g.fillText("ABYSSD / "+String(index+1).padStart(2,"0"),22,42);
      texture.needsUpdate=true;
    },undefined,error=>console.warn("[Abyssd] Miniatura indisponível:",error));
  }
  return texture;
}
function clearCarousel(){
  while(carouselCards.children.length){
    const child=carouselCards.children[0];
    carouselCards.remove(child);
    child.traverse(object=>{
      if(object.geometry)object.geometry.dispose();
      if(object.material){
        const materials=Array.isArray(object.material)?object.material:[object.material];
        materials.forEach(material=>{
          if(material.map)material.map.dispose();
          material.dispose();
        });
      }
    });
  }
  carouselTargets.splice(0,carouselTargets.length,...carouselTargets.filter(target=>target.userData.carouselAction));
}
function renderCarouselPage(){
  clearCarousel();
  const start=carouselPage*3;
  const visible=carouselItems.slice(start,start+3);
  visible.forEach((item,index)=>{
    const card=new THREE.Group();
    const x=(index-1)*1.19;
    card.position.set(x,-.22,.04);
    const plane=new THREE.Mesh(
      new THREE.PlaneGeometry(1.02,1.35),
      new THREE.MeshBasicMaterial({map:makeCardTexture(item,start+index)})
    );
    card.add(plane);
    const border=new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.PlaneGeometry(1.05,1.38)),
      new THREE.LineBasicMaterial({color:0x438fce})
    );
    border.position.z=.008;card.add(border);
    const hit=new THREE.Mesh(new THREE.PlaneGeometry(1.08,1.42),new THREE.MeshBasicMaterial({transparent:true,opacity:0,depthWrite:false,side:THREE.DoubleSide}));
    hit.position.z=.015;hit.userData.carouselIndex=start+index;card.add(hit);
    carouselCards.add(card);carouselTargets.push(hit);
  });
  const pageCount=Math.max(1,Math.ceil(carouselItems.length/3));
  carouselPrev.visible=carouselPage>0;
  carouselNext.visible=carouselPage<pageCount-1;
  drawCarouselHeader(carouselItems.length);
  carouselHeaderCtx.fillStyle="#8ba9c8";carouselHeaderCtx.font="20px Arial";
  carouselHeaderCtx.fillText("PÁGINA "+(carouselPage+1)+" / "+pageCount,790,625);
  carouselTexture.needsUpdate=true;
}
function populateCarousel(items){
  carouselItems=Array.isArray(items)?items:[];
  carouselPage=0;
  renderCarouselPage();
}
function selectCarouselItem(index){
  const item=carouselItems[index];
  if(!item)return;
  selectedCarouselItem=item;
  const title=item.title||item.description||item.name||"Conteúdo sem título";
  inspectResult.textContent=[
    "ITEM SELECIONADO · "+String(index+1).padStart(2,"0"),
    "TÍTULO: "+title,
    "PLATAFORMA: "+(item.platform||"Não identificada"),
    "CRIADOR: "+(item.uploader||item.creator||"Não informado"),
    "DURAÇÃO: "+(item.duration_string||item.duration||"Não informada"),
    "",
    "O item foi selecionado no carrossel lateral."
  ].join("\n");
  openTerminal();
}

panelHit.position.z=.11;panelHit.userData.interactive=true;searchPanel.add(panelHit);
const raycaster=new THREE.Raycaster();
const pointer=new THREE.Vector2();
const terminal=document.querySelector("#terminalOverlay");
const terminalClose=document.querySelector("#terminalClose");
const terminalBack=document.querySelector("#terminalBack");
const inspectForm=document.querySelector("#roomInspectForm");
const inspectInput=document.querySelector("#roomInspectUrl");
const inspectResult=document.querySelector("#roomInspectResult");
const inspectSubmit=document.querySelector("#roomInspectSubmit");
const homeCamera=new THREE.Vector3(0,1.68,4.5);
const inspectCamera=new THREE.Vector3(0,2.18,-2.55);
const panelLookAt=new THREE.Vector3(0,2.18,-5.72);
let panelMode="closed";
let cameraDestination=homeCamera.clone();
let cameraLookTarget=new THREE.Vector3(0,1.68,-5.8);
function openTerminal(){
  if(panelMode!=="closed")return;
  panelMode="opening";
  cameraDestination=inspectCamera.clone();
  cameraLookTarget=panelLookAt.clone();
  terminal.classList.add("is-open");
  terminal.setAttribute("aria-hidden","false");
  hint.textContent="TERMINAL DE PESQUISA ABERTO";
  setTimeout(()=>inspectInput?.focus({preventScroll:true}),280);
}
function closeTerminal(){
  panelMode="closing";
  cameraDestination=homeCamera.clone();
  terminal.classList.remove("is-open");
  terminal.setAttribute("aria-hidden","true");
  cameraLookTarget.set(0,1.68,-5.8);
  hint.textContent="USE OS CONTROLES PARA OBSERVAR A SALA E SEUS PAINÉIS";
}
panelHit.userData.onActivate=openTerminal;
canvas.addEventListener("click",event=>{
  if(panelMode!=="closed")return;
  const rect=canvas.getBoundingClientRect();
  pointer.x=((event.clientX-rect.left)/rect.width)*2-1;
  pointer.y=-((event.clientY-rect.top)/rect.height)*2+1;
  raycaster.setFromCamera(pointer,camera);
  if(targetYaw<-.55){
    const cardHit=raycaster.intersectObjects(carouselTargets,false)[0];
    if(cardHit){
      const action=cardHit.object.userData.carouselAction;
      if(action){
        const pageCount=Math.max(1,Math.ceil(carouselItems.length/3));
        carouselPage=Math.max(0,Math.min(pageCount-1,carouselPage+(action==="next"?1:-1)));
        renderCarouselPage();
      }else selectCarouselItem(cardHit.object.userData.carouselIndex);
      return;
    }
  }
  const hit=raycaster.intersectObject(panelHit,false)[0];
  if(hit)openTerminal();
});
terminalClose?.addEventListener("click",closeTerminal);
terminalBack?.addEventListener("click",closeTerminal);
terminal?.addEventListener("click",event=>{if(event.target===terminal)closeTerminal();});
document.addEventListener("keydown",event=>{if(event.key==="Escape"&&panelMode!=="closed")closeTerminal();});
inspectForm?.addEventListener("submit",async event=>{
  event.preventDefault();
  const url=inspectInput.value.trim();
  if(!url)return;
  inspectSubmit.disabled=true;
  inspectResult.textContent="CONSULTANDO CONTEÚDO...\nAGUARDE A RESPOSTA DO ABYSSD CORE.";
  try{
    const response=await fetch("/api/inspect",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Não foi possível consultar esse link.");
    const media=data.media||{};
    const items=Array.isArray(data.items)?data.items:[];
    populateCarousel(items.length?items:[media]);
    const summary=[
      "CONSULTA CONCLUÍDA",
      "PLATAFORMA: "+(media.platform||"Não identificada"),
      "TÍTULO: "+(media.title||media.description||"Sem título informado"),
      "ITENS ENCONTRADOS: "+items.length,
      "",
      items.length?"RESULTADOS CARREGADOS NO CARROSSEL DA PAREDE DIREITA.":"NENHUM ITEM DE COLEÇÃO RETORNADO."
    ];
    inspectResult.textContent=summary.join("\n");
    if(items.length){hint.textContent="RESULTADOS CARREGADOS · SELECIONE DIREITA PARA VISUALIZAR";}
  }catch(error){
    inspectResult.textContent="FALHA NA CONSULTA\n"+(error.message||"Erro inesperado.");
  }finally{
    inspectSubmit.disabled=false;
  }
});

// A câmera permanece fixa. Os controles alternam entre três pontos de visão.
let yaw=0;
let targetYaw=0;
const viewButtons=[...document.querySelectorAll("[data-view]")];
const viewAngles={left:0.78,center:0,right:-0.92};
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
  if(panelMode==="closed"){
    yaw+=(targetYaw-yaw)*0.085;
    camera.position.copy(homeCamera);
    camera.rotation.set(0,yaw,0,"YXZ");
  }else{
    camera.position.lerp(cameraDestination,.085);
    camera.lookAt(cameraLookTarget);
    if(panelMode==="opening"&&camera.position.distanceTo(inspectCamera)<.045)panelMode="open";
    if(panelMode==="closing"&&camera.position.distanceTo(homeCamera)<.045){panelMode="closed";yaw=targetYaw;camera.position.copy(homeCamera);camera.rotation.set(0,yaw,0,"YXZ");}
  }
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
