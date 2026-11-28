# Ulvra Works

Portal principal para reunir projetos e aplicações desenvolvidos pela Ulvra.

## Estrutura

```text
.
├── abyssd/
│   └── index.html
├── assets/
│   └── css/
│       └── style.css
├── static/
│   ├── css/
│   └── js/
├── downloads/
├── index.html
├── server.py
├── setup_debian.sh
└── README.md
```

## Aplicações

### Ulvra
Portal principal, acessível pela rota `/`.

### Abyssd.io
Interface de pesquisa, inspeção e processamento de mídia, acessível pela rota `/abyssd/`.

## Requisitos

- Python 3.10+
- FFmpeg
- Flask
- yt-dlp
- Acesso à internet

## Instalação no Debian

```bash
bash setup_debian.sh
```

O instalador prepara as dependências necessárias para executar a aplicação.

## Execução

```bash
python3 server.py
```

Por padrão, a aplicação utiliza a porta `9393`.

## API

As rotas da API permanecem disponíveis sob `/api/`.

## Dados locais

Os arquivos de downloads, banco de dados e logs de execução são mantidos localmente e não fazem parte do repositório Git.

## Uso responsável

Utilize os serviços respeitando os direitos autorais, as permissões dos titulares do conteúdo e os termos das plataformas utilizadas.
