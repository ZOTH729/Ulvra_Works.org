const appShell = document.querySelector(".app-shell");
const source = document.querySelector(".main-content");
const welcome = document.querySelector("#search");
const results = document.querySelector("#resultsSection");
const selected = document.querySelector("#selectedSection");
const creator = document.querySelector("#creatorSection");
const preview = document.querySelector("#previewSection");

if (!appShell || !source || !welcome || !results || !selected || !creator || !preview) {
  throw new Error("A estrutura principal do Abyssd não foi encontrada.");
}

// O ambiente usa CSS 3D: não precisa de WebGL nem de bibliotecas externas.
const room = document.createElement("section");
room.className = "abyssd-room";
room.id = "abyssdRoom";
room.setAttribute("aria-label", "Ambiente 3D do Abyssd");

const perspective = document.createElement("div");
perspective.className = "abyssd-room-perspective";
const world = document.createElement("div");
world.className = "abyssd-room-world";

const front = document.createElement("section");
front.className = "abyssd-room-wall room-front";
front.setAttribute("aria-label", "Painel de consulta");

const back = document.createElement("section");
back.className = "abyssd-room-wall room-back";
back.setAttribute("aria-label", "Painel de resultados");

const frontPanel = document.createElement("div");
frontPanel.className = "abyssd-room-panel room-query-panel";
const backPanel = document.createElement("div");
backPanel.className = "abyssd-room-panel room-results-panel";

const frontHeader = document.createElement("div");
frontHeader.className = "abyssd-room-panel-heading";
frontHeader.innerHTML = '<span class="room-brand-mark">a</span><div><strong>ABYSSD<span>.</span>IO</strong><small>LINK ANALYSIS TERMINAL</small></div>';

const backHeader = document.createElement("div");
backHeader.className = "abyssd-room-panel-heading";
backHeader.innerHTML = '<div><strong>ABYSSD<span>.</span>IO</strong><small>MEDIA RESULTS</small></div>';
const returnButton = document.createElement("button");
returnButton.type = "button";
returnButton.className = "room-return-button";
returnButton.textContent = "↶ Voltar à consulta";
returnButton.addEventListener("click", () => rotateTo(0));
backHeader.append(returnButton);

const backContent = document.createElement("div");
backContent.className = "abyssd-room-results-content";

frontPanel.append(frontHeader, welcome);
backPanel.append(backHeader, backContent);
backContent.append(results, selected, creator, preview);
front.append(frontPanel);
back.append(backPanel);
world.append(front, back);
perspective.append(world);
room.append(perspective);
appShell.append(room);

// O conteúdo funcional original é movido, não duplicado. Os IDs e listeners continuam válidos.
source.querySelector(".topbar")?.remove();
source.querySelector(".footer")?.remove();
source.style.display = "none";
welcome.querySelector("#abyssd3d")?.remove();
document.querySelector("#musicToggle")?.classList.add("room-hidden-control");

let rotated = false;
let hasRevealedResults = false;
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function rotateTo(degrees) {
  room.style.setProperty("--room-yaw", degrees + "deg");
  rotated = degrees !== 0;
  room.classList.toggle("is-facing-results", rotated);
  if (rotated) {
    back.setAttribute("aria-hidden", "false");
    front.setAttribute("aria-hidden", "true");
  } else {
    back.setAttribute("aria-hidden", "true");
    front.setAttribute("aria-hidden", "false");
  }
}

function updateResultsState() {
  const ready = [results, selected, creator, preview].some((section) => !section.hidden);
  back.classList.toggle("has-content", ready);
  if (ready && !hasRevealedResults) {
    hasRevealedResults = true;
    room.classList.add("has-results");
    window.setTimeout(() => rotateTo(180), reducedMotion ? 0 : 220);
  }
  if (!ready) {
    hasRevealedResults = false;
    room.classList.remove("has-results");
  }
}

const observer = new MutationObserver(updateResultsState);
[results, selected, creator, preview].forEach((section) => {
  observer.observe(section, { attributes: true, attributeFilter: ["hidden"], childList: true, subtree: true });
});

const inspectButton = document.querySelector("#inspectButton");
inspectButton?.addEventListener("click", () => {
  rotateTo(0);
  hasRevealedResults = false;
  room.classList.remove("has-results");
  [results, selected, creator, preview].forEach((section) => { section.hidden = true; });
  const status = document.querySelector("#roomQueryStatus");
  if (status) status.textContent = "ANALISANDO LINK...";
}, true);

inspectButton?.addEventListener("click", () => {
  const status = document.querySelector("#roomQueryStatus");
  if (status) {
    status.textContent = "AGUARDANDO RESPOSTA...";
    window.setTimeout(() => {
      if (!document.querySelector("#selectedSection")?.hidden || !document.querySelector("#resultsSection")?.hidden) {
        status.textContent = "ANÁLISE CONCLUÍDA";
      } else {
        status.textContent = "PRONTO PARA NOVA CONSULTA";
      }
    }, 900);
  }
});

const queryStatus = document.createElement("div");
queryStatus.className = "room-query-status";
queryStatus.id = "roomQueryStatus";
queryStatus.textContent = "SISTEMA PRONTO";
frontPanel.append(queryStatus);

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && rotated) rotateTo(0);
});

rotateTo(0);
updateResultsState();
