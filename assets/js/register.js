(() => {
  const $ = (id) => document.getElementById(id);
  const username = $("username");
  const emailLocal = $("emailLocal");
  const status = $("usernameStatus");
  const password = $("generatedPassword");
  const form = $("registerForm");
  const alertBox = $("formAlert");
  const cleanUsername = (value) => value.toLowerCase().replace(/[^a-z0-9._]/g, "").replace(/^\.+|\.+$/g, "").slice(0, 24);
  const generatePassword = () => {
    const alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%*-_";
    const bytes = new Uint8Array(24);
    crypto.getRandomValues(bytes);
    return Array.from(bytes, byte => alphabet[byte % alphabet.length]).join("");
  };
  if (username && emailLocal) {
    username.addEventListener("input", () => {
      const cleaned = cleanUsername(username.value);
      if (username.value !== cleaned) username.value = cleaned;
      emailLocal.textContent = cleaned || "seuusuario";
      if (!cleaned) { status.textContent = "Escolha um nome de usuário."; status.dataset.state = ""; }
      else if (cleaned.length < 3) { status.textContent = "Use pelo menos 3 caracteres."; status.dataset.state = "error"; }
      else { status.textContent = "O endereço será " + cleaned + "@ulvra.org. A disponibilidade será validada pelo servidor."; status.dataset.state = ""; }
    });
  }
  if (password) password.value = generatePassword();
  $("regeneratePassword")?.addEventListener("click", () => { password.value = generatePassword(); });
  $("copyPassword")?.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(password.value); $("copyPassword").textContent = "Copiada"; }
    catch { password.select(); document.execCommand("copy"); $("copyPassword").textContent = "Copiada"; }
  });
  const previewImage = (inputId, targetId, background = false) => {
    $(inputId)?.addEventListener("change", event => {
      const file = event.target.files?.[0];
      if (!file) return;
      if (!["image/jpeg","image/png","image/webp"].includes(file.type)) { alert("Use uma imagem JPG, PNG ou WebP."); event.target.value = ""; return; }
      if (file.size > 5 * 1024 * 1024) { alert("A imagem deve ter até 5 MB."); event.target.value = ""; return; }
      const url = URL.createObjectURL(file);
      const target = $(targetId);
      if (background) { target.style.backgroundImage = "url('" + url + "')"; target.querySelector("svg")?.remove(); }
      else { target.style.backgroundImage = "url('" + url + "')"; target.querySelector("svg")?.remove(); }
    });
  };
  previewImage("avatarFile","avatarPreview");
  previewImage("bannerFile","bannerPreview",true);
  $("profileName")?.addEventListener("input", event => { $("previewName").textContent = event.target.value.trim() || "Seu nome"; });
  $("username")?.addEventListener("input", event => { $("previewHandle").textContent = "@" + (event.target.value || "seuusuario") + "@ulvra.org"; });
  form?.addEventListener("submit", event => {
    event.preventDefault();
    alertBox.textContent = "A interface está preparada. A criação efetiva de contas será ativada quando a API de identidade e o serviço de e-mail estiverem implementados.";
    alertBox.classList.add("visible");
  });
})();