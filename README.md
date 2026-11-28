# Abyssd.io

Interface web para pesquisa, inspeção e processamento de mídia com Python e yt-dlp.

## Requisitos
- Python 3.10+
- FFmpeg instalado e disponível no PATH
- Acesso à internet

## Instalação no Debian
\`\`\`bash
sudo apt update
sudo apt install ffmpeg
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
\`\`\`

## Executar
\`\`\`bash
python3 server.py
\`\`\`
Por padrão, o servidor escuta em \`127.0.0.1:9392\`.

## Primeira versão
- Pesquisa por nome usando pesquisa do YouTube via yt-dlp.
- Inspeção de links do YouTube e SoundCloud.
- Download de vídeo ou extração de áudio.
- Progresso e histórico em memória.
- Arquivos em diretórios temporários por tarefa.
- Remoção após a transferência e expiração automática.
- Não importa cookies de navegadores.

O histórico é mantido apenas em memória e se perde quando o processo reinicia.

## Uso responsável
Use o serviço somente com conteúdo que você criou, que esteja em domínio público ou cujo download você tenha autorização para realizar. Respeite os direitos autorais e os termos das plataformas.

## Implantação
O servidor Flask embutido é apenas para desenvolvimento. Para disponibilizar publicamente, use WSGI de produção, HTTPS, limites de rede e controles contra abuso. Não exponha diretamente a porta de desenvolvimento à internet.
