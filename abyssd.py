#!/usr/bin/env python3
"""
abyssd v4.8 — o daemon que devora mídia do abismo.
Menu numérico, animações, painel centralizado, paleta abissal.
Node via nvm detectado + player_client configurável.
"""

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode, parse_qs, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree

# ═══════════════════════════════════════════════════════════
#  PALETA ABISSD
# ═══════════════════════════════════════════════════════════
class C:
    RESET     = "\033[0m"
    BOLD      = "\033[1m"
    DIM       = "\033[2m"

    # ── núcleo do abismo ────────────────────────────────
    ABISMO    = "\033[38;5;93m"    # roxo profundo (bordas)
    POLVO     = "\033[38;5;171m"   # magenta abissal (logo)
    CIANO     = "\033[38;5;51m"    # ciano elétrico (títulos)
    CIANO_SUAVE = "\033[38;5;87m"  # ciano suave (menu)
    OURO      = "\033[38;5;220m"   # amarelo-ouro (config)
    VERDE     = "\033[38;5;82m"    # verde neon (sucesso)
    MENTA     = "\033[38;5;121m"   # verde-menta (prompt)
    VERMELHO  = "\033[38;5;160m"   # vermelho-sangue (erro)
    CINZA     = "\033[38;5;245m"   # cinza-azulado (secundário)
    BRANCO    = "\033[38;5;255m"

    # ── fundos de animação ──────────────────────────────
    BG_OK     = "\033[48;5;22m"    # verde escuro
    BG_ERR    = "\033[48;5;52m"    # vinho

HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"
ALT_SCREEN  = "\033[?1049h"
MAIN_SCREEN = "\033[?1049l"

def clear():
    sys.stdout.write("\033[2J\033[H"); sys.stdout.flush()

def term_size():
    s = shutil.get_terminal_size((100, 30))
    return s.columns, s.lines

def cprint(text="", color=C.CIANO, end="\n"):
    sys.stdout.write(f"{color}{text}{C.RESET}{end}"); sys.stdout.flush()

# ═══════════════════════════════════════════════════════════
#  CENTRALIZAÇÃO
# ═══════════════════════════════════════════════════════════
def _visible_len(s: str) -> int:
    return len(re.sub(r"\033\[[0-9;]*m", "", s))

def center_print(text: str = "", color: str = C.CIANO):
    w, _ = term_size()
    pad = max(0, (w - _visible_len(text)) // 2)
    sys.stdout.write(" " * pad + f"{color}{text}{C.RESET}\n")
    sys.stdout.flush()

def vcenter_pad(block_lines: int):
    _, h = term_size()
    pad = max(0, (h - block_lines) // 2 - 1)
    for _ in range(pad):
        print()

# ═══════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════
CONFIG_DIR  = Path.home() / ".config" / "abyssd"
CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULT_CONFIG = {
    "download_dir": str(Path.home() / "Downloads"),
    "video_container": "mkv",
    "audio_format": "mp3",
    "sponsorblock": True,
    "embed_thumbnail": True,
    "embed_metadata": True,
    "cookies_from_browser": "brave",
    "player_client": "default",
}

# ── Node: tenta nvm primeiro, cai para o PATH se não achar ──
_NVM_NODE = Path.home() / ".nvm/versions/node/v22.23.3/bin/node"
NODE_PATH = str(_NVM_NODE) if _NVM_NODE.exists() else shutil.which("node")

def load_config() -> dict:
    cfg = DEFAULT_CONFIG.copy()
    if CONFIG_FILE.exists():
        try: cfg.update(json.loads(CONFIG_FILE.read_text()))
        except Exception: pass
    return cfg

def save_config(cfg: dict):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))

# ═══════════════════════════════════════════════════════════
#  ANIMAÇÕES
# ═══════════════════════════════════════════════════════════
class Spinner:
    FRAMES = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    COLORS = [C.CIANO, C.POLVO, C.OURO, C.MENTA]

    def __init__(self, msg="Carregando"):
        self.msg = msg
        self.running = False
        self.thread = None
        self._lock = threading.Lock()

    def _run(self):
        i = 0
        while self.running:
            f = self.FRAMES[i % len(self.FRAMES)]
            col = self.COLORS[(i // 3) % len(self.COLORS)]
            with self._lock:
                sys.stdout.write(f"\r{col}{f}{C.RESET} {self.msg}…")
                sys.stdout.flush()
            time.sleep(0.08)
            i += 1

    def __enter__(self):
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.running = False
        if self.thread: self.thread.join(timeout=0.3)
        with self._lock:
            sys.stdout.write("\r\033[K"); sys.stdout.flush()

def success_anim(msg="Concluído"):
    sys.stdout.write(f"{C.BG_OK}{' ' * 60}{C.RESET}\r"); sys.stdout.flush()
    time.sleep(0.06)
    sys.stdout.write("\033[2K\r"); sys.stdout.flush()
    for p in (f"{C.VERDE}▸{C.RESET}",
              f"{C.VERDE}▸▸{C.RESET}",
              f"{C.VERDE}✔{C.RESET}",
              f"{C.BOLD}{C.VERDE}✔ {msg}{C.RESET}"):
        sys.stdout.write("\r\033[2K" + p); sys.stdout.flush()
        time.sleep(0.10)
    print()

def error_anim(msg="Erro"):
    sys.stdout.write(f"{C.BG_ERR}{' ' * 60}{C.RESET}\r"); sys.stdout.flush()
    time.sleep(0.06)
    sys.stdout.write("\033[2K\r"); sys.stdout.flush()
    cprint(f"{C.BOLD}{C.VERMELHO}✖ {msg}{C.RESET}")

# ═══════════════════════════════════════════════════════════
#  ASCII grande — abyssd
# ═══════════════════════════════════════════════════════════
BIG_ART = r"""
▄▄▄▄▄▄▄▄▄▄▄▄    ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄    ▄▄▄▄▄▄▄▄  ▄▄▄▄▄▄▄▄     ▄▄▄▄▄▄▄▄▄▄▄▄▄▄     ▄▄▄▄▄▄▄▄▄▄▄▄▄▄ ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄   
 ▄▀            ▀▄  ▄              ▀▄  ▄      ▓  ▄      █  ▄▀▀             ░  ▄▀▀             ░ ▄              ▀▄ 
▐▌              ▐▌ █               ▐▌ █      ▒  ▒     ▒█ ▐▌     ▄▄▄▄     ▒▒ ▐▌     ▄▄▄▄     ▒▒ █               ▐▌
▓               ░█ ▓      ▒▀▀░     ░█ ▓      ░  ░     ░█ █      ░  ░     ░▓ █      ░  ░     ░▓ ▓      ▒▀▀░     ░█
▒      █▀▀▄      █ ▒      ░  ▒     ▐▌ ▒      █  █      █ ▒      ▒  ▀▀▀▀▀▀▀▀ ▒      ▒  ▀▀▀▀▀▀▀▀ ▒      ░  ▒      █
░      █▄▄▒    ┼┼█ ░      ▀▀▀▀    ▄▀  ▐▌     █▄▄█     ┼░ ▐▌      ▀▄▄▄▄▄▄    ▐▌      ▀▄▄▄▄▄▄    ░      █  █▄     █
█┼            ┼┼┼█ █┼┼    ▒▀▀▀▄   ▀▄   ▀▄            ┼┼▒  ▀▄▄         ┼┼▀▄   ▀▄▄         ┼┼▀▄  █┼┼    █   ░    ┼░
█┼┼   ┼█▀▀█┼   ┼┼█ █┼┼┼┼ ┼▓   ░    ▐▌    ▀▀▀▀▀▀▀█┼  ┼┼┼▓     ▀▀▀▀▀▄▄┼├├┼├├▌     ▀▀▀▀▀▄▄┼├├┼├├▌ █┼┼┼┼ ┼█   ▒  ┼┼┼▒
█┼┼┼┼┼┼░  █┼┼┼ ┼┼░ █┼┼┼┼┼┼▒   ▓┼┼ ┼┼░ ▓▀▀▀▀▀▀▓  ▒┼  ┼┼┼█ ▀▀▀▀▀▀▀░  ▒┼├├┼├├▓ ▀▀▀▀▀▀▀░  ▒┼├├┼├├▓ █┼┼┼┼┼┼█   ▓┼┼┼┼┼▓
█┼┼┼┼┼┼▒  █┼┼┼┼┼┼▒ █┼┼┼┼┼┼░▄▄▄▀┼┼┼┼▐▌ ▒┼┼┼┼┼┼▀▀▀▀┼┼┼┼┼▐▌ ▒┼┼├┼┼┼▒▄▄▓┼┼├┼┼▐▌ ▒┼┼├┼┼┼▒▄▄▓┼┼├┼┼▐▌ █┼┼┼┼┼┼█▄▄▄▀┼┼┼┼▐▌
█┼┼┼┼┼┼▓  █┼┼┼┼┼┼▓ █┼┼┼┼┼┼┼┼┼┼┼┼┼┼▄▀  ░┼┼┼┼┼┼┼┼┼┼┼┼┼┼▄▀  ░┼├┼┼┼┼┼┼┼┼┼┼┼┼▄▀  ░┼├┼┼┼┼┼┼┼┼┼┼┼┼▄▀  █┼┼┼┼┼┼┼┼┼┼┼┼┼┼▄▀ 
▀▀▀▀▀▀▀▀  ▀▀▀▀▀▀▀▀ ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀    ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀    ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀    ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀    ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀   
""".splitlines()

# ═══════════════════════════════════════════════════════════
#  MENU
# ═══════════════════════════════════════════════════════════
MENU_ITEMS = [
    ("1", "🎬", "Baixar vídeo",           C.CIANO_SUAVE),
    ("2", "🎵", "Baixar áudio original",  C.CIANO_SUAVE),
    ("3", "🎧", "Baixar áudio em MP3",    C.CIANO_SUAVE),
    ("4", "📃", "Baixar playlist",        C.CIANO_SUAVE),
    ("5", "💬", "Baixar com legendas",    C.CIANO_SUAVE),
    ("6", "✂ ", "Baixar trecho (corte)",  C.CIANO_SUAVE),
    ("7", "📚", "Baixar em lote (.txt)",  C.CIANO_SUAVE),
    ("8", "⚙ ", "Configurações",          C.OURO),
    ("9", "❓", "Ajuda",                  C.CINZA),
    ("0", "🚪", "Sair",                   C.VERMELHO),
]

def draw_panel(cfg):
    w, _ = term_size()
    total_lines = 2 + len(BIG_ART) + 6 + len(MENU_ITEMS) + 6
    vcenter_pad(total_lines)

    art_w = max((_visible_len(l) for l in BIG_ART), default=0)

    if art_w + 4 <= w:
        inner = max(w - 2, art_w + 4)
        center_print("╔" + "═" * inner + "╗", C.ABISMO)
        center_print("║" + " " * inner + "║", C.ABISMO)
        for line in BIG_ART:
            pad = max(0, (inner - len(line)) // 2)
            center_print("║" + " " * pad + C.POLVO + line + C.RESET +
                         " " * (inner - pad - len(line)) + "║", C.ABISMO)
        center_print("║" + " " * inner + "║", C.ABISMO)
        tag = "v4.8 · o daemon que devora mídia do abismo"
        pad = max(0, (inner - len(tag)) // 2)
        center_print("║" + " " * pad + C.CIANO + tag + C.RESET +
                     " " * (inner - pad - len(tag)) + "║", C.ABISMO)
        center_print("╚" + "═" * inner + "╝", C.ABISMO)
    else:
        for line in BIG_ART:
            center_print(line, C.POLVO)
        center_print("v4.8 · o daemon que devora mídia do abismo", C.CIANO)
        center_print("─" * min(w - 4, art_w), C.ABISMO)

    center_print(f"📁 {cfg['download_dir']}", C.CINZA)
    print()

    for num, icon, label, color in MENU_ITEMS:
        linha = f"{num}) {icon}  {label}"
        center_print(linha, color)

    print()

# ═══════════════════════════════════════════════════════════
#  BASE YT-DLP
# ═══════════════════════════════════════════════════════════
def base_opts(cfg):
    opts = ["--remote-components", "ejs:github",
            "--no-warnings", "--newline"]
    if cfg.get("cookies_from_browser"):
        opts += ["--cookies-from-browser", cfg["cookies_from_browser"]]
    if NODE_PATH:
        opts += ["--js-runtimes", f"node:{NODE_PATH}"]
    pc = (cfg.get("player_client") or "default").strip()
    if pc and pc != "default":
        opts += ["--extractor-args", f"youtube:player_client={pc}"]
    return opts

def _run_ytdlp_subprocess(cmd):
    proc = subprocess.Popen(cmd, preexec_fn=os.setsid)
    try:
        return proc.wait()
    except KeyboardInterrupt:
        try: os.killpg(os.getpgid(proc.pid), signal.SIGINT)
        except Exception: pass
        try: return proc.wait(timeout=2)
        except Exception:
            try: os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception: pass
            return 130

def exec_ytdlp(args, cfg, label="Baixando"):
    cmd = ["yt-dlp", *base_opts(cfg), *args]
    cprint(f"\n{C.DIM}$ {' '.join(cmd)}{C.RESET}\n")
    try:
        with Spinner(label):
            rc = _run_ytdlp_subprocess(cmd)
    except KeyboardInterrupt:
        print(); error_anim("Cancelado"); return False
    if rc == 0:
        success_anim("Concluído com sucesso"); return True
    error_anim(f"yt-dlp saiu com código {rc}")
    return False

# ═══════════════════════════════════════════════════════════
#  PROMPTS
# ═══════════════════════════════════════════════════════════
def ask(prompt, default=None):
    hint = f" {C.DIM}[{default}]{C.RESET}" if default else ""
    try:
        v = input(f"{C.MENTA}➜ {C.RESET}{prompt}{hint}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print(); return ""
    return v if v else (default or "")

def ask_yesno(prompt, default=True):
    suf = "S/n" if default else "s/N"
    r = ask(f"{prompt} [{suf}]").lower()
    if not r: return default
    return r.startswith("s") or r.startswith("y")

def pause(msg="Enter para voltar ao menu..."):
    try: input(f"\n{C.DIM}{msg}{C.RESET}")
    except (EOFError, KeyboardInterrupt): pass

def check_deps():
    missing = [p for p in ("yt-dlp","ffmpeg") if not shutil.which(p)]
    if missing:
        error_anim(f"Dependência(s) ausente(s): {', '.join(missing)}")
        cprint("  pip install yt-dlp | sudo apt install ffmpeg", C.CINZA)
        return False
    return True

# ═══════════════════════════════════════════════════════════
#  AÇÕES
# ═══════════════════════════════════════════════════════════
def tpl(cfg):
    return str(Path(cfg["download_dir"]).expanduser() / "%(title)s.%(ext)s")

def build_common(cfg, sb=None):
    opts = ["-o", tpl(cfg)]
    if (cfg["sponsorblock"] if sb is None else sb):
        opts += ["--sponsorblock-remove", "sponsor,selfpromo"]
    if cfg["embed_metadata"]:  opts += ["--embed-metadata"]
    if cfg["embed_thumbnail"]: opts += ["--embed-thumbnail"]
    return opts

def collect_urls():
    raw = ask("URL(s) — separe por espaço ou vírgula")
    return [u.strip() for u in re.split(r"[,\s]+", raw) if u.strip()]

def video_info(url, cfg):
    try:
        with Spinner("Consultando vídeo"):
            out = subprocess.run(
                ["yt-dlp", *base_opts(cfg), "-J", "--no-playlist", url],
                capture_output=True, text=True, timeout=60,
            ).stdout
        return json.loads(out) if out else {}
    except Exception:
        return {}

def show_info(info):
    if not info: return
    dur = int(info.get("duration") or 0)
    m, s = divmod(dur, 60)
    cprint(f"\n  {C.BOLD}{C.CIANO}{info.get('title','?')}{C.RESET}", C.BRANCO)
    cprint(f"    • Canal: {info.get('uploader','?')}", C.CINZA)
    cprint(f"    • Duração: {m}m{s:02d}s", C.CINZA)

def list_heights(info):
    hs = {f.get("height") for f in info.get("formats") or []
          if isinstance(f.get("height"), int) and f["height"] > 0}
    return sorted(hs)

def baixar_video(cfg):
    urls = collect_urls()
    if not urls: return
    info = video_info(urls[0], cfg)
    show_info(info)
    heights = list_heights(info) or [1080]
    cprint("\n  Resoluções:", C.CIANO_SUAVE)
    for i, h in enumerate(heights, 1):
        cprint(f"    {i}) {h}p", C.CINZA)
    cprint("    0) Melhor disponível ★", C.CINZA)
    esc = ask("Escolha", default="0")
    if esc == "0": fmt = "bv*+ba/b"
    elif esc.isdigit() and 1 <= int(esc) <= len(heights):
        h = heights[int(esc)-1]
        fmt = f"bv*[height<={h}]+ba/b[height<={h}]"
    else:
        error_anim("Opção inválida"); return
    for u in urls:
        exec_ytdlp(["-f", fmt, "--merge-output-format", cfg["video_container"],
                    *build_common(cfg), u], cfg, label="Baixando vídeo")

def baixar_audio(cfg, mp3):
    urls = collect_urls()
    if not urls: return
    for u in urls:
        args = ["-f","ba/bestaudio", *build_common(cfg)]
        if mp3:
            args += ["-x","--audio-format", cfg["audio_format"],"--audio-quality","0"]
        args.append(u)
        exec_ytdlp(args, cfg, label="Extraindo áudio")

def baixar_playlist(cfg):
    url = ask("URL da playlist")
    if not url: return
    ini = ask("Item inicial", default="1")
    fim = ask("Item final (vazio = até o fim)", default="")
    rng = f"{ini}-{fim}" if fim else f"{ini}-"
    exec_ytdlp(["--playlist-items", rng, "-f","bv*+ba/b",
                "--merge-output-format", cfg["video_container"],
                *build_common(cfg), url], cfg, label="Baixando playlist")

def baixar_com_legendas(cfg):
    url = ask("URL do vídeo")
    if not url: return
    langs = ask("Idiomas (ex: pt,en)", default="pt,en")
    exec_ytdlp(["-f","bv*+ba/b",
                "--merge-output-format", cfg["video_container"],
                "--write-subs","--write-auto-subs",
                "--sub-langs", langs,"--embed-subs",
                *build_common(cfg), url], cfg, label="Baixando + legendas")

def baixar_trecho(cfg):
    url = ask("URL do vídeo")
    if not url: return
    ini = ask("Início (HH:MM:SS)", default="00:00:00")
    fim = ask("Fim (HH:MM:SS)")
    if not fim: error_anim("Fim obrigatório"); return
    exec_ytdlp(["-f","bv*+ba/b",
                "--merge-output-format", cfg["video_container"],
                "--download-sections", f"*{ini}-{fim}",
                "--force-keyframes-at-cuts",
                *build_common(cfg), url], cfg, label="Cortando trecho")

def baixar_lote(cfg):
    path = ask("Arquivo .txt com URLs")
    p = Path(path).expanduser()
    if not p.is_file(): error_anim("Arquivo não encontrado"); return
    urls = [l.strip() for l in p.read_text().splitlines()
            if l.strip() and not l.startswith("#")]
    if not urls: error_anim("Nenhuma URL"); return
    cprint(f"  {len(urls)} URL(s) na fila.", C.CINZA)
    for i, u in enumerate(urls, 1):
        cprint(f"\n[{i}/{len(urls)}] {u}", C.CIANO_SUAVE)
        exec_ytdlp(["-f","bv*+ba/b",
                    "--merge-output-format", cfg["video_container"],
                    *build_common(cfg), u], cfg, label=f"Lote {i}/{len(urls)}")

def config_menu(cfg):
    clear()
    center_print("⚙  Configurações", C.OURO)
    print()
    items = [
        ("Pasta de destino",      cfg["download_dir"]),
        ("Container de vídeo",    cfg["video_container"]),
        ("Formato de áudio",      cfg["audio_format"]),
        ("SponsorBlock",          "on" if cfg["sponsorblock"] else "off"),
        ("Embutir thumbnail",     "on" if cfg["embed_thumbnail"] else "off"),
        ("Embutir metadados",     "on" if cfg["embed_metadata"] else "off"),
        ("Cookies do navegador",  cfg["cookies_from_browser"] or "off"),
        ("Player client YouTube", cfg.get("player_client", "default")),
    ]
    for i, (k, v) in enumerate(items, 1):
        center_print(f"{i}) {k:<24} : {v}", C.CINZA)
    center_print("0) Voltar", C.CINZA)
    op = ask("Escolha", default="0")
    if op == "1":
        novo = ask("Nova pasta", default=cfg["download_dir"])
        Path(novo).expanduser().mkdir(parents=True, exist_ok=True)
        cfg["download_dir"] = novo
    elif op == "2": cfg["video_container"] = ask("mkv/mp4/webm", default=cfg["video_container"])
    elif op == "3": cfg["audio_format"]    = ask("mp3/m4a/opus/flac/wav", default=cfg["audio_format"])
    elif op == "4": cfg["sponsorblock"]    = ask_yesno("Remover patrocínio?", cfg["sponsorblock"])
    elif op == "5": cfg["embed_thumbnail"] = ask_yesno("Embutir thumbnail?", cfg["embed_thumbnail"])
    elif op == "6": cfg["embed_metadata"]  = ask_yesno("Embutir metadados?", cfg["embed_metadata"])
    elif op == "7":
        b = ask("firefox/chrome/chromium/edge/brave/none",
                default=cfg["cookies_from_browser"] or "none")
        cfg["cookies_from_browser"] = "" if b.lower() == "none" else b
    elif op == "8":
        pc = ask("default | default,web_safari | android | mweb | tv",
                 default=cfg.get("player_client", "default"))
        cfg["player_client"] = (pc or "default").strip()
    else:
        return
    save_config(cfg)
    success_anim("Configuração salva")

def help_screen():
    clear()
    center_print("❓ Ajuda", C.OURO)
    print()
    center_print("Opções do menu:", C.CIANO_SUAVE)
    center_print("1 → baixar vídeo", C.CINZA)
    center_print("2 → baixar áudio original", C.CINZA)
    center_print("3 → baixar áudio em MP3 (formato configurável)", C.CINZA)
    center_print("4 → baixar playlist (com faixa de itens)", C.CINZA)
    center_print("5 → baixar com legendas embutidas", C.CINZA)
    center_print("6 → baixar trecho (início → fim)", C.CINZA)
    center_print("7 → baixar lote a partir de .txt", C.CINZA)
    center_print("8 → configurações persistentes", C.CINZA)
    center_print("0 → sair", C.CINZA)
    center_print("Dicas:", C.CIANO_SUAVE)
    center_print("• Várias URLs: separe por espaço ou vírgula", C.CINZA)
    center_print("• Ctrl+C cancela só o download atual", C.CINZA)
    center_print("• Config: ~/.config/abyssd/config.json", C.CINZA)
    center_print("• Erro 'page needs to be reloaded'?", C.CINZA)
    center_print("  Use menu 8 → 8 e teste: default,web_safari", C.CINZA)
    pause()

# ═══════════════════════════════════════════════════════════
#  LOOP PRINCIPAL
# ═══════════════════════════════════════════════════════════
def loop(cfg):
    Path(cfg["download_dir"]).expanduser().mkdir(parents=True, exist_ok=True)

    while True:
        clear()
        draw_panel(cfg)

        w, _ = term_size()
        label = "➜ Escolha: "
        pad = max(0, (w - len(label)) // 2)
        try:
            op = input(" " * pad + f"{C.MENTA}{label}{C.RESET}").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print(); break

        try:
            if   op == "1": baixar_video(cfg)
            elif op == "2": baixar_audio(cfg, mp3=False)
            elif op == "3": baixar_audio(cfg, mp3=True)
            elif op == "4": baixar_playlist(cfg)
            elif op == "5": baixar_com_legendas(cfg)
            elif op == "6": baixar_trecho(cfg)
            elif op == "7": baixar_lote(cfg)
            elif op == "8": config_menu(cfg)
            elif op == "9": help_screen()
            elif op in ("0", "q", "sair", "exit", "quit"):
                break
            elif op == "":
                continue
            else:
                error_anim("Opção inválida")
                pause()
                continue

            pause()
        except KeyboardInterrupt:
            print()
            cprint(f"{C.OURO}⚠  Ação cancelada — voltando ao menu.{C.RESET}", C.OURO)
            pause()

    clear()
    center_print("🌑 abyssd encerrado. Até a próxima caçada.", C.POLVO)
    print()

# ═══════════════════════════════════════════════════════════
#  MODO CLI
# ═══════════════════════════════════════════════════════════
def cli_mode(argv):
    ap = argparse.ArgumentParser(prog="abyssd", description="abyssd v4.8")
    ap.add_argument("-u","--url")
    ap.add_argument("-m","--mode", choices=["video","audio","mp3"], default="video")
    ap.add_argument("-q","--quality", default="best")
    ap.add_argument("-o","--output")
    a = ap.parse_args(argv)
    if not a.url: return False
    cfg = load_config()
    if a.output: cfg["download_dir"] = a.output
    if a.mode == "video":
        fmt = "bv*+ba/b" if a.quality == "best" else \
              f"bv*[height<={a.quality}]+ba/b[height<={a.quality}]"
        exec_ytdlp(["-f", fmt, "--merge-output-format", cfg["video_container"],
                    *build_common(cfg), a.url], cfg)
    elif a.mode == "audio":
        exec_ytdlp(["-f","ba/bestaudio", *build_common(cfg), a.url], cfg)
    else:
        exec_ytdlp(["-f","ba/bestaudio","-x","--audio-format",
                    cfg["audio_format"],"--audio-quality","0",
                    *build_common(cfg), a.url], cfg)
    return True

# ═══════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════
def main():
    if cli_mode(sys.argv[1:]): return
    if not check_deps(): sys.exit(1)
    cfg = load_config()
    try:
        sys.stdout.write(ALT_SCREEN)
        loop(cfg)
    finally:
        sys.stdout.write(MAIN_SCREEN + SHOW_CURSOR)
        sys.stdout.flush()


# ═══════════════════════════════════════════════════════════
#  API WEB — funções sem interface de terminal e sem cookies
# ═══════════════════════════════════════════════════════════
def search_media(query: str, limit: int = 12, platform: str = "all") -> list[dict]:
    """Pesquisa conteúdo público no YouTube, SoundCloud ou em ambos."""
    from yt_dlp import YoutubeDL

    query = (query or "").strip()
    if not query or len(query) > 160:
        raise ValueError("Informe uma pesquisa entre 1 e 160 caracteres.")
    if platform not in ("all", "youtube", "soundcloud"):
        raise ValueError("Plataforma de pesquisa inválida.")

    sources = {
        "youtube": ("ytsearch", "youtube"),
        "soundcloud": ("scsearch", "soundcloud"),
    }
    selected = sources.items() if platform == "all" else [(platform, sources[platform])]
    results = []
    errors = []
    per_source_limit = max(1, min(limit, 20) // len(selected))

    for _key, (search_prefix, source_name) in selected:
        opts = {
            "quiet": True, "no_warnings": True, "noplaylist": True,
            "extract_flat": True, "skip_download": True,
            "remote_components": ["ejs:github"],
        }
        try:
            with YoutubeDL(opts) as ydl:
                data = ydl.extract_info(
                    f"{search_prefix}{per_source_limit}:{query}",
                    download=False,
                )
        except Exception as exc:
            errors.append(f"{source_name}: {exc}")
            continue

        for item in (data or {}).get("entries") or []:
            if not item:
                continue
            media_id = item.get("id")
            page_url = item.get("webpage_url") or item.get("url")
            if source_name == "youtube" and media_id and not str(page_url or "").startswith("http"):
                page_url = f"https://www.youtube.com/watch?v={media_id}"

            thumbnail = item.get("thumbnail") or item.get("artwork_url")
            if not thumbnail:
                thumbnails = item.get("thumbnails") or []
                valid = [
                    thumb for thumb in thumbnails
                    if isinstance(thumb, dict) and thumb.get("url")
                ]
                if valid:
                    thumbnail = valid[-1]["url"]
            if not thumbnail and source_name == "youtube" and media_id:
                thumbnail = f"https://i.ytimg.com/vi/{media_id}/hqdefault.jpg"

            if not page_url:
                continue
            results.append({
                "id": media_id,
                "title": item.get("title") or "Sem título",
                "url": page_url,
                "webpage_url": page_url,
                "thumbnail": thumbnail,
                "duration": item.get("duration"),
                "uploader": item.get("uploader") or item.get("channel") or "Canal desconhecido",
                "platform": source_name,
            })

    if not results and errors:
        raise RuntimeError("Não foi possível consultar as plataformas selecionadas.")
    return results[:max(1, min(limit, 20))]

def search_tiktok_videos(query: str, limit: int = 12) -> list[dict]:
    """Pesquisa vídeos públicos do TikTok em mecanismos de busca.

    Não usa API privada do TikTok. A cobertura depende da indexação pública
    dos mecanismos e pode variar entre consultas.
    """
    query = (query or "").strip()
    if len(query) < 2 or len(query) > 160:
        raise ValueError("A pesquisa deve ter entre 2 e 160 caracteres.")
    limit = max(1, min(int(limit), 12))
    search_query = f"site:tiktok.com {query}"
    candidates = []
    seen = set()
    errors = []

    def add_candidate(raw_url: str, title: str = "Vídeo do TikTok"):
        raw_url = unescape((raw_url or "").strip())
        if not raw_url:
            return
        parsed = urlsplit(urljoin("https://www.tiktok.com", raw_url))
        host = (parsed.hostname or "").lower().rstrip(".")
        if host in ("duckduckgo.com", "www.duckduckgo.com"):
            target = parse_qs(parsed.query).get("uddg", [""])[0]
            parsed = urlsplit(unescape(target))
            host = (parsed.hostname or "").lower().rstrip(".")
        if host not in ("tiktok.com", "www.tiktok.com", "m.tiktok.com"):
            return
        match = re.search(r"/@([A-Za-z0-9._]{2,30})/video/(\d{8,25})", parsed.path)
        if not match:
            return
        canonical = f"https://www.tiktok.com/@{match.group(1)}/video/{match.group(2)}"
        if canonical in seen:
            return
        seen.add(canonical)
        candidates.append((canonical, title or "Vídeo do TikTok",
                           match.group(1), match.group(2)))

    # Primeiro tenta o RSS do Bing. Se vier vazio ou falhar, usa o HTML
    # público do DuckDuckGo como segunda fonte.
    try:
        params = urlencode({"q": search_query, "format": "rss", "mkt": "pt-BR"})
        request = Request(
            f"https://www.bing.com/search?{params}",
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
                     "Accept": "application/rss+xml, application/xml, text/xml"},
        )
        with urlopen(request, timeout=15) as response:
            feed = ElementTree.fromstring(response.read())
        for item in feed.findall(".//item"):
            add_candidate(item.findtext("link"), item.findtext("title"))
            if len(candidates) >= limit:
                break
    except Exception as exc:
        errors.append(f"Bing: {type(exc).__name__}: {exc}")

    if len(candidates) < limit:
        class SearchLinks(HTMLParser):
            def __init__(self):
                super().__init__()
                self.links = []
                self.current = None

            def handle_starttag(self, tag, attrs):
                if tag != "a":
                    return
                attrs = dict(attrs)
                classes = attrs.get("class", "").split()
                if "result__a" in classes and attrs.get("href"):
                    self.current = [attrs["href"], ""]

            def handle_data(self, data):
                if self.current is not None:
                    self.current[1] += data

            def handle_endtag(self, tag):
                if tag == "a" and self.current is not None:
                    self.links.append(tuple(self.current))
                    self.current = None

        try:
            params = urlencode({"q": search_query, "kl": "br-pt"})
            request = Request(
                f"https://html.duckduckgo.com/html/?{params}",
                headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36",
                         "Accept": "text/html"},
            )
            with urlopen(request, timeout=15) as response:
                page = response.read().decode("utf-8", errors="replace")
            parser = SearchLinks()
            parser.feed(page)
            for link, title in parser.links:
                add_candidate(link, title)
                if len(candidates) >= limit:
                    break
        except Exception as exc:
            errors.append(f"DuckDuckGo: {type(exc).__name__}: {exc}")

    if not candidates and errors:
        raise RuntimeError("Falha nas fontes de pesquisa: " + " | ".join(errors))

    from yt_dlp import YoutubeDL
    results = []
    opts = {
        "quiet": True, "no_warnings": True, "noplaylist": True,
        "skip_download": True, "socket_timeout": 12,
        "remote_components": ["ejs:github"],
    }
    with YoutubeDL(opts) as ydl:
        for link, search_title, username, video_id in candidates:
            item = {
                "id": video_id, "title": search_title, "url": link,
                "thumbnail": None, "duration": None, "uploader": f"@{username}",
                "creator_username": username,
                "creator_profile_url": f"https://www.tiktok.com/@{username}",
                "platform": "tiktok",
            }
            try:
                info = ydl.extract_info(link, download=False)
                if info:
                    item.update({
                        "title": info.get("title") or item["title"],
                        "thumbnail": info.get("thumbnail"),
                        "duration": info.get("duration"),
                        "uploader": info.get("uploader") or info.get("channel") or item["uploader"],
                    })
            except Exception:
                # O resultado da pesquisa continua válido mesmo sem metadados.
                pass
            results.append(item)
    return results

def inspect_media(url: str) -> dict:
    """Obtém metadados e resoluções disponíveis de uma URL individual."""
    from yt_dlp import YoutubeDL
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "skip_download": True, "remote_components": ["ejs:github"]}
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info or info.get("_type") == "playlist":
        raise ValueError("Playlists não são aceitas nesta primeira versão.")
    heights = sorted({item.get("height") for item in (info.get("formats") or [])
                      if isinstance(item.get("height"), int) and item.get("height") > 0},
                     reverse=True)
    uploader_url = info.get("uploader_url") or info.get("channel_url")
    creator_username = None
    creator_profile_url = None
    if "tiktok.com" in (urlsplit(url).hostname or "").lower():
        for candidate in (uploader_url, info.get("webpage_url"), url):
            match = re.search(r"tiktok\.com/@([A-Za-z0-9._]{2,30})", str(candidate or ""), re.I)
            if match:
                creator_username = match.group(1)
                creator_profile_url = f"https://www.tiktok.com/@{creator_username}"
                break
        if not creator_username:
            candidate = str(info.get("uploader_id") or info.get("channel_id") or info.get("uploader") or "")
            candidate = candidate.strip().lstrip("@")
            if re.fullmatch(r"[A-Za-z0-9._]{2,30}", candidate):
                creator_username = candidate
                creator_profile_url = f"https://www.tiktok.com/@{creator_username}"
    source_host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    platform = ("youtube" if source_host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be")
                else "soundcloud" if source_host.endswith("soundcloud.com")
                else "tiktok" if source_host.endswith("tiktok.com")
                else "instagram" if source_host.endswith("instagram.com")
                else "unknown")
    if platform in ("youtube", "soundcloud", "instagram") and not creator_profile_url:
        candidates = (
            uploader_url, info.get("channel_url"), info.get("owner_url"),
            info.get("artist_url")
        )
        for candidate in candidates:
            candidate = str(candidate or "").strip()
            candidate_host = (urlsplit(candidate).hostname or "").lower().removeprefix("www.")
            if platform == "youtube" and candidate_host in ("youtube.com", "m.youtube.com"):
                creator_profile_url = candidate.rstrip("/")
                break
            if platform == "soundcloud" and (candidate_host == "soundcloud.com" or candidate_host.endswith(".soundcloud.com")):
                creator_profile_url = candidate.rstrip("/")
                break
            if platform == "instagram" and candidate_host in ("instagram.com", "m.instagram.com"):
                creator_profile_url = candidate.rstrip("/") + ("/" if not urlsplit(candidate).path.strip("/") else "")
                break
    if platform == "instagram" and not creator_profile_url:
        candidate = str(info.get("uploader_id") or info.get("uploader") or info.get("channel") or "").strip().lstrip("@")
        if re.fullmatch(r"[A-Za-z0-9._]{2,30}", candidate):
            creator_username = candidate
            creator_profile_url = f"https://www.instagram.com/{candidate}/"
    if creator_profile_url and not creator_username and platform in ("youtube", "soundcloud", "instagram"):
        creator_username = urlsplit(creator_profile_url).path.strip("/").split("/")[0] or None
    return {"id": info.get("id"), "title": info.get("title") or "Sem título",
            "url": info.get("webpage_url") or url, "thumbnail": info.get("thumbnail") or info.get("artwork_url"),
            "duration": info.get("duration"), "platform": platform,
            "uploader": info.get("uploader") or info.get("channel") or "Canal desconhecido",
            "creator_username": creator_username,
            "creator_profile_url": creator_profile_url,
            "creator_avatar": info.get("uploader_avatar") or info.get("channel_thumbnail"),
            "heights": heights}



def list_media_from_url(url: str, limit: int = 12, start: int = 1) -> list[dict]:
    """Lista vídeos/faixas públicas de canais e perfis compatíveis."""
    from yt_dlp import YoutubeDL

    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    query = parse_qs(parsed.query)

    is_youtube_channel = (
        host in ("youtube.com", "m.youtube.com", "music.youtube.com")
        and (
            "list" in query
            or path.startswith(("/@", "/channel/", "/c/", "/user/"))
        )
    )
    is_soundcloud_profile = (
        host == "soundcloud.com"
        and (
            (path.count("/") == 1 and not path.startswith(("/tracks/", "/sets/")))
            or path.endswith("/tracks")
        )
    )
    is_soundcloud_set = host == "soundcloud.com" and "/sets/" in path
    if not (is_youtube_channel or is_soundcloud_profile or is_soundcloud_set):
        return []

    candidates = [url]
    if is_youtube_channel and "list" not in query and not path.endswith("/videos"):
        candidates.insert(0, url.rstrip("/") + "/videos")
    if is_soundcloud_profile and not path.endswith("/tracks"):
        candidates.insert(0, url.rstrip("/") + "/tracks")

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": False,
        "ignoreerrors": True,
        "extract_flat": "in_playlist" if is_youtube_channel else False,
        "playliststart": max(1, int(start)),
        "playlistend": max(1, int(start)) + max(1, min(int(limit), 24)) - 1,
        "socket_timeout": 20,
        "remote_components": ["ejs:github"],
    }

    info = None
    last_error = None
    with YoutubeDL(opts) as ydl:
        for candidate in candidates:
            try:
                info = ydl.extract_info(candidate, download=False)
                if info and (info.get("entries") or info.get("id")):
                    break
            except Exception as exc:
                last_error = exc
                info = None

    if not info:
        if last_error:
            raise RuntimeError("A plataforma não liberou a listagem pública deste perfil.") from last_error
        return []

    entries = info.get("entries")
    if entries is None:
        entries = [info]

    platform = "youtube" if is_youtube_channel else "soundcloud"
    items = []
    seen = set()

    for entry in entries:
        if not isinstance(entry, dict):
            continue

        item_id = str(entry.get("id") or "").strip()
        item_url = (
            entry.get("webpage_url")
            or entry.get("original_url")
            or entry.get("permalink_url")
            or entry.get("url")
        )
        if not item_url or not str(item_url).startswith(("https://", "http://")):
            if platform == "youtube" and item_id:
                item_url = f"https://www.youtube.com/watch?v={item_id}"
            else:
                # SoundCloud precisa fornecer o permalink completo do item.
                continue

        item_host = (urlsplit(str(item_url)).hostname or "").lower().removeprefix("www.")
        if platform == "youtube":
            if item_host not in ("youtube.com", "youtu.be"):
                continue
        elif item_host != "soundcloud.com" and not item_host.endswith(".soundcloud.com"):
            continue

        unique_key = item_id or str(item_url)
        if unique_key in seen:
            continue
        seen.add(unique_key)

        thumbnails = entry.get("thumbnails") or []
        thumbnail = (
            entry.get("thumbnail")
            or entry.get("artwork_url")
            or entry.get("album_art")
        )
        if not thumbnail and thumbnails:
            thumbnail = next(
                (thumb.get("url") for thumb in reversed(thumbnails)
                 if isinstance(thumb, dict) and thumb.get("url")),
                None,
            )
        if thumbnail and str(thumbnail).startswith("//"):
            thumbnail = "https:" + str(thumbnail)

        items.append({
            "id": item_id,
            "title": entry.get("title") or "Sem título",
            "url": str(item_url),
            "thumbnail": thumbnail,
            "duration": entry.get("duration"),
            "uploader": (
                entry.get("uploader")
                or entry.get("channel")
                or info.get("uploader")
                or info.get("channel")
                or "Canal desconhecido"
            ),
            "platform": platform,
        })
        if len(items) >= limit:
            break

    return items

def list_creator_videos(username: str, start: int = 1, limit: int = 12) -> dict:
    """Lista vídeos públicos de um perfil TikTok usando o extrator do yt-dlp."""
    from yt_dlp import YoutubeDL

    username = (username or "").strip().lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]{2,30}", username):
        raise ValueError("Não foi possível identificar um perfil TikTok válido.")
    start = max(1, min(int(start), 500))
    limit = max(1, min(int(limit), 24))
    profile_url = f"https://www.tiktok.com/@{username}"
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": False,
        "ignoreerrors": True,
        "playliststart": start,
        "playlistend": start + limit - 1,
        "remote_components": ["ejs:github"],
    }
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(profile_url, download=False)

    if not info:
        raise RuntimeError("Não foi possível consultar os vídeos públicos desse perfil.")
    entries = info.get("entries") or []
    videos = []
    for item in entries:
        if not item:
            continue
        video_id = str(item.get("id") or "").strip()
        page_url = str(item.get("webpage_url") or item.get("original_url") or item.get("url") or "")
        if not page_url.startswith(("https://", "http://")):
            if not video_id:
                continue
            page_url = f"https://www.tiktok.com/@{username}/video/{video_id}"
        parsed_url = urlsplit(page_url)
        host = (parsed_url.hostname or "").lower().rstrip(".")
        if (host != "tiktok.com" and not host.endswith(".tiktok.com")) or not video_id:
            continue
        thumbnails = item.get("thumbnails") or []
        thumbnail = item.get("thumbnail")
        if not thumbnail and thumbnails:
            thumbnail = next(
                (entry.get("url") for entry in reversed(thumbnails)
                 if isinstance(entry, dict) and entry.get("url")),
                None,
            )
        videos.append({
            "id": video_id,
            "title": item.get("title") or "Vídeo do TikTok",
            "url": page_url,
            "thumbnail": thumbnail,
            "duration": item.get("duration"),
            "uploader": item.get("uploader") or item.get("channel") or f"@{username}",
            "platform": "tiktok",
        })

    return {
        "creator": {
            "username": username,
            "name": info.get("uploader") or info.get("channel") or f"@{username}",
            "profile_url": profile_url,
            "avatar": info.get("uploader_avatar") or info.get("channel_thumbnail"),
        },
        "videos": videos,
        "next_start": start + len(videos) if len(videos) == limit else None,
    }


def download_media(url: str, destination: str, media_type: str = "video",
                   quality: str = "best", audio_format: str = "mp3",
                   progress_hook=None) -> str:
    """Baixa uma mídia em uma pasta exclusiva e retorna o caminho final."""
    from yt_dlp import YoutubeDL
    if media_type not in ("video", "audio"):
        raise ValueError("Tipo de mídia inválido.")
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True,
            "outtmpl": str(Path(destination) / "%(title).120B [%(id)s].%(ext)s"),
            "overwrites": False, "continuedl": True,
            "remote_components": ["ejs:github"]}
    if media_type == "video":
        if quality == "best":
            opts["format"] = "bv*+ba/b"
        else:
            height = int(quality)
            if height not in (144, 240, 360, 480, 720, 1080, 1440, 2160):
                raise ValueError("Resolução não permitida.")
            opts["format"] = f"bv*[height<={height}]+ba/b[height<={height}]"
        opts["merge_output_format"] = "mkv"
    else:
        if audio_format not in ("mp3", "m4a", "opus", "flac"):
            raise ValueError("Formato de áudio não permitido.")
        if audio_format == "wav":
            raise ValueError("WAV não oferece suporte consistente à capa incorporada. Escolha MP3, M4A, OPUS ou FLAC.")
        opts["format"] = "bestaudio/best"
        opts["writethumbnail"] = True
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_format,
                "preferredquality": "0",
            },
            {"key": "FFmpegMetadata", "add_metadata": True},
            {"key": "EmbedThumbnail"},
        ]
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    extensions = {".mkv", ".mp4", ".webm", ".mov", ".avi",
                  ".mp3", ".m4a", ".opus", ".flac", ".wav"}
    files = [p for p in Path(destination).iterdir()
             if p.is_file() and p.suffix.lower() in extensions
             and not p.name.endswith((".part", ".ytdl"))]
    if not files:
        raise RuntimeError("O arquivo final não foi encontrado.")
    return str(max(files, key=lambda p: p.stat().st_mtime))

if __name__ == "__main__":
    main()
