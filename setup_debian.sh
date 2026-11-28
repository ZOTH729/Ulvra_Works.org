#!/usr/bin/env bash
set -Eeuo pipefail

# Instala as dependências do Abyssd.io no Debian, sem criar venv.
# Execute com: bash setup_debian.sh

if [[ "${EUID}" -eq 0 ]]; then
  echo "Execute como usuário normal. O script usa sudo quando necessário." >&2
  exit 1
fi

if [[ ! -f /etc/debian_version ]]; then
  echo "Este instalador foi preparado para Debian e derivados com APT." >&2
  exit 1
fi

if ! command -v sudo >/dev/null 2>&1; then
  echo "sudo não encontrado. Instale sudo ou execute as etapas do script manualmente." >&2
  exit 1
fi

echo "[1/4] Atualizando os índices do APT..."
sudo apt-get update

echo "[2/4] Instalando FFmpeg, Flask, pip e yt-dlp..."
sudo apt-get install -y ffmpeg python3-flask python3-pip yt-dlp

echo "[3/4] Atualizando a biblioteca yt-dlp usada pelo Python..."
python3 -m pip install --user --break-system-packages --upgrade yt-dlp

echo "[4/4] Conferindo as dependências..."
python3 - <<'PY'
import sys
import flask
import yt_dlp

print(f"Python: {sys.version.split()[0]}")
print(f"Flask: {flask.__version__ if hasattr(flask, '__version__') else 'instalado'}")
print(f"yt-dlp: {yt_dlp.version.__version__}")
print(f"Biblioteca yt-dlp: {yt_dlp.__file__}")
PY

echo
echo "Instalação concluída."
echo "Inicie o Abyssd.io com: python3 server.py"
echo "Endereço local: http://127.0.0.1:9393"
