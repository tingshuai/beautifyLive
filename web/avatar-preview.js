import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const canvas = document.querySelector("#avatar-canvas");
const stage = document.querySelector("#stage");
const state = document.querySelector("#load-state");
const selector = document.querySelector("#action-select");
const playButton = document.querySelector("#play-action");
const idleButton = document.querySelector("#idle-action");
const activeLabel = document.querySelector("#active-action");
const controllerSync = document.querySelector("#controller-sync");
const errorPanel = document.querySelector("#error-panel");
const labels = new Map([...selector.options].map(option => [option.value, option.textContent]));

let mixer;
let activeAction;
let animationActions = new Map();
let renderer;
let resizeObserver;
let actionsLoaded = false;
let controllerTimer;
let controllerPollActive = false;
let lastControllerAction = null;
const controllerClipMap = new Map([["idle", "Idle"], ["wave", "Wave"], ["dance_a", "Dance"]]);

function showError(message) {
  errorPanel.hidden = false;
  errorPanel.textContent = message;
  state.textContent = "动作文件加载失败";
}

function setAction(name) {
  const next = animationActions.get(name);
  if (!next) return;
  const oneShot = name === "Fall down";
  next.reset();
  next.enabled = true;
  next.setLoop(oneShot ? THREE.LoopOnce : THREE.LoopRepeat, oneShot ? 1 : Infinity);
  next.clampWhenFinished = oneShot;
  next.fadeIn(0.24).play();
  if (activeAction && activeAction !== next) activeAction.fadeOut(0.24);
  activeAction = next;
  activeLabel.textContent = labels.get(name) || name;
  selector.value = name;
}

function resize() {
  if (!renderer) return;
  const width = Math.max(1, stage.clientWidth);
  const height = Math.max(1, stage.clientHeight);
  renderer.setSize(width, height, false);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.camera.aspect = width / height;
  renderer.camera.updateProjectionMatrix();
}

async function pollControllerAction() {
  if (!controllerSync.checked || controllerPollActive) return;
  controllerPollActive = true;
  try {
    const response = await fetch("/api/status", { cache: "no-store" });
    if (!response.ok) throw new Error(`status request returned ${response.status}`);
    const status = await response.json();
    const action = status.current_action || "idle";
    if (action === lastControllerAction) return;
    lastControllerAction = action;
    const clip = controllerClipMap.get(action);
    if (clip) {
      setAction(clip);
      const displayName = { idle: "待机", wave: "挥手", dance_a: "舞蹈 A" }[action];
      state.textContent = `控制台联动 · ${displayName}`;
    } else {
      state.textContent = `控制台动作「${action}」暂无对应素材 · 保持当前画面`;
    }
  } catch (error) {
    state.textContent = "控制台状态暂不可用 · 保持当前画面";
  } finally {
    controllerPollActive = false;
  }
}

function setControllerSync(enabled) {
  selector.disabled = enabled || !actionsLoaded;
  playButton.disabled = enabled || !actionsLoaded;
  idleButton.disabled = enabled || !actionsLoaded;
  if (enabled) {
    pollControllerAction();
    controllerTimer = window.setInterval(pollControllerAction, 500);
  } else {
    window.clearInterval(controllerTimer);
    controllerTimer = undefined;
    lastControllerAction = null;
    if (actionsLoaded) state.textContent = `动作文件已加载 · ${animationActions.size} 个动作`;
  }
}

try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x24222c);
  const camera = new THREE.PerspectiveCamera(33, 1, 0.1, 100);
  camera.position.set(0, 1.05, 3.35);
  renderer.camera = camera;
  scene.add(new THREE.HemisphereLight(0xf4ecff, 0x302b38, 2.15));
  const keyLight = new THREE.DirectionalLight(0xffead6, 3.3);
  keyLight.position.set(-2.2, 4.5, 3.2);
  scene.add(keyLight);
  const rimLight = new THREE.DirectionalLight(0xbca5ff, 2.1);
  rimLight.position.set(2.8, 2.4, -2.4);
  scene.add(rimLight);

  const floor = new THREE.Mesh(
    new THREE.CircleGeometry(2.3, 64),
    new THREE.MeshStandardMaterial({ color: 0x37333f, roughness: 0.92, metalness: 0.02 }),
  );
  floor.rotation.x = -Math.PI / 2;
  floor.position.y = 0.005;
  scene.add(floor);
  const grid = new THREE.GridHelper(6, 24, 0x756687, 0x48434f);
  grid.position.y = 0.01;
  grid.material.transparent = true;
  grid.material.opacity = 0.28;
  scene.add(grid);

  const controls = new OrbitControls(camera, canvas);
  controls.target.set(0, 0.9, 0);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.minDistance = 1.7;
  controls.maxDistance = 6.5;
  controls.maxPolarAngle = Math.PI * 0.91;
  controls.update();

  const clock = new THREE.Clock();
  function frame() {
    requestAnimationFrame(frame);
    const delta = Math.min(clock.getDelta(), 0.05);
    mixer?.update(delta);
    controls.update();
    renderer.render(scene, camera);
  }
  frame();
  resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(stage);
  resize();

  new GLTFLoader().load("/assets/actions/evonx/evonx-blank-12-animations.glb", gltf => {
    const model = gltf.scene;
    scene.add(model);
    const box = new THREE.Box3().setFromObject(model);
    const center = box.getCenter(new THREE.Vector3());
    model.position.x -= center.x;
    model.position.z -= center.z;
    model.position.y -= box.min.y;
    mixer = new THREE.AnimationMixer(model);
    animationActions = new Map(gltf.animations.map(clip => [clip.name, mixer.clipAction(clip)]));
    actionsLoaded = true;
    controllerSync.disabled = false;
    selector.disabled = controllerSync.checked;
    playButton.disabled = controllerSync.checked;
    idleButton.disabled = controllerSync.checked;
    state.textContent = `动作文件已加载 · ${gltf.animations.length} 个动作`;
    setAction("Idle");
  }, undefined, error => {
    console.error("Unable to load CC0 motion sample", error);
    showError("本地动作文件未能加载。请确认静态文件服务正常，并检查浏览器是否允许 WebGL。");
  });

  selector.addEventListener("change", () => setAction(selector.value));
  playButton.addEventListener("click", () => setAction(selector.value));
  idleButton.addEventListener("click", () => setAction("Idle"));
  controllerSync.addEventListener("change", () => setControllerSync(controllerSync.checked));
} catch (error) {
  console.error("Unable to initialize the 3D action preview", error);
  showError("当前浏览器无法启动 WebGL 动作预览。请更新浏览器或检查显卡加速设置。");
}

window.addEventListener("beforeunload", () => {
  resizeObserver?.disconnect();
  window.clearInterval(controllerTimer);
}, { once: true });
