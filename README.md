# Abyssd.io

Interface web para pesquisa, inspeção e processamento de mídia com Python e yt-dlp.

## Requisitos
- Python 3.10+
- FFmpeg instalado e disponível no PATH
- Acesso à internet

## Instalação no Debian

O projeto inclui um instalador que prepara as dependências sem criar ambiente virtual:

\`\`\`bash
bash setup_debian.sh
\`\`\`

O script instala FFmpeg, Flask, pip e yt-dlp pelo APT e atualiza a biblioteca Python do yt-dlp no diretório do usuário. Ele pode ser executado novamente para atualizar as dependências.

## Executar

\`\`\`bash
python3 server.py
\`\`\`

Por padrão, o servidor escuta em \`127.0.0.1:9393\`. Para usar outra porta temporariamente, defina \`ABYSSD_PORT\` ao iniciar o servidor.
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
