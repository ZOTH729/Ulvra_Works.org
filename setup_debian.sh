#!/usr/bin/env bash
set -Eeuo pipefail

# Prepara as dependências do Ulvra Works e do Abyssd.io no Debian, sem venv.
# Execute como usuário normal: bash setup_debian.sh

if [[ "${EUID}" -eq 0 ]]; then
  echo "Execute como usuário normal. O script usa sudo quando necessário." >&2
  exit 1
fi

if [[ ! -f /etc/debian_version ]]; then
  echo "Este instalador foi preparado para Debian e derivados com APT." >&2
  exit 1
fi

if ! command -v sudo >/dev/null 2>&1; then
  echo "sudo não encontrado. Instale sudo ou execute as etapas manualmente." >&2
  exit 1
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REQUIREMENTS_FILE="${SCRIPT_DIR}/requirements.txt"

if [[ ! -f "${REQUIREMENTS_FILE}" ]]; then
  echo "Arquivo requirements.txt não encontrado em ${SCRIPT_DIR}." >&2
  exit 1
fi

echo "[1/4] Atualizando os índices do APT..."
sudo apt-get update

echo "[2/4] Instalando dependências do sistema (Python, pip, FFmpeg e Node.js)..."
sudo apt-get install -y python3 python3-pip ffmpeg nodejs

echo "[3/4] Instalando dependências Python listadas em requirements.txt..."
python3 -m pip install --user --break-system-packages --upgrade -r "${REQUIREMENTS_FILE}"

echo "[4/4] Conferindo as dependências..."
python3 - <<'PY'
import shutil
import sys
from importlib.metadata import version

import flask
import PIL
import yt_dlp

print(f"Python: {sys.version.split()[0]}")
print(f"Flask: {version('Flask')} ({flask.__file__})")
print(f"Pillow: {PIL.__version__} ({PIL.__file__})")
print(f"yt-dlp: {yt_dlp.version.__version__} ({yt_dlp.__file__})")

for executable in ("ffmpeg", "node"):
    path = shutil.which(executable)
    if path:
        print(f"{executable}: {path}")
    else:
        raise SystemExit(f"Dependência de sistema ausente: {executable}")
PY

echo
echo "Instalação concluída."
echo "Inicie o Ulvra Works com: python3 server.py"
echo "Endereço local padrão: http://127.0.0.1:9393"
