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
├── requirements.txt
├── setup_debian.sh
└── README.md
```

## Aplicações

### Ulvra
Portal principal, acessível pela rota `/`.

### Abyssd.io
Interface de pesquisa, inspeção e processamento de mídia, acessível pela rota `/abyssd/`.

## Dependências

### Sistema (Debian)

- Python 3
- python3-pip
- FFmpeg (processamento, conversão e extração de áudio)
- Node.js (runtime JavaScript utilizado por recursos do yt-dlp)

### Python

As dependências Python estão declaradas em `requirements.txt`:

- Flask: servidor web e rotas da aplicação
- Pillow: validação, tratamento e conversão de imagens
- yt-dlp[default]: inspeção e processamento de URLs suportadas

## Instalação no Debian

O instalador configura os pacotes do sistema e instala as dependências Python no perfil do usuário. Não cria ambiente virtual.

```bash
bash setup_debian.sh
```

Para instalar as dependências Python manualmente:

```bash
python3 -m pip install --user --break-system-packages -r requirements.txt
```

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
