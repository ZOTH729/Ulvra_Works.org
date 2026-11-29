#!/usr/bin/env python3
"""Backend web do Abyssd.io."""
from __future__ import annotations

import os
import secrets
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, jsonify, request, send_file, send_from_directory
from abyssd import download_media, inspect_media, search_media

ROOT = Path(__file__).resolve().parent
TEMP_ROOT = ROOT / "downloads" / "temp"
TEMP_ROOT.mkdir(parents=True, exist_ok=True)
HOST = os.environ.get("ABYSSD_HOST", "127.0.0.1")
PORT = int(os.environ.get("ABYSSD_PORT", "9393"))
MAX_ACTIVE_JOBS = max(1, min(int(os.environ.get("ABYSSD_MAX_JOBS", "2")), 4))
JOB_TTL_SECONDS = int(os.environ.get("ABYSSD_JOB_TTL", "600"))
ALLOWED_HOSTS = ("youtube.com", "youtu.be", "soundcloud.com")

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 8_000
executor = ThreadPoolExecutor(max_workers=MAX_ACTIVE_JOBS)
jobs = {}
jobs_lock = threading.RLock()



def utc_now():
    return datetime.now(timezone.utc).isoformat()

NIMBO_DATA = ROOT / "data"
NIMBO_DB = NIMBO_DATA / "nimbo.sqlite3"
NIMBO_DOMAIN = os.environ.get("NIMBO_DOMAIN", "").strip().lower().rstrip(".")
NIMBO_TTL_SECONDS = max(300, min(int(os.environ.get("NIMBO_TTL_SECONDS", "3600")), 86400))


def init_nimbo_db():
    """Prepara o armazenamento persistente das caixas do Nimbo."""
    NIMBO_DATA.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(NIMBO_DB, timeout=10) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS nimbo_inboxes (
                id TEXT PRIMARY KEY,
                address TEXT NOT NULL UNIQUE,
                token_hash TEXT NOT NULL UNIQUE,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS nimbo_messages (
                id TEXT PRIMARY KEY,
                inbox_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                text_body TEXT NOT NULL DEFAULT '',
                received_at REAL NOT NULL,
                FOREIGN KEY(inbox_id) REFERENCES nimbo_inboxes(id) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_nimbo_messages_inbox ON nimbo_messages(inbox_id, received_at DESC)")
        db.execute("PRAGMA foreign_keys = ON")


def cleanup_nimbo():
    """Apaga caixas expiradas e suas mensagens."""
    now = time.time()
    with sqlite3.connect(NIMBO_DB, timeout=10) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("DELETE FROM nimbo_inboxes WHERE expires_at <= ?", (now,))


def nimbo_token_hash(token):
    import hashlib
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def nimbo_no_store(response):
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"
    return response


init_nimbo_db()


def validate_media_url(value):
    value = (value or "").strip()
    if not value or len(value) > 2048:
        raise ValueError("URL ausente ou muito longa.")
    parsed = urlsplit(value)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme not in ("http", "https") or not host:
        raise ValueError("Informe uma URL HTTP ou HTTPS válida.")
    if parsed.username or parsed.password:
        raise ValueError("URLs com credenciais não são aceitas.")
    if not any(host == domain or host.endswith("." + domain) for domain in ALLOWED_HOSTS):
        raise ValueError("Fonte não suportada. Use YouTube ou SoundCloud.")
    return value


def public_job(job):
    return {
        "id": job["id"], "status": job["status"],
        "progress": job.get("progress", 0), "title": job.get("title", "Preparando mídia"),
        "media_type": job.get("media_type"), "duration": job.get("duration"),
        "thumbnail": job.get("thumbnail"), "uploader": job.get("uploader"),
        "error": job.get("error"), "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "file_available": job["status"] == "completed" and bool(job.get("file_path")),
    }


def update_job(job_id, **changes):
    with jobs_lock:
        job = jobs.get(job_id)
        if job:
            job.update(changes)
            job["updated_at"] = utc_now()


def remove_job_files(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return
        folder = job.get("folder")
        job["file_path"] = None
        job["status"] = "expired"
        job["progress"] = 0
        job["updated_at"] = utc_now()
    if folder:
        shutil.rmtree(folder, ignore_errors=True)



def cleanup_orphaned_temp_dirs():
    """Remove diretórios que sobraram de uma execução anterior do servidor."""
    cutoff = time.time() - JOB_TTL_SECONDS
    for folder in TEMP_ROOT.iterdir():
        try:
            if folder.is_dir() and folder.stat().st_mtime < cutoff:
                shutil.rmtree(folder, ignore_errors=True)
        except OSError:
            app.logger.warning("Não foi possível limpar diretório temporário: %s", folder)


def cleanup_loop():
    while True:
        time.sleep(60)
        cutoff = time.time() - JOB_TTL_SECONDS
        try:
            cleanup_nimbo()
        except sqlite3.Error:
            app.logger.exception("Falha na limpeza das caixas do Nimbo.")

        with jobs_lock:
            expired = [
                job_id for job_id, job in jobs.items()
                if job["status"] in ("completed", "failed")
                and job.get("created_ts", 0) < cutoff
            ]

        for job_id in expired:
            remove_job_files(job_id)

        # Remove pastas temporárias órfãs ou expiradas.
        for folder in TEMP_ROOT.iterdir():
            try:
                if folder.is_dir() and folder.stat().st_mtime < cutoff:
                    shutil.rmtree(folder)
            except OSError:
                app.logger.warning(
                    "Não foi possível limpar diretório temporário: %s",
                    folder
                )


def run_download(job_id, url, folder, media_type, quality, audio_format):
    def on_progress(data):
        if data.get("status") == "downloading":
            downloaded = data.get("downloaded_bytes") or 0
            total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
            percent = min(98, int(downloaded * 100 / total)) if total else 0
            update_job(job_id, status="processing", progress=percent)
        elif data.get("status") == "finished":
            update_job(job_id, status="processing", progress=99)
    try:
        path = download_media(
            url=url, destination=str(folder), media_type=media_type,
            quality=quality, audio_format=audio_format, progress_hook=on_progress,
        )
        update_job(job_id, status="completed", progress=100, file_path=path)
    except Exception:
        app.logger.exception("Falha no download %s", job_id)
        update_job(job_id, status="failed", error="O processamento falhou. Verifique o link e tente novamente.", progress=0)


@app.get("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.get("/assets/<path:filename>")
def portal_assets(filename):
    return send_from_directory(ROOT / "assets", filename)


@app.get("/abyssd")
@app.get("/abyssd/")
def abyssd_index():
    return send_from_directory(ROOT / "abyssd", "index.html")

@app.get("/nimbo")
@app.get("/nimbo/")
def nimbo_index():
    return send_from_directory(ROOT / "nimbo", "index.html")


@app.get("/api/nimbo/health")
def nimbo_health():
    return jsonify({
        "status": "ok",
        "service": "Nimbo",
        "domain_configured": bool(NIMBO_DOMAIN),
        "mail_reception": "not_configured",
        "inbox_ttl_seconds": NIMBO_TTL_SECONDS,
    })


@app.post("/api/nimbo/inboxes")
def nimbo_create_inbox():
    if not NIMBO_DOMAIN:
        return jsonify({"error": "O domínio do Nimbo ainda não foi configurado."}), 503

    import re
    if not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", NIMBO_DOMAIN):
        app.logger.error("NIMBO_DOMAIN possui formato inválido.")
        return jsonify({"error": "A configuração do domínio está inválida."}), 503

    now = time.time()
    inbox_id = secrets.token_urlsafe(18)
    access_token = secrets.token_urlsafe(32)
    address = f"{secrets.token_hex(6)}@{NIMBO_DOMAIN}"
    expires_at = now + NIMBO_TTL_SECONDS

    try:
        with sqlite3.connect(NIMBO_DB, timeout=10) as db:
            db.execute(
                "INSERT INTO nimbo_inboxes (id, address, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                (inbox_id, address, nimbo_token_hash(access_token), now, expires_at),
            )
    except sqlite3.Error:
        app.logger.exception("Falha ao criar caixa do Nimbo.")
        return jsonify({"error": "Não foi possível criar a caixa agora."}), 500

    response = jsonify({
        "inbox": {
            "address": address,
            "access_token": access_token,
            "expires_at": datetime.fromtimestamp(expires_at, timezone.utc).isoformat(),
            "ttl_seconds": NIMBO_TTL_SECONDS,
            "messages": [],
        }
    })
    response.status_code = 201
    return nimbo_no_store(response)


@app.get("/api/nimbo/inbox")
def nimbo_get_inbox():
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        return jsonify({"error": "Acesso à caixa não autorizado."}), 401
    access_token = authorization[7:].strip()
    if not access_token or len(access_token) > 128:
        return jsonify({"error": "Caixa inválida ou expirada."}), 404

    token_hash = nimbo_token_hash(access_token)
    now = time.time()
    with sqlite3.connect(NIMBO_DB, timeout=10) as db:
        db.row_factory = sqlite3.Row
        inbox = db.execute(
            "SELECT id, address, expires_at FROM nimbo_inboxes WHERE token_hash = ? AND expires_at > ?",
            (token_hash, now),
        ).fetchone()
        if inbox is None:
            return jsonify({"error": "Caixa inválida ou expirada."}), 404

        messages = db.execute(
            "SELECT id, sender, subject, text_body, received_at FROM nimbo_messages WHERE inbox_id = ? ORDER BY received_at DESC LIMIT 50",
            (inbox["id"],),
        ).fetchall()

    response = jsonify({
        "inbox": {
            "address": inbox["address"],
            "expires_at": datetime.fromtimestamp(inbox["expires_at"], timezone.utc).isoformat(),
            "messages": [{
                "id": item["id"],
                "sender": item["sender"],
                "subject": item["subject"],
                "text": item["text_body"],
                "received_at": datetime.fromtimestamp(item["received_at"], timezone.utc).isoformat(),
            } for item in messages],
        }
    })
    return nimbo_no_store(response)




@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "Abyssd.io"})


@app.get("/api/search")
def api_search():
    query = (request.args.get("q") or "").strip()
    if len(query) < 2 or len(query) > 160:
        return jsonify({"error": "A pesquisa deve ter entre 2 e 160 caracteres."}), 400
    try:
        return jsonify({"results": search_media(query)})
    except Exception:
        app.logger.exception("Falha na pesquisa")
        return jsonify({"error": "Não foi possível pesquisar agora. Tente novamente."}), 502


@app.post("/api/inspect")
def api_inspect():
    data = request.get_json(silent=True) or {}
    try:
        url = validate_media_url(data.get("url", ""))
        return jsonify({"media": inspect_media(url)})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        app.logger.exception("Falha ao consultar URL")
        return jsonify({"error": "Não foi possível consultar esse conteúdo."}), 502


@app.post("/api/download")
def api_download():
    data = request.get_json(silent=True) or {}
    try:
        url = validate_media_url(data.get("url", ""))
        media_type = data.get("media_type", "video")
        quality = str(data.get("quality", "best"))
        audio_format = str(data.get("audio_format", "mp3"))
        if media_type not in ("video", "audio"):
            raise ValueError("Tipo de mídia inválido.")
        if quality not in ("best", "144", "240", "360", "480", "720", "1080", "1440", "2160"):
            raise ValueError("Qualidade inválida.")
        if audio_format not in ("mp3", "m4a", "opus", "flac"):
            raise ValueError("Formato de áudio inválido.")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    with jobs_lock:
        active = sum(item["status"] in ("queued", "processing") for item in jobs.values())
        if active >= MAX_ACTIVE_JOBS:
            return jsonify({"error": "Servidor ocupado. Tente novamente em instantes."}), 429
        job_id = secrets.token_urlsafe(24)
        folder = TEMP_ROOT / job_id
        folder.mkdir(parents=True, exist_ok=False)
        job = {
            "id": job_id, "status": "queued", "progress": 0,
            "title": str(data.get("title") or "Preparando mídia")[:180],
            "media_type": media_type, "duration": data.get("duration"),
            "quality": quality, "audio_format": audio_format,
            "thumbnail": data.get("thumbnail"), "uploader": data.get("uploader"),
            "created_at": utc_now(), "updated_at": utc_now(), "created_ts": time.time(),
            "folder": str(folder), "file_path": None, "source_url": url, "error": None,
        }
        jobs[job_id] = job
    executor.submit(run_download, job_id, url, folder, media_type, quality, audio_format)
    return jsonify({"job": public_job(job)}), 202


@app.get("/api/status/<job_id>")
def api_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify({"error": "Tarefa não encontrada ou expirada."}), 404
        return jsonify({"job": public_job(job)})


@app.get("/api/file/<job_id>")
def api_file(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job["status"] != "completed" or not job.get("file_path"):
            return jsonify({"error": "Arquivo indisponível ou expirado."}), 404
        path = Path(job["file_path"])
        if not path.is_file():
            return jsonify({"error": "Arquivo não encontrado."}), 404
    response = send_file(path, as_attachment=True, download_name=path.name)
    response.call_on_close(lambda: remove_job_files(job_id))
    return response


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": "Solicitação muito grande."}), 413


if __name__ == "__main__":
    cleanup_orphaned_temp_dirs()
    threading.Thread(target=cleanup_loop, daemon=True, name="abyssd-cleanup").start()
    app.run(host=HOST, port=PORT, threaded=True, debug=False)
