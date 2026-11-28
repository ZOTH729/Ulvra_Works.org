const $ = (selector) => document.querySelector(selector);

function icon(name) {
  const paths = {
    search: '<circle cx="11" cy="11" r="7"></circle><path d="m20 20-4-4"></path>',
    play: '<path d="m8 5 12 7-12 7z"></path>',
    download: '<path d="M12 3v12"></path><path d="m7 10 5 5 5-5"></path><path d="M5 21h14"></path>',
    sun: '<circle cx="12" cy="12" r="4"></circle><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"></path>',
    moon: '<path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5 8.5 8.5 0 1 0 20.5 14.5Z"></path>',
    spark: '<path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"></path>'
  };
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "ui-icon");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML = paths[name] || paths.spark;
  return svg;
}

const state = { selected: null, pollTimer: null, preview: null };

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
function safeDate(value) {
  if (!value) return "Recente";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Recente" : date.toLocaleDateString("pt-BR", { day:"2-digit", month:"short" });
}
async function api(path, options) {
  const response = await fetch(path, Object.assign({
    headers: { "Content-Type": "application/json" }
  }, options || {}));
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "Não foi possível concluir a solicitação.");
  return data;
}
function makeCover(media, className) {
  const cover = document.createElement("div");
  cover.className = className || "media-cover";
  const img = document.createElement("img");
  img.loading = "lazy"; img.alt = "";
  img.src = imageUrl(media.thumbnail);
  img.onerror = () => { img.style.display = "none"; };
  cover.append(img);
  if (media.duration) {
    const time = document.createElement("span");
    time.className = "cover-duration"; time.textContent = duration(media.duration);
    cover.append(time);
  }
  return cover;
}
function mediaCard(media) {
  const card = document.createElement("article");
  card.className = "media-card";
  card.append(makeCover(media));
  const title = document.createElement("h3");
  title.textContent = media.title || "Sem título";
  const channel = document.createElement("p");
  channel.textContent = media.uploader || "Canal desconhecido";
  const actions = document.createElement("div");
  actions.className = "media-card-actions";
  const preview = document.createElement("button");
  preview.type = "button"; preview.className = "preview-button";
  preview.append(icon("play"), document.createTextNode("Ouvir prévia"));
  preview.addEventListener("click", () => showPreview(media));
  const prepare = document.createElement("button");
  prepare.type = "button"; prepare.className = "prepare-button";
  prepare.append(icon("download"), document.createTextNode("Preparar download"));
  prepare.addEventListener("click", () => selectMedia(media));
  actions.append(preview, prepare);
  card.append(title, channel, actions);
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
      $("#resultsGrid").append(emptyState("Nenhum resultado encontrado", "Tente outro termo de pesquisa."));
      return;
    }
    data.results.forEach((item) => $("#resultsGrid").append(mediaCard(item)));
    $("#resultsSection").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    $("#resultsTitle").textContent = "Pesquisa indisponível";
    toast(error.message);
  }
}
function emptyState(title, description) {
  const node = document.createElement("div"); node.className = "empty-state";
  const iconNode = document.createElement("span"); iconNode.className = "empty-icon"; iconNode.append(icon("spark"));
  const heading = document.createElement("strong"); heading.textContent = title;
  const copy = document.createElement("p"); copy.textContent = description;
  node.append(iconNode, heading, copy); return node;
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
    const data = await api("/api/inspect", { method: "POST", body: JSON.stringify({ url }) });
    selectMedia(data.media);
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.textContent = "Analisar link"; }
});

function previewEmbed(media) {
  let parsed;
  try { parsed = new URL(media.url); } catch (_) { throw new Error("Link de prévia inválido."); }
  const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
  if (host === "youtube.com" || host === "m.youtube.com" || host === "youtu.be" || host === "music.youtube.com") {
    let id = media.id;
    if (!id && host === "youtu.be") id = parsed.pathname.split("/").filter(Boolean)[0];
    if (!id) id = parsed.searchParams.get("v");
    if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id)) throw new Error("Não foi possível identificar o vídeo para a prévia.");
    return { src: "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?controls=1&rel=0&start=0&end=60", title: "Prévia do YouTube" };
  }
  if (host === "soundcloud.com" || host.endsWith(".soundcloud.com")) {
    const src = "https://w.soundcloud.com/player/?url=" + encodeURIComponent(media.url) +
      "&color=%238b5cf6&auto_play=false&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=true&visual=true";
    return { src, title: "Prévia do SoundCloud" };
  }
  throw new Error("A prévia está disponível para YouTube e SoundCloud.");
}
function showPreview(media) {
  try {
    const embed = previewEmbed(media);
    state.preview = media;
    const panel = $("#previewCard"); panel.replaceChildren();
    const cover = makeCover(media, "preview-cover");
    const details = document.createElement("div"); details.className = "preview-details";
    const title = document.createElement("h3"); title.textContent = media.title || "Prévia";
    const creator = document.createElement("p"); creator.textContent = media.uploader || "Fonte original";
    const iframe = document.createElement("iframe");
    iframe.className = "preview-frame"; iframe.src = embed.src; iframe.title = embed.title;
    iframe.loading = "lazy"; iframe.allow = "autoplay; encrypted-media; picture-in-picture";
    iframe.referrerPolicy = "strict-origin-when-cross-origin";
    iframe.allowFullscreen = true;
    details.append(title, creator, iframe);
    panel.append(cover, details);
    $("#previewSection").hidden = false;
    $("#previewSection").scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (error) { toast(error.message); }
}
$("#closePreview").addEventListener("click", () => {
  $("#previewSection").hidden = true;
  $("#previewCard").replaceChildren();
  state.preview = null;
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
  controls.innerHTML = '<label class="control-field">Tipo de mídia<select id="mediaType"><option value="video">Vídeo</option><option value="audio">Áudio</option></select></label><label class="control-field" id="qualityField">Qualidade<select id="quality"><option value="best">Melhor disponível</option></select></label><label class="control-field" id="audioField" hidden>Formato de áudio<select id="audioFormat"><option value="mp3">MP3</option><option value="m4a">M4A</option><option value="opus">OPUS</option><option value="flac">FLAC</option></select></label><button class="primary-button" id="startDownload" type="button">Processar download</button>';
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
    job.status === "completed" ? "Arquivo pronto. A capa e os metadados foram incorporados quando o formato permite." :
    job.status === "failed" ? (job.error || "O processamento falhou.") :
    "Processando no servidor · " + (job.progress || 0) + "%";
  const button = $("#startDownload");
  let downloadButton = panel.querySelector(".download-ready-button");
  if (job.status === "completed") {
    button.disabled = false; button.textContent = "Processar novamente"; button.onclick = startDownload;
    if (!downloadButton) {
      downloadButton = document.createElement("button");
      downloadButton.type = "button"; downloadButton.className = "download-ready-button";
      downloadButton.textContent = "↓  Baixar arquivo"; panel.append(downloadButton);
    }
    downloadButton.onclick = () => { window.location.href = "/api/file/" + encodeURIComponent(job.id); };
    downloadButton.hidden = false;
  } else {
    if (downloadButton) downloadButton.remove();
    if (job.status === "failed" || job.status === "expired") {
      button.disabled = false; button.textContent = "Tentar novamente"; button.onclick = startDownload;
    } else {
      button.disabled = true; button.textContent = "Processando..."; button.onclick = null;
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
    grid.append(emptyState("Nada por aqui ainda", "Os conteúdos que você processar aparecerão nesta área."));
    return;
  }
  items.forEach((item) => {
    const card = document.createElement("article"); card.className = "history-card";
    card.append(makeCover(item, "history-cover"));
    const copy = document.createElement("div"); copy.className = "history-copy";
    const title = document.createElement("strong"); title.textContent = item.title || "Mídia";
    const status = document.createElement("span");
    const labels = { queued:"Na fila", processing:"Processando", completed:"Processado", failed:"Falhou", expired:"Expirado" };
    status.textContent = labels[item.status] || item.status;
    copy.append(title,status); card.append(copy); grid.append(card);
  });
}
function renderCommunity(items) {
  const grid = $("#communityGrid"); grid.replaceChildren();
  if (!items.length) {
    grid.append(emptyState("A comunidade está começando", "Os downloads feitos pela plataforma aparecerão aqui."));
    return;
  }
  items.forEach((item) => {
    const card = document.createElement("article"); card.className = "community-card";
    card.append(makeCover(item, "community-cover"));
    const copy = document.createElement("div"); copy.className = "community-copy";
    const title = document.createElement("strong"); title.textContent = item.title || "Mídia";
    const creator = document.createElement("span"); creator.textContent = item.uploader || "Fonte original";
    const meta = document.createElement("small");
    meta.textContent = [String(item.file_format || "").toUpperCase(), safeDate(item.created_at)].filter(Boolean).join(" · ");
    copy.append(title,creator,meta); card.append(copy); grid.append(card);
  });
}
async function loadHistory() {
  try { const data = await api("/api/history"); renderHistory(data.items || []); } catch (_) {}
}
async function loadCommunity() {
  try { const data = await api("/api/community"); renderCommunity(data.items || []); } catch (_) {}
}
function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const toggle = $("#themeToggle");
  toggle.replaceChildren(icon(theme === "light" ? "moon" : "sun"));
  toggle.setAttribute("aria-label", theme === "light" ? "Ativar tema escuro" : "Ativar tema claro");
  try { localStorage.setItem("abyssd-theme", theme); } catch (_) {}
  document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f5f5f7" : "#101014";
}
let savedTheme = null;
try { savedTheme = localStorage.getItem("abyssd-theme"); } catch (_) {}
setTheme(savedTheme === "light" ? "light" : "dark");
$("#themeToggle").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
loadHistory();
loadCommunity();

/* Player compartilhado: usa o player oficial da origem, sem copiar áudio ao servidor. */
function initCommunityRadio() {
  const player = $("#communityRadio");
  const title = $("#radioTitle");
  const artist = $("#radioArtist");
  const status = $("#radioStatus");
  const embed = $("#radioEmbed");
  if (!player || !embed) return;
  let currentTrackKey = "";

  function buildEmbed(sourceUrl) {
    let parsed;
    try { parsed = new URL(sourceUrl); } catch (_) { return null; }
    const host = parsed.hostname.toLowerCase().replace(/^www\./, "");

    if (host === "youtu.be" || host === "youtube.com" || host === "m.youtube.com" || host === "music.youtube.com") {
      const id = host === "youtu.be"
        ? parsed.pathname.split("/").filter(Boolean)[0]
        : parsed.searchParams.get("v") || parsed.pathname.match(/^\/(?:shorts|embed)\/([^/?]+)/)?.[1];
      if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id)) return null;
      const frame = document.createElement("iframe");
      frame.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?autoplay=1&controls=1&playsinline=1&rel=0";
      frame.title = "Trilha da comunidade no YouTube";
      frame.allow = "autoplay; encrypted-media; picture-in-picture";
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      frame.allowFullscreen = true;
      return frame;
    }

    if (host === "soundcloud.com" || host.endsWith(".soundcloud.com")) {
      const widget = new URL("https://w.soundcloud.com/player/");
      widget.searchParams.set("url", parsed.href);
      widget.searchParams.set("auto_play", "true");
      widget.searchParams.set("hide_related", "true");
      widget.searchParams.set("show_comments", "false");
      widget.searchParams.set("show_user", "true");
      widget.searchParams.set("visual", "false");
      const frame = document.createElement("iframe");
      frame.src = widget.href;
      frame.title = "Trilha da comunidade no SoundCloud";
      frame.allow = "autoplay";
      frame.loading = "lazy";
      frame.referrerPolicy = "strict-origin-when-cross-origin";
      return frame;
    }
    return null;
  }

  async function refreshTrack() {
    try {
      const response = await fetch("/api/community/now", { cache: "no-store" });
      if (!response.ok) return;
      const data = await response.json();
      const track = data.track;
      if (!track) {
        if (!currentTrackKey) status.textContent = "AGUARDANDO MÍDIA";
        return;
      }
      const key = track.updated_at + "|" + track.source_url;
      if (key === currentTrackKey) return;
      currentTrackKey = key;
      title.textContent = track.title || "Mídia da comunidade";
      artist.textContent = [track.uploader || "Fonte original", track.media_type === "video" ? "vídeo" : "áudio"].join(" · ");
      const frame = buildEmbed(track.source_url);
      embed.replaceChildren();
      if (!frame) {
        status.textContent = "FONTE NÃO SUPORTADA";
        return;
      }
      embed.append(frame);
      status.textContent = "PLAYER DA PLATAFORMA";
    } catch (_) {
      status.textContent = "TRILHA INDISPONÍVEL";
    }
  }
  refreshTrack();
  window.setInterval(refreshTrack, 6000);
}
initCommunityRadio();
