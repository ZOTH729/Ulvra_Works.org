import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";

const canvas = document.querySelector("#abyssd3d");
const sceneRoot = document.querySelector(".welcome-section");
if (!canvas || !sceneRoot) throw new Error("Abyssd 3D scene container not found.");

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const coarsePointer = window.matchMedia("(pointer: coarse)").matches;
const renderer = new THREE.WebGLRenderer({
  canvas,
  alpha: true,
  antialias: !coarsePointer,
  powerPreference: "low-power"
});

renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
renderer.setClearColor(0x000000, 0);
renderer.outputColorSpace = THREE.SRGBColorSpace;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
camera.position.set(0, 0, 8);

const group = new THREE.Group();
scene.add(group);

const coreGeometry = new THREE.IcosahedronGeometry(1.45, 2);
const coreMaterial = new THREE.MeshStandardMaterial({
  color: 0x8055df,
  roughness: 0.32,
  metalness: 0.58,
  flatShading: true,
  emissive: 0x241044,
  emissiveIntensity: 0.65
});
const core = new THREE.Mesh(coreGeometry, coreMaterial);
group.add(core);

const wire = new THREE.Mesh(
  new THREE.IcosahedronGeometry(1.53, 1),
  new THREE.MeshBasicMaterial({
    color: 0xc5a8ff,
    wireframe: true,
    transparent: true,
    opacity: 0.24
  })
);
group.add(wire);

const ringMaterial = new THREE.MeshStandardMaterial({
  color: 0x9d7aff,
  roughness: 0.28,
  metalness: 0.75,
  emissive: 0x3a1765,
  emissiveIntensity: 0.35
});
const ring = new THREE.Mesh(new THREE.TorusGeometry(2.05, 0.025, 8, 100), ringMaterial);
ring.rotation.set(1.05, 0.35, -0.32);
group.add(ring);

const ringTwo = new THREE.Mesh(
  new THREE.TorusGeometry(2.35, 0.012, 6, 100),
  new THREE.MeshBasicMaterial({ color: 0x8060ce, transparent: true, opacity: 0.48 })
);
ringTwo.rotation.set(0.3, 1.1, 0.6);
group.add(ringTwo);

const particleCount = coarsePointer ? 34 : 68;
const particlePositions = new Float32Array(particleCount * 3);
for (let i = 0; i < particleCount; i++) {
  const radius = 2.3 + Math.random() * 2.2;
  const angle = Math.random() * Math.PI * 2;
  particlePositions[i * 3] = Math.cos(angle) * radius;
  particlePositions[i * 3 + 1] = (Math.random() - 0.5) * 4.8;
  particlePositions[i * 3 + 2] = (Math.random() - 0.5) * 2.4;
}
const particleGeometry = new THREE.BufferGeometry();
particleGeometry.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
const particles = new THREE.Points(
  particleGeometry,
  new THREE.PointsMaterial({ color: 0xb9a0ff, size: 0.025, transparent: true, opacity: 0.72 })
);
scene.add(particles);

scene.add(new THREE.AmbientLight(0xbba5ff, 1.45));
const keyLight = new THREE.PointLight(0xffffff, 32, 18);
keyLight.position.set(3, 3, 5);
scene.add(keyLight);
const purpleLight = new THREE.PointLight(0x8751ff, 24, 12);
purpleLight.position.set(-3, -2, 2);
scene.add(purpleLight);

let width = 1;
let height = 1;
let targetX = 0;
let targetY = 0;
let frame = 0;
let visible = true;
let lastFrame = 0;

function resize() {
  const rect = canvas.getBoundingClientRect();
  width = Math.max(1, rect.width);
  height = Math.max(1, rect.height);
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
const resizeObserver = new ResizeObserver(resize);
resizeObserver.observe(canvas);
resize();

if (!reduceMotion && !coarsePointer) {
  sceneRoot.addEventListener("pointermove", (event) => {
    const rect = sceneRoot.getBoundingClientRect();
    targetX = ((event.clientX - rect.left) / rect.width - 0.5) * 0.22;
    targetY = ((event.clientY - rect.top) / rect.height - 0.5) * 0.16;
  }, { passive: true });
  sceneRoot.addEventListener("pointerleave", () => {
    targetX = 0;
    targetY = 0;
  }, { passive: true });
}

const visibilityObserver = new IntersectionObserver(([entry]) => {
  visible = entry.isIntersecting;
  if (visible && !reduceMotion) animate(performance.now());
});
visibilityObserver.observe(sceneRoot);

function render() {
  renderer.render(scene, camera);
}
function animate(now) {
  if (!visible || document.hidden) return;
  frame = requestAnimationFrame(animate);
  if (now - lastFrame < 32) return;
  lastFrame = now;
  if (!reduceMotion) {
    group.rotation.y += 0.0028;
    group.rotation.x += 0.0008;
    ring.rotation.z += 0.0018;
    ringTwo.rotation.y -= 0.0012;
    particles.rotation.y += 0.00035;
    group.position.y = Math.sin(now * 0.00055) * 0.08;
    group.rotation.y += (targetX - group.rotation.y * 0.03) * 0.012;
    group.rotation.x += (targetY - group.rotation.x * 0.03) * 0.012;
  }
  render();
}

if (reduceMotion) render();
else animate(performance.now());

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && visible && !reduceMotion) {
    cancelAnimationFrame(frame);
    lastFrame = 0;
    animate(performance.now());
  }
});
