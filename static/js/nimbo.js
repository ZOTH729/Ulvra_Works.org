// Interações da interface Nimbo. O recebimento real será ligado ao backend após configurar o domínio e o SMTP.
(() => {
  const refreshButton = document.querySelector("#refreshInbox");
  const copyButton = document.querySelector("#copyAddress");

  // Os controles permanecem desativados até existir um endereço real associado a uma caixa.
  refreshButton?.addEventListener("click", () => {
    if (refreshButton.disabled) return;
  });

  copyButton?.addEventListener("click", async () => {
    const address = document.querySelector("#emailAddress")?.textContent?.trim();
    if (!address || address.includes("aguardando")) return;
    try {
      await navigator.clipboard.writeText(address);
      copyButton.textContent = "Copiado";
      window.setTimeout(() => { copyButton.textContent = "Copiar"; }, 1400);
    } catch {
      copyButton.textContent = "Falhou";
    }
  });
})();
