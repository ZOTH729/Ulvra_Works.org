const $ = (s) => document.querySelector(s);
const state = { selected: null, pollTimer: null };
function toast(message) {
  const node = document.createElement("div");
  node.className = "toast";
  node.textContent = message;
  $("#toastRegion").append(node);
  setTimeout(() => node.remove(), 4200);
}
function duration(value) {
  if (!Number.isFinite(Number(value))) return "";
  const n = Math.max(0, Number(value)), h = Math.floor(n / 3600);
  const m = Math.floor((n % 3600) / 60), s = Math.floor(n % 60);
  return h ? h + ":" + String(m).padStart(2,"0") + ":" + String(s).padStart(2,"0") : m + ":" + String(s).padStart(2,"0");
}
function imageUrl(value) { return value && /^https?:\/\//i.test(value) ? value : ""; }
async function api(path, options) {
  const response = await fetch(path, Object.assign({
    headers: { "Content-Type": "application/json" }
  }, options || {}));
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Não foi possível concluir a solicitação.");
  return data;
}
function mediaCard(media) {
  const card = document.createElement("article");
  card.className = "media-card";
  const cover = document.createElement("div"); cover.className = "media-cover";
  const img = document.createElement("img"); img.loading = "lazy"; img.alt = "";
  img.src = imageUrl(media.thumbnail);
  img.onerror = () => { img.style.display = "none"; };
  cover.append(img);
  if (media.duration) {
    const time = document.createElement("span"); time.className = "cover-duration";
    time.textContent = duration(media.duration); cover.append(time);
  }
  const title = document.createElement("h3"); title.textContent = media.title || "Sem título";
  const channel = document.createElement("p"); channel.textContent = media.uploader || "Canal desconhecido";
  card.append(cover, title, channel);
  card.addEventListener("click", () => selectMedia(media));
  return card;
}
async function search(query) {
  $("#resultsSection").hidden = false;
  $("#resultsGrid").replaceChildren();
  $("#resultsTitle").textContent = "Pesquisando...";
  $("#resultCount").textContent = "";
  try {
    const data = await api("/api/search?q=" + encodeURIComponent(query));
    $("#resultsTitle").textContent = "Resultados";
    $("#resultCount").textContent = data.results.length + " encontrados";
    if (!data.results.length) {
      $("#resultsGrid").innerHTML = '<div class="empty-state"><strong>Nenhum resultado encontrado</strong><p>Tente outro termo de pesquisa.</p></div>';
      return;
    }
    data.results.forEach((item) => $("#resultsGrid").append(mediaCard(item)));
    $("#resultsSection").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    $("#resultsTitle").textContent = "Pesquisa indisponível";
    toast(error.message);
  }
}
$("#searchForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const query = $("#searchInput").value.trim();
  if (query.length < 2) return toast("Digite pelo menos 2 caracteres.");
  $("#urlInput").value = "";
  search(query);
});
$("#inspectButton").addEventListener("click", async () => {
  const url = $("#urlInput").value.trim();
  if (!url) return toast("Cole um link primeiro.");
  const button = $("#inspectButton");
  button.disabled = true; button.textContent = "Analisando...";
  try {
    const data = await api("/api/inspect", { method: "POST", body: JSON.stringify({ url: url }) });
    selectMedia(data.media);
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.textContent = "Analisar link"; }
});
function selectMedia(media) {
  state.selected = media;
  $("#selectedSection").hidden = false;
  const container = $("#selectedCard"); container.replaceChildren();
  const image = document.createElement("img"); image.className = "selected-cover"; image.alt = "";
  image.src = imageUrl(media.thumbnail); image.onerror = () => { image.style.display = "none"; };
  const info = document.createElement("div"); info.className = "selected-info";
  const title = document.createElement("h3"); title.textContent = media.title || "Sem título";
  const meta = document.createElement("p");
  meta.textContent = [media.uploader, duration(media.duration)].filter(Boolean).join(" · ");
  const controls = document.createElement("div"); controls.className = "download-controls";
  controls.innerHTML = '<label class="control-field">Tipo de mídia<select id="mediaType"><option value="video">Vídeo</option><option value="audio">Áudio</option></select></label><label class="control-field" id="qualityField">Qualidade<select id="quality"><option value="best">Melhor disponível</option></select></label><label class="control-field" id="audioField" hidden>Formato de áudio<select id="audioFormat"><option>mp3</option><option>m4a</option><option>opus</option><option>flac</option><option>wav</option></select></label><button class="primary-button" id="startDownload" type="button">Processar download</button>';
  info.append(title, meta, controls); container.append(image, info);
  (media.heights || [1080,720,480,360]).forEach((height) => {
    const option = document.createElement("option"); option.value = String(height);
    option.textContent = height + "p"; $("#quality").append(option);
  });
  $("#mediaType").addEventListener("change", updateControls);
  $("#startDownload").addEventListener("click", startDownload);
  updateControls();
  $("#selectedSection").scrollIntoView({ behavior: "smooth", block: "start" });
}
function updateControls() {
  const audio = $("#mediaType").value === "audio";
  $("#qualityField").hidden = audio; $("#audioField").hidden = !audio;
}
async function startDownload() {
  const media = state.selected;
  if (!media || !media.url) return toast("Não foi possível identificar a URL desse conteúdo.");
  const button = $("#startDownload");
  button.disabled = true; button.textContent = "Enviando...";
  try {
    const data = await api("/api/download", {
      method: "POST",
      body: JSON.stringify({
        url: media.url, title: media.title, thumbnail: media.thumbnail,
        duration: media.duration, uploader: media.uploader,
        media_type: $("#mediaType").value, quality: $("#quality").value,
        audio_format: $("#audioFormat").value
      })
    });
    renderJob(data.job); pollJob(data.job.id); loadHistory();
  } catch (error) {
    toast(error.message); button.disabled = false; button.textContent = "Processar download";
  }
}
function renderJob(job) {
  let panel = $("#jobProgress");
  if (!panel) {
    panel = document.createElement("div"); panel.id = "jobProgress"; panel.className = "job-progress";
    panel.innerHTML = '<div class="progress-line"><span></span></div><div class="job-status"></div>';
    $("#selectedCard .selected-info").append(panel);
  }
  panel.querySelector(".progress-line span").style.width = (job.progress || 0) + "%";
  panel.querySelector(".job-status").textContent =
    job.status === "completed" ? "Pronto para baixar." :
    job.status === "failed" ? (job.error || "O processamento falhou.") :
    "Processando no servidor · " + (job.progress || 0) + "%";
  const button = $("#startDownload");
  let downloadButton = panel.querySelector(".download-ready-button");

  if (job.status === "completed") {
    button.disabled = false;
    button.textContent = "Processar novamente";
    button.onclick = startDownload;

    if (!downloadButton) {
      downloadButton = document.createElement("button");
      downloadButton.type = "button";
      downloadButton.className = "download-ready-button";
      downloadButton.textContent = "Baixar arquivo";
      panel.append(downloadButton);
    }
    downloadButton.onclick = () => {
      window.location.href = "/api/file/" + encodeURIComponent(job.id);
    };
    downloadButton.hidden = false;
  } else {
    if (downloadButton) downloadButton.remove();

    if (job.status === "failed" || job.status === "expired") {
      button.disabled = false;
      button.textContent = "Tentar novamente";
      button.onclick = startDownload;
    } else {
      button.disabled = true;
      button.textContent = "Processando...";
      button.onclick = null;
    }
  }
}
function pollJob(id) {
  if (state.pollTimer) clearInterval(state.pollTimer);
  const poll = async () => {
    try {
      const data = await api("/api/status/" + encodeURIComponent(id));
      renderJob(data.job);
      if (["completed","failed","expired"].includes(data.job.status)) {
        clearInterval(state.pollTimer); state.pollTimer = null; loadHistory();
      }
    } catch (error) {
      clearInterval(state.pollTimer); state.pollTimer = null; toast(error.message);
    }
  };
  poll(); state.pollTimer = setInterval(poll, 1400);
}
function renderHistory(items) {
  const grid = $("#historyGrid"); grid.replaceChildren();
  if (!items.length) {
    grid.innerHTML = '<div class="empty-state"><span class="empty-icon">▤</span><strong>Nada por aqui ainda</strong><p>Os conteúdos que você processar aparecerão nesta área.</p></div>';
    return;
  }
  items.forEach((item) => {
    const card = document.createElement("article"); card.className = "history-card";
    const img = document.createElement("img"); img.loading = "lazy"; img.alt = "";
    img.src = imageUrl(item.thumbnail); img.onerror = () => { img.style.display = "none"; };
    const copy = document.createElement("div"); copy.className = "history-copy";
    const title = document.createElement("strong"); title.textContent = item.title || "Mídia";
    const status = document.createElement("span");
    const labels = { queued:"Na fila", processing:"Processando", completed:"Concluído · arquivo disponível", failed:"Falhou", expired:"Expirado" };
    status.textContent = labels[item.status] || item.status;
    copy.append(title,status); card.append(img,copy); grid.append(card);
  });
}
async function loadHistory() {
  try { const data = await api("/api/history"); renderHistory(data.items || []); } catch (_) {}
}
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("abyssd-theme", theme);
  const light = theme === "light";
  $("#themeLabel").textContent = light ? "Modo escuro" : "Modo claro";
  $("#themeIcon").textContent = light ? "◐" : "☼";
  document.querySelector('meta[name="theme-color"]').content = light ? "#f5f5f7" : "#101014";
}
setTheme(localStorage.getItem("abyssd-theme") === "light" ? "light" : "dark");
$("#themeToggle").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
$("#mobileThemeToggle").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
loadHistory();
