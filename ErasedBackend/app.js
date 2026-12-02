const fileInput = document.getElementById("file-input");
const dropArea = document.getElementById("drop-area");
const selectButton = document.getElementById("select-button");
const changeButton = document.getElementById("change-button");
const fileLine = document.getElementById("file-line");
const fileName = document.getElementById("file-name");
const previewGrid = document.getElementById("preview-grid");
const originalPreview = document.getElementById("original-preview");
const resultPreview = document.getElementById("result-preview");
const resultPlaceholder = document.getElementById("result-placeholder");
const statusBox = document.getElementById("status");
const statusText = document.getElementById("status-text");
const spinner = document.getElementById("spinner");
const actions = document.getElementById("actions");
const removeButton = document.getElementById("remove-button");
const resetButton = document.getElementById("reset-button");
const downloadButton = document.getElementById("download-button");
const readyLabel = document.getElementById("ready-label");

let selectedFile = null;
let originalUrl = null;
let resultUrl = null;
let busy = false;

function clearUrl(url) {
    if (url) URL.revokeObjectURL(url);
}

function setStatus(message, loading = false) {
    statusBox.hidden = !message;
    statusText.textContent = message;
    spinner.hidden = !loading;
}

function resetResult() {
    clearUrl(resultUrl);
    resultUrl = null;
    resultPreview.removeAttribute("src");
    resultPreview.hidden = true;
    resultPlaceholder.hidden = false;
    readyLabel.hidden = true;
    downloadButton.hidden = true;
}

function selectFile(file) {
    if (!file) return;
    const allowed = ["image/png", "image/jpeg", "image/webp"];
    if (!allowed.includes(file.type)) {
        setStatus("Formato não aceito. Use PNG, JPG ou WEBP.");
        return;
    }
    if (file.size > 15 * 1024 * 1024) {
        setStatus("A imagem ultrapassa o limite de 15 MB.");
        return;
    }
    selectedFile = file;
    clearUrl(originalUrl);
    originalUrl = URL.createObjectURL(file);
    originalPreview.src = originalUrl;
    fileName.textContent = file.name;
    fileLine.hidden = false;
    dropArea.hidden = true;
    previewGrid.hidden = false;
    actions.hidden = false;
    removeButton.hidden = false;
    removeButton.disabled = false;
    removeButton.textContent = "Remover fundo";
    resetResult();
    setStatus("");
}

async function removeBackground() {
    if (!selectedFile || busy) return;
    busy = true;
    removeButton.disabled = true;
    removeButton.textContent = "Processando...";
    setStatus("Analisando a imagem e removendo o fundo. Isso pode levar alguns instantes.", true);
    resetResult();

    const formData = new FormData();
    formData.append("image", selectedFile);

    try {
        const response = await fetch("/api/erased/remove", { method: "POST", body: formData });
        if (!response.ok) {
            let message = "Não foi possível processar a imagem.";
            try {
                const payload = await response.json();
                if (payload.error) message = payload.error;
            } catch (_) {}
            throw new Error(message);
        }
        const blob = await response.blob();
        resultUrl = URL.createObjectURL(blob);
        resultPreview.src = resultUrl;
        resultPreview.hidden = false;
        resultPlaceholder.hidden = true;
        readyLabel.hidden = false;
        downloadButton.href = resultUrl;
        downloadButton.hidden = false;
        removeButton.hidden = true;
        setStatus("Fundo removido. Seu PNG está pronto para baixar.");
    } catch (error) {
        setStatus(error.message || "Ocorreu um erro durante o processamento.");
        removeButton.disabled = false;
        removeButton.textContent = "Tentar novamente";
    } finally {
        busy = false;
    }
}

function resetAll() {
    if (busy) return;
    clearUrl(originalUrl);
    clearUrl(resultUrl);
    originalUrl = null;
    resultUrl = null;
    selectedFile = null;
    fileInput.value = "";
    originalPreview.removeAttribute("src");
    resetResult();
    fileLine.hidden = true;
    previewGrid.hidden = true;
    actions.hidden = true;
    dropArea.hidden = false;
    removeButton.hidden = false;
    removeButton.disabled = false;
    removeButton.textContent = "Remover fundo";
    setStatus("");
}

selectButton.addEventListener("click", () => fileInput.click());
changeButton.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
removeButton.addEventListener("click", removeBackground);
resetButton.addEventListener("click", resetAll);

["dragenter", "dragover"].forEach(type => dropArea.addEventListener(type, event => {
    event.preventDefault();
    dropArea.classList.add("dragging");
}));
["dragleave", "drop"].forEach(type => dropArea.addEventListener(type, event => {
    event.preventDefault();
    dropArea.classList.remove("dragging");
}));
dropArea.addEventListener("drop", event => selectFile(event.dataTransfer.files[0]));
