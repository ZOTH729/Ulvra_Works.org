(() => {
  const $ = id => document.getElementById(id);
  const form = $("loginForm");
  const alertBox = $("loginAlert");
  let csrf = "";
  const showError = message => {
    alertBox.textContent = message;
    alertBox.classList.add("visible");
  };
  fetch("/api/ulvra/auth/status").then(r => r.json()).then(data => {
    csrf = data.csrf || "";
    if (data.authenticated) location.replace("/");
  }).catch(() => showError("Não foi possível conectar ao serviço Ulvra."));

  form?.addEventListener("submit", async event => {
    event.preventDefault();
    if (!csrf) { showError("Sessão inválida. Atualize a página."); return; }
    const button = $("loginSubmit");
    button.disabled = true;
    button.textContent = "Entrando...";
    try {
      const response = await fetch("/api/ulvra/auth/login", {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
        body: JSON.stringify({identity: $("identity").value, password: $("password").value})
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Não foi possível entrar.");
      location.replace(data.next || "/");
    } catch (error) {
      showError(error.message || "Falha de conexão. Tente novamente.");
      button.disabled = false;
      button.textContent = "Entrar";
    }
  });
})();