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
const processButton = document.getElementById("process-button");
const resetButton = document.getElementById("reset-button");
const downloadButton = document.getElementById("download-button");
const readyLabel = document.getElementById("ready-label");
const modeRemove = document.getElementById("mode-remove");
const modeUpscale = document.getElementById("mode-upscale");
const modeDescription = document.getElementById("mode-description");
const upscaleOptions = document.getElementById("upscale-options");
const upscaleScale = document.getElementById("upscale-scale");
const resultHeading = document.getElementById("result-heading");

let selectedFile = null;
let originalUrl = null;
let resultUrl = null;
let busy = false;
let mode = "remove";

function clearUrl(url) {
    if (url) URL.revokeObjectURL(url);
}

function setStatus(message, loading = false) {
    statusBox.hidden = !message;
    statusText.textContent = message;
    spinner.hidden = !loading;
}

function setMode(nextMode) {
    if (busy || (nextMode !== "remove" && nextMode !== "upscale")) return;
    mode = nextMode;
    modeRemove.classList.toggle("active", mode === "remove");
    modeUpscale.classList.toggle("active", mode === "upscale");
    modeRemove.setAttribute("aria-pressed", String(mode === "remove"));
    modeUpscale.setAttribute("aria-pressed", String(mode === "upscale"));
    upscaleOptions.hidden = mode !== "upscale";
    modeDescription.textContent = mode === "remove"
        ? "Envie uma imagem para separar o objeto ou a pessoa do fundo."
        : "Aumente a resolução e recupere detalhes com o Real-ESRGAN.";
    processButton.hidden = false;
    processButton.disabled = false;
    processButton.textContent = mode === "remove" ? "Remover fundo" : "Melhorar qualidade";
    resultHeading.textContent = mode === "remove" ? "SEM FUNDO" : "QUALIDADE MELHORADA";
    downloadButton.download = mode === "remove" ? "imagem-sem-fundo.png" : "imagem-melhorada.png";
    setStatus("");
    resetResult();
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
    processButton.hidden = false;
    processButton.disabled = false;
    processButton.textContent = mode === "remove" ? "Remover fundo" : "Melhorar qualidade";
    resetResult();
    setStatus("");
}

async function processImage() {
    if (!selectedFile || busy) return;

    // O modelo Real-ESRGAN tem um limite temporário para proteger a memória do servidor.
    if (mode === "upscale") {
        const width = originalPreview.naturalWidth;
        const height = originalPreview.naturalHeight;
        const pixels = width * height;
        if (width && height && pixels > 500000) {
            setStatus(
                `Imagem com ${width} × ${height} (${pixels.toLocaleString("pt-BR")} pixels). O limite atual do melhoramento é de 500.000 pixels. Reduza a resolução da imagem e tente novamente.`
            );
            return;
        }
    }

    busy = true;
    processButton.disabled = true;
    processButton.textContent = "Processando...";
    setStatus(
        mode === "remove"
            ? "Analisando a imagem e removendo o fundo. Isso pode levar alguns instantes."
            : "Preparando o modelo e aumentando a resolução. Na primeira utilização, o modelo será baixado uma vez.",
        true
    );
    resetResult();

    const formData = new FormData();
    formData.append("image", selectedFile);
    const endpoint = mode === "remove" ? "/api/erased/remove" : "/api/erased/upscale";
    if (mode === "upscale") formData.append("scale", upscaleScale.value);

    const controller = new AbortController();
    const requestTimeout = setTimeout(() => controller.abort(), 180000);

    try {
        const response = await fetch(endpoint, {
            method: "POST",
            body: formData,
            signal: controller.signal
        });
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
        downloadButton.download = mode === "remove"
            ? "imagem-sem-fundo.png"
            : `imagem-melhorada-${upscaleScale.value}x.png`;
        downloadButton.hidden = false;
        processButton.hidden = true;
        setStatus(mode === "remove"
            ? "Fundo removido. Seu PNG está pronto para baixar."
            : `Imagem ampliada em ${upscaleScale.value}×. Seu PNG está pronto para baixar.`);
    } catch (error) {
        setStatus(error.message || "Ocorreu um erro durante o processamento.");
        processButton.disabled = false;
        processButton.textContent = "Tentar novamente";
    } catch (error) {
        if (error.name === "AbortError") {
            setStatus("O processamento excedeu 3 minutos. O servidor pode estar baixando o modelo ou sem memória suficiente. Verifique o terminal do servidor.");
        } else {
            setStatus(error.message || "Ocorreu um erro durante o processamento.");
        }
        processButton.hidden = false;
        processButton.disabled = false;
        processButton.textContent = "Tentar novamente";
    } finally {
        clearTimeout(requestTimeout);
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
    processButton.hidden = false;
    processButton.disabled = false;
    processButton.textContent = mode === "remove" ? "Remover fundo" : "Melhorar qualidade";
    setStatus("");
}

selectButton.addEventListener("click", () => fileInput.click());
changeButton.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
processButton.addEventListener("click", processImage);
resetButton.addEventListener("click", resetAll);
modeRemove.addEventListener("click", () => setMode("remove"));
modeUpscale.addEventListener("click", () => setMode("upscale"));

["dragenter", "dragover"].forEach(type => dropArea.addEventListener(type, event => {
    event.preventDefault();
    dropArea.classList.add("dragging");
}));
["dragleave", "drop"].forEach(type => dropArea.addEventListener(type, event => {
    event.preventDefault();
    dropArea.classList.remove("dragging");
}));
dropArea.addEventListener("drop", event => selectFile(event.dataTransfer.files[0]));
