#!/usr/bin/env python3
"""Backend web do Abyssd.io."""
from __future__ import annotations

import os
import secrets
import subprocess
import mimetypes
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
COMMUNITY_DB = ROOT / "downloads" / "community.sqlite3"
COMMUNITY_TRACK_ROOT = ROOT / "downloads" / "community_now"
COMMUNITY_TRACK_ROOT.mkdir(parents=True, exist_ok=True)
COMMUNITY_TRACK_LOCK = threading.Lock()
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


def init_community_db():
    COMMUNITY_DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(COMMUNITY_DB) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS community_downloads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                thumbnail TEXT,
                uploader TEXT,
                media_type TEXT NOT NULL,
                file_format TEXT,
                created_at TEXT NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_community_created ON community_downloads(created_at DESC)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS community_now (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                title TEXT NOT NULL,
                thumbnail TEXT,
                uploader TEXT,
                media_type TEXT NOT NULL,
                filename TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)


def record_community_download(job):
    # O feed público registra somente a mídia. Não grava IP, usuário ou URL de origem.
    path = Path(job["file_path"])
    with sqlite3.connect(COMMUNITY_DB, timeout=10) as db:
        db.execute("""
            INSERT OR IGNORE INTO community_downloads
            (job_id, title, thumbnail, uploader, media_type, file_format, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            job["id"], str(job.get("title") or "Mídia")[:180],
            job.get("thumbnail"), str(job.get("uploader") or "")[:180],
            job.get("media_type") or "audio", path.suffix.lower().lstrip("."),
            utc_now(),
        ))



def publish_community_track(job):
    """Mantém somente a trilha atual da comunidade, separada dos downloads temporários."""
    source = Path(job["file_path"])
    if not source.is_file():
        raise FileNotFoundError("Arquivo da mídia não existe.")

    with COMMUNITY_TRACK_LOCK:
        temp_path = COMMUNITY_TRACK_ROOT / (".incoming-" + str(job["id"]) + ".mp3")
        target = COMMUNITY_TRACK_ROOT / "current.mp3"
        published = False

        try:
            # Extrai apenas o áudio. O navegador recebe um MP3 contínuo, sem vídeo.
            subprocess.run(
                ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                 "-y", "-i", str(source), "-vn", "-codec:a", "libmp3lame",
                 "-b:a", "160k", str(temp_path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=180, check=True
            )
            os.replace(temp_path, target)
            published = True
        except (OSError, subprocess.SubprocessError):
            temp_path.unlink(missing_ok=True)
            # Sem ffmpeg, ainda é possível publicar arquivos que já são áudio.
            if job.get("media_type") == "audio":
                suffix = source.suffix.lower()
                allowed = {".mp3", ".m4a", ".opus", ".ogg", ".flac", ".wav", ".aac", ".webm"}
                if suffix not in allowed:
                    raise RuntimeError("Formato de áudio não suportado para a trilha.")
                target = COMMUNITY_TRACK_ROOT / ("current" + suffix)
                temp_copy = COMMUNITY_TRACK_ROOT / (".incoming-" + str(job["id"]) + suffix)
                shutil.copy2(source, temp_copy)
                os.replace(temp_copy, target)
                published = True
            else:
                raise RuntimeError("Não foi possível extrair o áudio do vídeo. Verifique se o ffmpeg está instalado.")

        if not published:
            return

        mime_type = mimetypes.guess_type(target.name)[0] or "audio/mpeg"
        with sqlite3.connect(COMMUNITY_DB, timeout=10) as db:
            db.execute("""
                INSERT INTO community_now
                (id, title, thumbnail, uploader, media_type, filename, mime_type, updated_at)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    thumbnail=excluded.thumbnail,
                    uploader=excluded.uploader,
                    media_type=excluded.media_type,
                    filename=excluded.filename,
                    mime_type=excluded.mime_type,
                    updated_at=excluded.updated_at
            """, (
                str(job.get("title") or "Mídia")[:180],
                job.get("thumbnail"),
                str(job.get("uploader") or "")[:180],
                job.get("media_type") or "audio",
                target.name,
                mime_type,
                utc_now(),
            ))

        for old_file in COMMUNITY_TRACK_ROOT.glob("current.*"):
            if old_file != target:
                old_file.unlink(missing_ok=True)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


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
            "folder": str(folder), "file_path": None, "error": None,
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


@app.get("/api/community/now")
def api_community_now():
    with sqlite3.connect(COMMUNITY_DB, timeout=10) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""
            SELECT title, thumbnail, uploader, media_type, updated_at
            FROM community_now WHERE id = 1
        """).fetchone()
    if not row:
        return jsonify({"track": None})
    return jsonify({"track": {
        **dict(row),
        "audio_url": "/api/community/now/audio?v=" + str(row["updated_at"])
    }})


@app.get("/api/community/now/audio")
def api_community_now_audio():
    with sqlite3.connect(COMMUNITY_DB, timeout=10) as db:
        row = db.execute(
            "SELECT filename, mime_type FROM community_now WHERE id = 1"
        ).fetchone()
    if not row:
        return jsonify({"error": "A comunidade ainda não tem uma trilha."}), 404
    path = COMMUNITY_TRACK_ROOT / row[0]
    if not path.is_file():
        return jsonify({"error": "A trilha atual está indisponível."}), 404
    return send_file(
        path, mimetype=row[1], as_attachment=False,
        conditional=True, max_age=0
    )


@app.get("/api/community")
def api_community():
    with sqlite3.connect(COMMUNITY_DB, timeout=10) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT title, thumbnail, uploader, media_type, file_format, created_at
            FROM community_downloads
            ORDER BY created_at DESC
            LIMIT 18
        """).fetchall()
    return jsonify({"items": [dict(row) for row in rows]})


@app.get("/api/history")
def api_history():
    with jobs_lock:
        recent = sorted(jobs.values(), key=lambda item: item["created_ts"], reverse=True)[:30]
        return jsonify({"items": [public_job(job) for job in recent]})


@app.get("/api/file/<job_id>")
def api_file(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job["status"] != "completed" or not job.get("file_path"):
            return jsonify({"error": "Arquivo indisponível ou expirado."}), 404
        path = Path(job["file_path"])
        if not path.is_file():
            return jsonify({"error": "Arquivo não encontrado."}), 404
    try:
        publish_community_track(job)
    except Exception:
        app.logger.exception("Não foi possível atualizar a trilha da comunidade")
    try:
        record_community_download(job)
    except Exception:
        app.logger.exception("Não foi possível registrar a atividade da comunidade")
    response = send_file(path, as_attachment=True, download_name=path.name)
    response.call_on_close(lambda: remove_job_files(job_id))
    return response


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify({"error": "Solicitação muito grande."}), 413


if __name__ == "__main__":
    init_community_db()
    cleanup_orphaned_temp_dirs()
    threading.Thread(target=cleanup_loop, daemon=True, name="abyssd-cleanup").start()
    app.run(host=HOST, port=PORT, threaded=True, debug=False)
