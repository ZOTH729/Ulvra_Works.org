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

const state = { selected: null, pollTimer: null, preview: null, creatorUsername: null, creatorProfileUrl: null, creatorAvatar: null, creatorNextStart: null, creatorLoadedFor: null, creatorLoading: false };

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
function imageUrl(value) {
  if (typeof value !== "string") return "";
  const candidate = value.trim().startsWith("//") ? "https:" + value.trim() : value.trim();
  return /^https?:\/\//i.test(candidate) ? candidate : "";
}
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
  const thumbnail = media.thumbnail || (Array.isArray(media.thumbnails)
    ? [...media.thumbnails].reverse().find((item) => item && imageUrl(item.url))?.url
    : "");
  const thumbnailUrl = imageUrl(thumbnail);
  if (thumbnailUrl) img.src = thumbnailUrl;
  else img.hidden = true;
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
  card.className = "media-card result-media-card";
  card.dataset.mediaId = String(media.id || "");
  card.append(makeCover(media));
  const title = document.createElement("h3");
  title.textContent = media.title || "Sem título";
  const channel = document.createElement("p");
  const platformNames = { youtube: "YouTube", soundcloud: "SoundCloud", tiktok: "TikTok", instagram: "Instagram" };
  channel.textContent = [media.uploader || "Canal desconhecido", platformNames[media.platform] || "Mídia"].join(" · ");
  const hint = document.createElement("span");
  hint.className = "result-preview-hint";
  hint.textContent = media.platform === "soundcloud" ? "Clique para abrir o player do SoundCloud" : "Passe o mouse para prévia · Clique para assistir com som";
  const actions = document.createElement("div");
  actions.className = "media-card-actions";
  const preview = document.createElement("button");
  preview.type = "button"; preview.className = "preview-button";
  preview.append(icon("play"), document.createTextNode(media.platform === "soundcloud" ? "Abrir player" : "Assistir com som"));
  preview.addEventListener("click", () => setResultPreview(card, media, media.platform !== "soundcloud"));
  const prepare = document.createElement("button");
  prepare.type = "button"; prepare.className = "prepare-button";
  prepare.append(icon("download"), document.createTextNode("Preparar download"));
  prepare.addEventListener("click", () => selectMedia(media));
  actions.append(preview, prepare);
  card.append(title, channel, hint, actions);
  card.addEventListener("pointerenter", (event) => {
    if (event.pointerType === "touch" || media.platform === "soundcloud") return;
    setResultPreview(card, media, false);
  });
  card.addEventListener("pointerleave", () => {
    if (!card.classList.contains("is-playing")) clearResultPreview(card);
  });
  card.addEventListener("click", (event) => {
    if (event.target.closest("button, iframe")) return;
    setResultPreview(card, media, false);
  });
  return card;
}
function clearResultPreview(card) {
  card.querySelector(".result-preview-frame")?.remove();
  card.classList.remove("is-previewing", "is-audio-preview", "is-playing");
}
function setResultPreview(card, media, withSound) {
  let embed;
  try { embed = previewEmbed(media, withSound); }
  catch (error) { if (withSound) toast(error.message); return; }
  if (withSound) {
    $("#resultsGrid").querySelectorAll(".result-media-card").forEach((other) => {
      if (other !== card) { other.classList.remove("is-playing"); clearResultPreview(other); }
    });
  }
  if (card.dataset.previewMode === (withSound ? "sound" : "muted") && card.querySelector(".result-preview-frame")) return;
  clearResultPreview(card);
  const frame = document.createElement("iframe");
  frame.className = "result-preview-frame"; frame.src = embed.src; frame.title = embed.title;
  frame.allow = "autoplay; encrypted-media; picture-in-picture"; frame.allowFullscreen = true;
  frame.loading = "eager"; frame.referrerPolicy = "strict-origin-when-cross-origin";
  card.querySelector(".media-cover")?.append(frame);
  card.dataset.previewMode = withSound ? "sound" : "muted";
  card.classList.add("is-previewing");
  card.classList.toggle("is-playing", withSound || media.platform === "soundcloud");
  card.classList.toggle("is-audio-preview", media.platform === "soundcloud");
}
let resultsRotation = 0, resultsExpanded = false, resultsPaused = false;
let resultsDragging = false, resultsDragX = 0, resultsAnimation = null, resultsLastFrame = 0;
function setupResultsCarousel() {
  const stage = $("#resultsGrid");
  if (!stage || stage.dataset.controlsReady) return;
  stage.dataset.controlsReady = "true"; stage.classList.add("results-carousel");
  const controls = document.createElement("div"); controls.className = "results-carousel-controls";
  const previous = document.createElement("button");
  previous.type = "button"; previous.className = "creator-carousel-arrow";
  previous.textContent = "←"; previous.setAttribute("aria-label", "Mídia anterior");
  previous.addEventListener("click", () => { resultsRotation += 35; refreshResultsCarousel(); });
  const hint = document.createElement("span"); hint.className = "creator-carousel-hint"; hint.textContent = "ARRASTE PARA GIRAR";
  const toggle = document.createElement("button");
  toggle.type = "button"; toggle.className = "creator-view-toggle"; toggle.textContent = "Expandir";
  toggle.setAttribute("aria-pressed", "false");
  toggle.addEventListener("click", () => {
    resultsExpanded = !resultsExpanded; resultsPaused = resultsExpanded;
    toggle.textContent = resultsExpanded ? "Voltar ao carrossel" : "Expandir";
    toggle.setAttribute("aria-pressed", String(resultsExpanded));
    stage.classList.toggle("is-expanded", resultsExpanded);
    stage.querySelectorAll(".result-media-card").forEach((card) => {
      card.classList.remove("is-playing"); clearResultPreview(card);
    });
    refreshResultsCarousel();
  });
  const next = document.createElement("button");
  next.type = "button"; next.className = "creator-carousel-arrow";
  next.textContent = "→"; next.setAttribute("aria-label", "Próxima mídia");
  next.addEventListener("click", () => { resultsRotation -= 35; refreshResultsCarousel(); });
  controls.append(previous, hint, toggle, next); stage.parentNode.insertBefore(controls, stage);
  stage.addEventListener("pointerenter", () => { resultsPaused = true; });
  stage.addEventListener("pointerleave", () => { if (!resultsDragging) resultsPaused = false; });
  stage.addEventListener("pointerdown", (event) => {
    if (resultsExpanded || event.target.closest("button, iframe")) return;
    resultsDragging = true; resultsPaused = true; resultsDragX = event.clientX;
    stage.classList.add("is-dragging"); stage.setPointerCapture?.(event.pointerId);
  });
  stage.addEventListener("pointermove", (event) => {
    if (!resultsDragging) return;
    resultsRotation += (event.clientX - resultsDragX) * .42; resultsDragX = event.clientX;
    refreshResultsCarousel();
  });
  const finish = () => {
    if (!resultsDragging) return;
    resultsDragging = false; stage.classList.remove("is-dragging"); resultsPaused = false;
  };
  stage.addEventListener("pointerup", finish); stage.addEventListener("pointercancel", finish);
}
function refreshResultsCarousel() {
  const stage = $("#resultsGrid");
  if (!stage) return;
  const cards = [...stage.querySelectorAll(".result-media-card")];
  setupResultsCarousel();
  const viewToggle = stage.parentNode.querySelector(".results-carousel-controls .creator-view-toggle");
  if (viewToggle) {
    viewToggle.textContent = resultsExpanded ? "Voltar ao carrossel" : "Expandir";
    viewToggle.setAttribute("aria-pressed", String(resultsExpanded));
  }
  stage.classList.toggle("is-expanded", resultsExpanded);
  stage.classList.toggle("is-3d", !resultsExpanded);
  if (resultsExpanded) {
    stage.style.display = "grid";
    cards.forEach((card) => {
      card.style.position = "relative";
      card.style.top = "auto";
      card.style.left = "auto";
      card.style.width = "auto";
      card.style.transform = "none";
      card.style.zIndex = "auto";
      card.style.opacity = "1";
      card.style.visibility = "visible";
      card.style.display = "block";
      card.style.filter = "none";
      card.style.pointerEvents = "auto";
      card.removeAttribute("aria-hidden");
    });
    return;
  }
  stage.style.display = "block";
  cards.forEach((card) => {
    card.style.position = "absolute";
    card.style.top = "";
    card.style.left = "";
    card.style.width = "";
    card.style.height = "";
    card.style.visibility = "visible";
    card.style.display = "block";
  });
  const mobile = window.matchMedia("(max-width:760px), (pointer:coarse)").matches;
  const radius = mobile ? 150 : Math.min(330, Math.max(210, cards.length * 25));
  const step = 360 / Math.max(cards.length, 1);
  cards.forEach((card, index) => {
    const angle = index * step + resultsRotation;
    const normalized = ((angle % 360) + 360) % 360;
    const depth = (Math.cos(normalized * Math.PI / 180) + 1) / 2;
    card.style.transform = "translate(-50%,-50%) rotateY(" + angle + "deg) translateZ(" + radius + "px) rotateY(" + (-angle) + "deg)";
    card.style.zIndex = String(Math.round(depth * 100));
    card.style.opacity = String(.42 + depth * .58);
    card.style.filter = "blur(" + ((1-depth)*4) + "px) brightness(" + (.62+depth*.38) + ")";
    card.style.pointerEvents = depth > .12 ? "auto" : "none";
    card.setAttribute("aria-hidden", depth < .12 ? "true" : "false");
  });
  if (!resultsAnimation && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const animate = (timestamp) => {
      if (!resultsLastFrame) resultsLastFrame = timestamp;
      const delta = Math.min(40, timestamp - resultsLastFrame); resultsLastFrame = timestamp;
      if (!resultsPaused && !resultsDragging) { resultsRotation -= delta * .003; refreshResultsCarousel(); }
      resultsAnimation = requestAnimationFrame(animate);
    };
    resultsAnimation = requestAnimationFrame(animate);
  }
}
async function search(query) {
  const platform = $("#searchPlatform").value;
  if (platform === "instagram") {
    const target = "https://www.instagram.com/explore/search/keyword/?q=" + encodeURIComponent(query);
    window.open(target, "_blank", "noopener,noreferrer");
    toast("A pesquisa do Instagram foi aberta em outra aba.");
    return;
  }
  $("#resultsSection").hidden = false;
  $("#resultsGrid").replaceChildren();
  $("#resultsTitle").textContent = "Pesquisando...";
  $("#resultCount").textContent = "";
  try {
    const data = await api("/api/search?q=" + encodeURIComponent(query) + "&platform=" + encodeURIComponent(platform));
    $("#resultsTitle").textContent = "Resultados";
    $("#resultCount").textContent = data.results.length + " encontrados";
    resultsExpanded = false; resultsRotation = 0; resultsPaused = false;
    $("#resultsGrid").classList.remove("is-expanded");
    $("#resultsTitle").textContent = platform === "all" ? "YouTube e SoundCloud" : (platform === "youtube" ? "YouTube" : (platform === "tiktok" ? "TikTok" : "SoundCloud"));
    if (!data.results.length) {
      $("#resultsGrid").append(emptyState("Nenhum resultado encontrado", "Tente outro termo de pesquisa."));
      return;
    }
    data.results.forEach((item) => $("#resultsGrid").append(mediaCard(item)));
    refreshResultsCarousel();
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
  toast("Pesquisa por termo temporariamente desativada. Recomendamos usar links diretos.");
  return;
  const query = $("#searchInput").value.trim();
  if (query.length < 2) return toast("Digite pelo menos 2 caracteres.");
  $("#urlInput").value = "";
  search(query);
});

let resultsSourceUrl = null;
let resultsNextStart = null;
let resultsLoadingMore = false;
function ensureResultsLoadMoreButton() {
  let button = $("#resultsLoadMore");
  if (button) return button;
  button = document.createElement("button");
  button.id = "resultsLoadMore";
  button.type = "button";
  button.className = "text-button";
  button.textContent = "Carregar mais vídeos";
  button.hidden = true;
  button.style.display = "block";
  button.style.margin = "14px auto";
  $("#resultsGrid").after(button);
  button.addEventListener("click", loadMoreLinkResults);
  return button;
}
function renderLinkResults(items, title = "Conteúdos do link", sourceUrl = null, nextStart = null) {
  const grid = $("#resultsGrid");
  grid.replaceChildren();
  resultsExpanded = false; resultsRotation = 0; resultsPaused = false;
  grid.classList.remove("is-expanded");
  $("#resultsTitle").textContent = title;
  $("#resultCount").textContent = items.length + (items.length === 1 ? " mídia" : " mídias");
  $("#resultsSection").hidden = false;
  resultsSourceUrl = sourceUrl;
  resultsNextStart = nextStart;
  items.forEach((item) => grid.append(mediaCard(item)));
  const more = ensureResultsLoadMoreButton();
  more.hidden = !resultsSourceUrl || !resultsNextStart;
  refreshResultsCarousel();
}
async function loadMoreLinkResults() {
  if (!resultsSourceUrl || !resultsNextStart || resultsLoadingMore) return;
  const button = ensureResultsLoadMoreButton();
  resultsLoadingMore = true;
  button.disabled = true;
  button.textContent = "Carregando...";
  try {
    const data = await api("/api/link-collection", {
      method: "POST",
      body: JSON.stringify({ url: resultsSourceUrl, start: resultsNextStart })
    });
    const items = (data.items || []).filter((item) => item && item.url);
    if (!items.length) {
      resultsNextStart = null;
    } else {
      items.forEach((item) => $("#resultsGrid").append(mediaCard(item)));
      resultsNextStart = data.next_start || null;
      const count = $("#resultsGrid").querySelectorAll(".result-media-card").length;
      $("#resultCount").textContent = count + (count === 1 ? " mídia" : " mídias");
      refreshResultsCarousel();
    }
  } catch (error) {
    toast(error.message);
  } finally {
    resultsLoadingMore = false;
    button.disabled = false;
    button.textContent = "Carregar mais vídeos";
    button.hidden = !resultsNextStart;
  }
}
async function loadLinkCollection(url, fallbackMedia) {
  try {
    const data = await api("/api/link-collection", {
      method: "POST", body: JSON.stringify({ url })
    });
    const items = (data.items || []).filter((item) => item && item.url);
    if (items.length) {
      renderLinkResults(items, "Conteúdos do perfil ou playlist");
    } else {
      renderLinkResults([fallbackMedia]);
    }
  } catch (_) {
    renderLinkResults([fallbackMedia]);
  }
}

$("#inspectButton").addEventListener("click", async () => {
  const url = $("#urlInput").value.trim();
  if (!url) return toast("Cole um link primeiro.");
  const button = $("#inspectButton");
  button.disabled = true; button.textContent = "Analisando...";
  try {
    const data = await api("/api/inspect", { method: "POST", body: JSON.stringify({ url }) });
    state.creatorUsername = data.media.creator_username || null;
    state.creatorProfileUrl = data.media.creator_profile_url || null;
    state.creatorAvatar = data.media.creator_avatar || null;
    state.creatorNextStart = null;
    state.creatorLoadedFor = null;
    state.creatorLoadFailed = false;
    $("#resultsSection").hidden = true;
    $("#resultsGrid").replaceChildren();
    $("#resultsLoadMore")?.setAttribute("hidden", "");
    $("#creatorSection").hidden = true;
    $("#creatorVideos").replaceChildren();
    selectMedia(data.media);
    if (state.creatorProfileUrl || state.creatorUsername) {
      state.creatorLoadedFor = state.creatorProfileUrl || state.creatorUsername;
      loadCreatorVideos(true);
    } else {
      $("#creatorSection").hidden = false;
      $("#creatorName").textContent = data.media.uploader || "Criador";
      $("#creatorUsername").textContent = "";
      $("#creatorProfileLink").hidden = true;
      $("#creatorVideos").replaceChildren(emptyState("Perfil não identificado", "A plataforma não forneceu o endereço público do criador."));
    }
  } catch (error) { toast(error.message); }
  finally { button.disabled = false; button.textContent = "Analisar link"; }
});

function previewEmbed(media, withSound = true) {
  let parsed;
  try { parsed = new URL(media.url); } catch (_) { throw new Error("Link de prévia inválido."); }
  const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
  if (host === "youtube.com" || host === "m.youtube.com" || host === "youtu.be" || host === "music.youtube.com") {
    let id = media.id;
    if (!id && host === "youtu.be") id = parsed.pathname.split("/").filter(Boolean)[0];
    if (!id) id = parsed.searchParams.get("v");
    if (!id || !/^[A-Za-z0-9_-]{11}$/.test(id)) throw new Error("Não foi possível identificar o vídeo para a prévia.");
    return { src: "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(id) + "?autoplay=1&mute=" + (withSound ? "0" : "1") + "&controls=1&rel=0&start=0&end=60", title: "Prévia do YouTube" };
  }
  if (host === "soundcloud.com" || host.endsWith(".soundcloud.com")) {
    const src = "https://w.soundcloud.com/player/?url=" + encodeURIComponent(media.url) +
      "&color=%238b5cf6&auto_play=" + (withSound ? "true" : "false") + "&hide_related=true&show_comments=false&show_user=true&show_reposts=false&show_teaser=true&visual=true";
    return { src, title: "Prévia do SoundCloud" };
  }
  if (host === "tiktok.com") {
    const match = parsed.pathname.match(/\/video\/(\d{8,25})/);
    const id = String(media.id || (match && match[1]) || "");
    if (!/^\d{8,25}$/.test(id)) throw new Error("Não foi possível identificar esse vídeo do TikTok.");
    return {
      src: "https://www.tiktok.com/player/v1/" + encodeURIComponent(id) + "?autoplay=1&muted=" + (withSound ? "0" : "1") + "&controls=" + (withSound ? "1" : "0"),
      title: "Prévia do TikTok"
    };
  }
  if (host === "instagram.com") {
    const match = parsed.pathname.match(/\/(p|reel|tv)\/([A-Za-z0-9_-]+)/);
    if (!match) throw new Error("Use o link direto de uma publicação ou Reel do Instagram.");
    return { src: "https://www.instagram.com/" + match[1] + "/" + match[2] + "/embed/", title: "Prévia do Instagram" };
  }
  throw new Error("Formato de link não compatível com a prévia.");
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

function clearSelectedPreview(stage) {
  stage.querySelector(".selected-preview-frame")?.remove();
  stage.classList.remove("is-previewing", "is-playing", "is-audio-preview");
}
function setSelectedPreview(stage, media, withSound) {
  let embed;
  try { embed = previewEmbed(media, withSound); }
  catch (error) { if (withSound) toast(error.message); return; }
  if (stage.dataset.previewMode === (withSound ? "sound" : "muted") && stage.querySelector(".selected-preview-frame")) return;
  clearSelectedPreview(stage);
  const frame = document.createElement("iframe");
  frame.className = "selected-preview-frame";
  frame.src = embed.src; frame.title = embed.title;
  frame.allow = "autoplay; encrypted-media; picture-in-picture";
  frame.allowFullscreen = true; frame.loading = "eager";
  frame.referrerPolicy = "strict-origin-when-cross-origin";
  stage.append(frame);
  stage.dataset.previewMode = withSound ? "sound" : "muted";
  stage.classList.add("is-previewing");
  stage.classList.toggle("is-playing", withSound);
  stage.classList.toggle("is-audio-preview", media.platform === "soundcloud" && !withSound);
}
function selectMedia(media) {
  state.selected = media;
  if (media.creator_username) state.creatorUsername = media.creator_username;
  $("#selectedSection").hidden = false;
  const container = $("#selectedCard"); container.replaceChildren();
  const image = document.createElement("img"); image.className = "selected-cover"; image.alt = "";
  const selectedThumbnail = media.thumbnail || (Array.isArray(media.thumbnails)
    ? [...media.thumbnails].reverse().find((item) => item && imageUrl(item.url))?.url
    : "");
  if (imageUrl(selectedThumbnail)) image.src = imageUrl(selectedThumbnail);
  else image.hidden = true;
  image.onerror = () => { image.style.display = "none"; };
  const stage = document.createElement("div"); stage.className = "selected-media-stage";
  stage.append(image);
  stage.addEventListener("pointerenter", (event) => {
    if (event.pointerType !== "touch") setSelectedPreview(stage, media, false);
  });
  stage.addEventListener("pointerleave", () => {
    if (!stage.classList.contains("is-playing")) clearSelectedPreview(stage);
  });
  stage.addEventListener("click", (event) => {
    if (event.target.closest("iframe")) return;
    setSelectedPreview(stage, media, true);
  });
  const info = document.createElement("div"); info.className = "selected-info";
  const title = document.createElement("h3"); title.textContent = media.title || "Sem título";
  const meta = document.createElement("p");
  meta.textContent = [media.uploader, duration(media.duration)].filter(Boolean).join(" · ");
  const controls = document.createElement("div"); controls.className = "download-controls";
  controls.innerHTML = '<label class="control-field">Tipo de mídia<select id="mediaType"><option value="video">Vídeo</option><option value="audio">Áudio</option></select></label><label class="control-field" id="qualityField">Qualidade<select id="quality"><option value="best">Melhor disponível</option></select></label><label class="control-field" id="audioField" hidden>Formato de áudio<select id="audioFormat"><option value="mp3">MP3</option><option value="m4a">M4A</option><option value="opus">OPUS</option><option value="flac">FLAC</option></select></label><button class="primary-button" id="startDownload" type="button">Processar download</button>';
  info.append(title, meta, controls); container.append(stage, info);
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
    renderJob(data.job); pollJob(data.job.id);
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
        clearInterval(state.pollTimer); state.pollTimer = null;
      }
    } catch (error) {
      clearInterval(state.pollTimer); state.pollTimer = null; toast(error.message);
    }
  };
  poll(); state.pollTimer = setInterval(poll, 1400);
}
function creatorVideoCard(media) {
  const card = document.createElement("article");
  card.className = "creator-video-card";
  card.dataset.videoId = String(media.id || "");
  card.append(makeCover(media, "creator-video-cover"));

  const title = document.createElement("h3");
  title.textContent = media.title || "Vídeo";
  const meta = document.createElement("p");
  meta.textContent = [media.uploader || "Criador", duration(media.duration)].filter(Boolean).join(" · ");

  const playHint = document.createElement("span");
  playHint.className = "creator-play-hint";
  playHint.textContent = media.platform === "soundcloud"
    ? "Clique para abrir o player do SoundCloud"
    : "Passe o mouse para prévia · Clique para assistir com som";
  card.append(playHint);

  card.addEventListener("pointerenter", (event) => {
    if (event.pointerType === "touch" || media.platform === "soundcloud") return;
    if (!card.classList.contains("is-playing")) setCreatorVideoPreview(card, media, false);
  });
  card.addEventListener("pointerleave", () => {
    if (!card.classList.contains("is-playing")) clearCreatorVideoPreview(card);
  });
  card.addEventListener("click", (event) => {
    if (event.target.closest("button, iframe")) return;
    setCreatorVideoPreview(card, media, false);
  });

  const button = document.createElement("button");
  button.type = "button";
  button.className = "prepare-button creator-download-button";
  button.append(icon("download"), document.createTextNode("Preparar vídeo"));
  button.addEventListener("click", () => selectMedia({
    ...media,
    creator_username: state.creatorUsername,
    creator_profile_url: state.creatorProfileUrl
  }));

  card.append(title, meta, button);
  return card;
}

function clearCreatorVideoPreview(card) {
  card.querySelector(".creator-preview-frame")?.remove();
  card.classList.remove("is-previewing", "is-playing");
}

function setCreatorVideoPreview(card, media, withSound) {
  let embed;
  try {
    embed = previewEmbed(media, withSound);
  } catch (error) {
    if (withSound) toast(error.message);
    return;
  }

  if (withSound) {
    $("#creatorVideos").querySelectorAll(".creator-video-card").forEach((other) => {
      if (other !== card) clearCreatorVideoPreview(other);
    });
  }

  const current = card.querySelector(".creator-preview-frame");
  if (current && card.dataset.previewMode === (withSound ? "sound" : "muted")) return;
  clearCreatorVideoPreview(card);

  const frame = document.createElement("iframe");
  frame.className = "creator-preview-frame";
  frame.src = embed.src;
  frame.title = embed.title;
  frame.allow = "autoplay; encrypted-media; picture-in-picture";
  frame.allowFullscreen = true;
  frame.loading = "eager";
  frame.referrerPolicy = "strict-origin-when-cross-origin";
  const cover = card.querySelector(".creator-video-cover");
  if (!cover) return;
  cover.append(frame);
  card.dataset.previewMode = withSound ? "sound" : "muted";
  card.classList.add("is-previewing");
  card.classList.toggle("is-playing", withSound || media.platform === "soundcloud");
}


let creatorRotation = 0;
let creatorSpinFrame = null;
let creatorSpinLast = 0;
let creatorDragging = false;
let creatorDragX = 0;
let creatorPaused = false;
let creatorExpanded = false;

function creatorCarouselRotate(step) {
  creatorRotation += step;
  creatorPaused = true;
  refreshCreatorCarousel();
}

function setupCreatorCarousel() {
  const stage = $("#creatorVideos");
  if (!stage || stage.dataset.controlsReady) return;
  stage.dataset.controlsReady = "true";

  const controls = document.createElement("div");
  controls.className = "creator-carousel-controls";
  controls.id = "creatorCarouselControls";
  controls.setAttribute("aria-label", "Controles do carrossel 3D");

  const previous = document.createElement("button");
  previous.type = "button";
  previous.className = "creator-carousel-arrow";
  previous.setAttribute("aria-label", "Girar para a esquerda");
  previous.textContent = "←";
  previous.addEventListener("click", () => creatorCarouselRotate(30));

  const hint = document.createElement("span");
  hint.className = "creator-carousel-hint";
  hint.textContent = "ARRASTE PARA GIRAR";

  const viewToggle = document.createElement("button");
  viewToggle.type = "button";
  viewToggle.className = "creator-view-toggle";
  viewToggle.textContent = "Expandir";
  viewToggle.setAttribute("aria-pressed", "false");
  viewToggle.addEventListener("click", () => {
    creatorExpanded = !creatorExpanded;
    creatorPaused = creatorExpanded;
    viewToggle.textContent = creatorExpanded ? "Voltar ao carrossel 3D" : "Expandir";
    viewToggle.setAttribute("aria-pressed", String(creatorExpanded));
    stage.classList.toggle("is-expanded", creatorExpanded);
    stage.querySelectorAll(".creator-video-card").forEach((card) => {
      card.classList.remove("is-playing");
      clearCreatorVideoPreview(card);
    });
    refreshCreatorCarousel();
  });

  const next = document.createElement("button");
  next.type = "button";
  next.className = "creator-carousel-arrow";
  next.setAttribute("aria-label", "Girar para a direita");
  next.textContent = "→";
  next.addEventListener("click", () => creatorCarouselRotate(-30));

  controls.append(previous, hint, viewToggle, next);
  stage.parentNode.insertBefore(controls, stage);

  stage.addEventListener("pointerenter", () => { creatorPaused = true; });
  stage.addEventListener("pointerleave", () => { if (!creatorDragging) creatorPaused = false; });
  stage.addEventListener("focusin", () => { creatorPaused = true; });
  stage.addEventListener("focusout", () => { creatorPaused = false; });
  stage.addEventListener("pointerdown", (event) => {
    if (event.target.closest("button")) return;
    creatorDragging = true;
    creatorPaused = true;
    creatorDragX = event.clientX;
    stage.classList.add("is-dragging");
    stage.setPointerCapture?.(event.pointerId);
  });
  stage.addEventListener("pointermove", (event) => {
    if (!creatorDragging) return;
    const delta = event.clientX - creatorDragX;
    creatorDragX = event.clientX;
    creatorRotation += delta * 0.42;
    refreshCreatorCarousel();
  });
  const finishDrag = () => {
    if (!creatorDragging) return;
    creatorDragging = false;
    stage.classList.remove("is-dragging");
    creatorPaused = false;
  };
  stage.addEventListener("pointerup", finishDrag);
  stage.addEventListener("pointercancel", finishDrag);
}

function refreshCreatorCarousel() {
  const stage = $("#creatorVideos");
  if (!stage) return;
  const cards = [...stage.querySelectorAll(".creator-video-card")];
  if (!cards.length) {
    stage.classList.remove("is-3d");
    return;
  }

  setupCreatorCarousel();
  stage.classList.toggle("is-expanded", creatorExpanded);
  stage.classList.toggle("is-3d", !creatorExpanded);
  if (creatorExpanded) {
    cards.forEach((card) => {
      card.style.transform = "";
      card.style.zIndex = "";
      card.style.opacity = "";
      card.style.filter = "";
      card.style.pointerEvents = "";
      card.removeAttribute("aria-hidden");
    });
    return;
  }
  const mobile = window.matchMedia("(max-width: 760px), (pointer: coarse)").matches;
  const radius = mobile ? 190 : Math.min(390, Math.max(270, cards.length * 31));
  const angleStep = 360 / cards.length;

  cards.forEach((card, index) => {
    const angle = index * angleStep + creatorRotation;
    const normalized = ((angle % 360) + 360) % 360;
    const radians = normalized * Math.PI / 180;
    const depth = (Math.cos(radians) + 1) / 2;
    card.style.transform = `translate(-50%, -50%) rotateY(${angle}deg) translateZ(${radius}px) rotateY(${-angle}deg)`;
    card.style.zIndex = String(Math.round(depth * 100));
    card.style.opacity = String(0.38 + depth * 0.62);
    card.style.filter = `blur(${(1 - depth) * 5.5}px) brightness(${0.58 + depth * 0.42})`;
    card.style.pointerEvents = depth > 0.12 ? "auto" : "none";
    card.setAttribute("aria-hidden", depth < 0.12 ? "true" : "false");
  });

  if (!creatorSpinFrame && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const animate = (timestamp) => {
      if (!creatorSpinLast) creatorSpinLast = timestamp;
      const delta = Math.min(40, timestamp - creatorSpinLast);
      creatorSpinLast = timestamp;
      if (!creatorPaused && !creatorDragging) {
        creatorRotation -= delta * 0.004;
        refreshCreatorCarousel();
      }
      creatorSpinFrame = window.requestAnimationFrame(animate);
    };
    creatorSpinFrame = window.requestAnimationFrame(animate);
  }
}

async function loadCreatorVideos(reset = false) {
  if ((!state.creatorProfileUrl && !state.creatorUsername) || state.creatorLoading) return;
  const section = $("#creatorSection");
  const list = $("#creatorVideos");
  const moreButton = $("#creatorLoadMore");
  const start = reset ? 1 : (state.creatorNextStart || 1);

  state.creatorLoading = true;
  section.hidden = false;
  moreButton.disabled = true;
  moreButton.textContent = "Carregando...";
  if (reset) {
    list.replaceChildren();
    list.append(emptyState("Buscando vídeos do criador", "Consultando as publicações públicas disponíveis."));
  }

  try {
    const params = new URLSearchParams({
      profile_url: state.creatorProfileUrl || "",
      username: state.creatorUsername || "",
      start: String(start),
      limit: "12"
    });
    const data = await api("/api/creator-videos?" + params.toString());
    const creator = data.creator || {};
    const profileUrl = creator.profile_url || state.creatorProfileUrl;

    $("#creatorName").textContent = creator.name || state.creatorUsername || "Criador";
    $("#creatorUsername").textContent = creator.username ? "@" + creator.username : "";
    const profileLink = $("#creatorProfileLink");
    if (profileUrl && /^https:\/\//i.test(profileUrl)) {
      profileLink.href = profileUrl;
      profileLink.hidden = false;
    } else {
      profileLink.hidden = true;
    }

    const avatar = $("#creatorAvatar");
    const avatarUrl = imageUrl(creator.avatar || state.creatorAvatar);
    if (avatarUrl) {
      avatar.src = avatarUrl;
      avatar.hidden = false;
      avatar.onerror = () => { avatar.hidden = true; };
    } else {
      avatar.hidden = true;
    }

    if (reset) list.replaceChildren();
    const videos = (data.videos || []).filter((item) => !state.selected || String(item.id) !== String(state.selected.id));
    if (!videos.length && reset) {
      list.append(emptyState(
        "Nenhum outro vídeo disponível",
        data.message || "A plataforma não disponibilizou outras publicações públicas para este perfil."
      ));
    } else {
      videos.forEach((item) => {
        item.creator_username = creator.username || state.creatorUsername;
        item.creator_profile_url = profileUrl;
        list.append(creatorVideoCard(item));
      });
      refreshCreatorCarousel();
    }
    state.creatorNextStart = data.next_start || null;
    moreButton.hidden = !state.creatorNextStart;
    moreButton.textContent = "Carregar mais vídeos";
    if (reset) section.scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    if (reset) list.replaceChildren(emptyState("Não foi possível carregar o perfil", error.message));
    toast(error.message);
    state.creatorLoadFailed = true;
    moreButton.hidden = false;
  } finally {
    state.creatorLoading = false;
    moreButton.disabled = false;
    moreButton.textContent = state.creatorLoadFailed ? "Tentar novamente" : "Carregar mais vídeos";
  }
}

$("#creatorLoadMore").addEventListener("click", () => {
  if (state.creatorLoadFailed) {
    state.creatorLoadFailed = false;
    loadCreatorVideos(true);
  } else {
    loadCreatorVideos(false);
  }
});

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

