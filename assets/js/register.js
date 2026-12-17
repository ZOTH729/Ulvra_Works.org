(() => {
  const $ = id => document.getElementById(id);
  const form = $("registerForm");
  const username = $("username");
  const emailLocal = $("emailLocal");
  const status = $("usernameStatus");
  const password = $("generatedPassword");
  const alertBox = $("formAlert");
  const submit = form?.querySelector('[type="submit"]');
  let csrf = "";
  let created = false;

  const cleanUsername = value => value.toLowerCase().replace(/[^a-z0-9._]/g, "").replace(/^[._]+|[._]+$/g, "").slice(0, 24);
  const showMessage = (message, error = true) => {
    alertBox.textContent = message;
    alertBox.classList.add("visible");
    alertBox.style.borderColor = error ? "#654848" : "#40505e";
    alertBox.style.color = error ? "#e0bcbc" : "#c5d3df";
  };

  fetch("/api/ulvra/auth/status").then(r => r.json()).then(data => {
    csrf = data.csrf || "";
    if (data.authenticated) location.replace("/register/profile");
  }).catch(() => showMessage("Não foi possível conectar ao serviço Ulvra. Atualize a página e tente novamente."));

  username?.addEventListener("input", () => {
    const cleaned = cleanUsername(username.value);
    if (username.value !== cleaned) username.value = cleaned;
    emailLocal.textContent = cleaned || "seuusuario";
    if (!cleaned) {
      status.textContent = "Escolha um nome de usuário.";
      status.dataset.state = "";
    } else if (cleaned.length < 3) {
      status.textContent = "Use pelo menos 3 caracteres.";
      status.dataset.state = "error";
    } else {
      status.textContent = "Seu endereço será " + cleaned + "@ulvra.org.";
      status.dataset.state = "";
    }
  });

  $("copyPassword")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(password.value);
      $("copyPassword").textContent = "Copiada";
    } catch {
      password.select();
      document.execCommand("copy");
      $("copyPassword").textContent = "Copiada";
    }
  });

  form?.addEventListener("submit", async event => {
    event.preventDefault();
    if (created) {
      location.href = "/register/profile";
      return;
    }
    if (!csrf) {
      showMessage("A sessão ainda não foi inicializada. Atualize a página.");
      return;
    }
    const name = $("profileName").value.trim();
    const handle = username.value.trim();
    if (name.length < 2 || handle.length < 3) {
      showMessage("Preencha seu nome e escolha um usuário válido.");
      return;
    }
    submit.disabled = true;
    submit.textContent = "Criando conta...";
    try {
      const response = await fetch("/api/ulvra/auth/register", {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
        body: JSON.stringify({name, username: handle})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Não foi possível criar sua conta.");
      csrf = data.csrf;
      password.value = data.generated_password;
      $("copyPassword").disabled = false;
      created = true;
      showMessage("Conta criada. Copie e guarde sua senha agora. Depois, continue para personalizar seu perfil.", false);
      submit.innerHTML = 'Continuar para o perfil <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
    } catch (error) {
      showMessage(error.message || "Falha de conexão. Tente novamente.");
      submit.textContent = "Continuar";
      submit.disabled = false;
      return;
    }
    submit.disabled = false;
  });
})();