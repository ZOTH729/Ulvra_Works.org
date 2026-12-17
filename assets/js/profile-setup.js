(() => {
  const $ = id => document.getElementById(id);
  let csrf = "";
  const alertBox = $("profileAlert");
  const showMessage = (message, error = true) => {
    alertBox.textContent = message;
    alertBox.classList.add("visible");
    alertBox.style.borderColor = error ? "#654848" : "#40505e";
    alertBox.style.color = error ? "#e0bcbc" : "#c5d3df";
  };
  fetch("/api/ulvra/auth/status").then(r => r.json()).then(data => {
    if (!data.authenticated) { location.replace("/register"); return; }
    csrf = data.csrf || "";
    $("previewName").textContent = data.user.display_name || "Seu nome";
    $("previewHandle").textContent = "@" + data.user.username + "@ulvra.org";
    $("profileBio").value = data.user.bio || "";
    if (data.user.avatar) $("avatarPreview").style.backgroundImage = "url('" + data.user.avatar + "')";
    if (data.user.banner) $("bannerPreview").style.backgroundImage = "url('" + data.user.banner + "')";
  }).catch(() => showMessage("Não foi possível carregar sua conta. Atualize a página."));

  const preview = (inputId, targetId) => $(inputId)?.addEventListener("change", event => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
      showMessage("Use uma imagem JPG, PNG ou WebP.");
      event.target.value = "";
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      showMessage("Cada imagem deve ter até 5 MB.");
      event.target.value = "";
      return;
    }
    const target = $(targetId);
    target.style.backgroundImage = "url('" + URL.createObjectURL(file) + "')";
    target.querySelector("svg")?.remove();
  });
  preview("avatarFile", "avatarPreview");
  preview("bannerFile", "bannerPreview");

  $("profileForm")?.addEventListener("submit", async event => {
    event.preventDefault();
    if (!csrf) { showMessage("Sessão inválida. Atualize a página."); return; }
    const button = $("profileForm").querySelector('[type="submit"]');
    button.disabled = true;
    button.textContent = "Salvando perfil...";
    try {
      const response = await fetch("/api/ulvra/profile", {
        method: "POST",
        headers: {"X-CSRF-Token": csrf},
        body: new FormData($("profileForm"))
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Não foi possível salvar o perfil.");
      location.replace("/");
    } catch (error) {
      showMessage(error.message || "Falha de conexão. Tente novamente.");
      button.disabled = false;
      button.textContent = "Concluir perfil";
    }
  });
  $("skipProfile")?.addEventListener("click", () => { location.replace("/"); });
  $("profileName")?.addEventListener("input", event => { $("previewName").textContent = event.target.value.trim() || "Seu nome"; });
})();