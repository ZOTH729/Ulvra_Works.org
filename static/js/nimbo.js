// Interface do Nimbo: criação e consulta de caixas temporárias.
(() => {
  const createButton = document.querySelector("#createInbox");
  const refreshButton = document.querySelector("#refreshInbox");
  const copyButton = document.querySelector("#copyAddress");
  const addressLabel = document.querySelector("#emailAddress");
  const countLabel = document.querySelector("#messageCount");
  const feedback = document.querySelector("#inboxFeedback");
  const messageList = document.querySelector("#messageList");
  const emptyState = document.querySelector("#emptyState");
  const statusLabel = document.querySelector("#inboxStatus");
  const TOKEN_KEY = "nimbo_access_token";
  let accessToken = sessionStorage.getItem(TOKEN_KEY);

  function setFeedback(message, isError = false) {
    feedback.textContent = message;
    feedback.dataset.error = isError ? "true" : "false";
  }

  function renderMessages(messages) {
    messageList.replaceChildren();
    countLabel.textContent = `${messages.length} mensagem(ns)`;
    emptyState.hidden = messages.length > 0;
    for (const message of messages) {
      const item = document.createElement("article");
      item.className = "message-item";
      const heading = document.createElement("div");
      heading.className = "message-heading";
      const subject = document.createElement("strong");
      subject.textContent = message.subject || "(sem assunto)";
      const sender = document.createElement("span");
      sender.textContent = message.sender || "Remetente desconhecido";
      const body = document.createElement("p");
      body.textContent = message.text || "Esta mensagem não possui versão em texto.";
      heading.append(subject, sender);
      item.append(heading, body);
      messageList.append(item);
    }
  }

  async function loadInbox() {
    if (!accessToken) return;
    refreshButton.disabled = true;
    try {
      const response = await fetch("/api/nimbo/inbox", {
        headers: { "Accept": "application/json", "Authorization": `Bearer ${accessToken}` }, cache: "no-store"
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Não foi possível consultar a caixa.");
      addressLabel.textContent = data.inbox.address;
      copyButton.disabled = false;
      refreshButton.disabled = false;
      createButton.textContent = "Nova caixa";
      statusLabel.innerHTML = "<i></i> Caixa ativa";
      renderMessages(data.inbox.messages || []);
      setFeedback(`Esta caixa expira em ${new Date(data.inbox.expires_at).toLocaleString("pt-BR")}.`);
    } catch (error) {
      sessionStorage.removeItem(TOKEN_KEY);
      accessToken = null;
      addressLabel.textContent = "Caixa expirada";
      copyButton.disabled = true;
      refreshButton.disabled = true;
      statusLabel.innerHTML = "<i></i> Caixa indisponível";
      renderMessages([]);
      setFeedback(error.message, true);
    }
  }

  createButton.addEventListener("click", async () => {
    createButton.disabled = true;
    createButton.textContent = "Criando...";
    setFeedback("Solicitando um novo endereço...");
    try {
      const response = await fetch("/api/nimbo/inboxes", {
        method: "POST", headers: { "Accept": "application/json" }, cache: "no-store"
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Não foi possível criar o endereço.");
      accessToken = data.inbox.access_token;
      sessionStorage.setItem(TOKEN_KEY, accessToken);
      addressLabel.textContent = data.inbox.address;
      copyButton.disabled = false;
      refreshButton.disabled = false;
      createButton.textContent = "Nova caixa";
      statusLabel.innerHTML = "<i></i> Caixa ativa";
      renderMessages([]);
      setFeedback(`Caixa criada. Expira em ${new Date(data.inbox.expires_at).toLocaleString("pt-BR")}.`);
    } catch (error) {
      createButton.textContent = "Criar endereço";
      setFeedback(error.message, true);
    } finally {
      createButton.disabled = false;
    }
  });

  refreshButton.addEventListener("click", loadInbox);
  copyButton.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(addressLabel.textContent.trim());
      copyButton.textContent = "Copiado";
      window.setTimeout(() => { copyButton.textContent = "Copiar"; }, 1400);
    } catch {
      setFeedback("Não foi possível copiar. Selecione o endereço manualmente.", true);
    }
  });

  if (accessToken) loadInbox();
})();
