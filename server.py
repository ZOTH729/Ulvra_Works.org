#!/usr/bin/env python3
"""Backend web do Abyssd.io."""
from __future__ import annotations

import os
import io
import re
import secrets
import shutil
import subprocess
import threading
import time
import json
import hmac
import hashlib
import warnings
import ipaddress
import socket
from functools import wraps
from contextlib import contextmanager

from PIL import Image, ImageOps, UnidentifiedImageError
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from flask import Flask, jsonify, redirect, request, send_file, send_from_directory, session
from abyssd import download_media, inspect_media, list_creator_videos, list_media_from_url, search_media, search_tiktok_videos

ROOT = Path(__file__).resolve().parent
TEMP_ROOT = ROOT / "downloads" / "temp"
INSTANCE_ROOT = ROOT / "instance"
AUTH_FILE = INSTANCE_ROOT / "admin_auth.json"
SESSION_KEY_FILE = INSTANCE_ROOT / "session_secret"
DISPLAY_IMAGE = INSTANCE_ROOT / "display-image.webp"
SITE_BACKGROUND = INSTANCE_ROOT / "site-background.webp"
SITE_BACKGROUND_VIDEO = INSTANCE_ROOT / "site-background-video"
SITE_BACKGROUND_MUSIC = INSTANCE_ROOT / "site-background-music.mp3"
USER_DB = INSTANCE_ROOT / "users.sqlite3"
USER_AVATAR_ROOT = INSTANCE_ROOT / "user-avatars"
ULVRA_UPLOAD_ROOT = INSTANCE_ROOT / "ulvra-uploads"
INSTANCE_ROOT.mkdir(parents=True, exist_ok=True)
if not SESSION_KEY_FILE.exists():
    SESSION_KEY_FILE.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    try:
        SESSION_KEY_FILE.chmod(0o600)
    except OSError:
        pass
TEMP_ROOT.mkdir(parents=True, exist_ok=True)
USER_AVATAR_ROOT.mkdir(parents=True, exist_ok=True)
ULVRA_UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
HOST = os.environ.get("ABYSSD_HOST", "127.0.0.1")
PORT = int(os.environ.get("ABYSSD_PORT", "9393"))
MAX_ACTIVE_JOBS = max(1, min(int(os.environ.get("ABYSSD_MAX_JOBS", "2")), 4))
JOB_TTL_SECONDS = int(os.environ.get("ABYSSD_JOB_TTL", "600"))

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config.update(MAX_CONTENT_LENGTH=220 * 1024 * 1024, SECRET_KEY=SESSION_KEY_FILE.read_text(encoding="utf-8").strip(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("ABYSSD_COOKIE_SECURE", "0") == "1", PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30, SESSION_REFRESH_EACH_REQUEST=True)
Image.MAX_IMAGE_PIXELS = 40_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)
login_attempts = {}
executor = ThreadPoolExecutor(max_workers=MAX_ACTIVE_JOBS)
jobs = {}
jobs_lock = threading.RLock()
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

    # O Abyssd aceita somente URLs públicas reconhecidas por um extractor
    # real do yt-dlp. O GenericIE fica de fora para não aceitar qualquer URL.
    try:
        from yt_dlp import gen_extractors
        supported = any(
            extractor.IE_NAME != "generic" and extractor.suitable(value)
            for extractor in gen_extractors()
        )
    except Exception as exc:
        app.logger.exception("Não foi possível consultar os extractors do yt-dlp")
        raise ValueError("Não foi possível verificar o suporte desta plataforma.") from exc

    if not supported:
        raise ValueError("Este site não possui um extractor compatível no yt-dlp.")

    # Evita que a aplicação seja usada para acessar serviços locais ou redes privadas.
    try:
        addresses = {
            ipaddress.ip_address(result[4][0].split("%", 1)[0])
            for result in socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        }
    except (OSError, ValueError):
        raise ValueError("Não foi possível resolver o endereço deste site.")

    if not addresses or any(
        not address.is_global for address in addresses
    ):
        raise ValueError("Endereços locais ou de rede privada não são aceitos.")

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



@contextmanager
def user_db():
    connection = sqlite3.connect(USER_DB, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def init_user_db():
    with user_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS access_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                password_fingerprint TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending', 'approved', 'rejected', 'blocked')),
                session_version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                reviewed_at TEXT,
                avatar_filename TEXT
            )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(access_users)").fetchall()}
        if "avatar_filename" not in columns:
            db.execute("ALTER TABLE access_users ADD COLUMN avatar_filename TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_access_users_status ON access_users(status)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS password_recovery_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES access_users(id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending', 'approved', 'used', 'rejected', 'expired'))
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_recovery_status ON password_recovery_requests(status, created_at)")
        db.execute("""CREATE TABLE IF NOT EXISTS ulvra_accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE COLLATE NOCASE,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            bio TEXT NOT NULL DEFAULT '',
            avatar_filename TEXT,
            banner_filename TEXT,
            session_version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_ulvra_accounts_created ON ulvra_accounts(created_at)")


init_user_db()


def password_fingerprint(password):
    key = app.config["SECRET_KEY"].encode("utf-8")
    return hmac.new(key, password.encode("utf-8"), hashlib.sha256).hexdigest()


def hash_access_password(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=64
    ).hex()


def user_avatar_url(user_id, filename):
    if not filename:
        return None
    avatar_path = USER_AVATAR_ROOT / filename
    version = avatar_path.stat().st_mtime_ns if avatar_path.is_file() else 0
    return f"/api/users/{user_id}/avatar?v={version}"


def valid_user_csrf():
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("access_csrf", "")
    return bool(supplied and expected and hmac.compare_digest(supplied, expected))

def ulvra_csrf_valid():
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("ulvra_csrf", "")
    return bool(supplied and expected and hmac.compare_digest(supplied, expected))


def ulvra_account_for_session():
    user_id = session.get("ulvra_user_id")
    if not user_id:
        return None
    with user_db() as db:
        row = db.execute(
            """SELECT id, username, email, display_name, bio, avatar_filename,
                      banner_filename, session_version, created_at
               FROM ulvra_accounts WHERE id = ?""", (user_id,)
        ).fetchone()
    if not row or row["session_version"] != session.get("ulvra_session_version"):
        session.pop("ulvra_user_id", None)
        session.pop("ulvra_session_version", None)
        return None
    return row


def ulvra_public_account(row):
    if not row:
        return None
    return {
        "id": row["id"], "username": row["username"], "email": row["email"],
        "display_name": row["display_name"], "bio": row["bio"] or "",
        "avatar": f"/api/ulvra/media/{row['id']}/avatar" if row["avatar_filename"] else None,
        "banner": f"/api/ulvra/media/{row['id']}/banner" if row["banner_filename"] else None,
        "created_at": row["created_at"],
    }


def save_ulvra_image(upload, user_id, kind):
    if not upload or not upload.filename:
        return None
    raw = upload.stream.read(5 * 1024 * 1024 + 1)
    if not raw:
        raise ValueError("O arquivo selecionado está vazio.")
    if len(raw) > 5 * 1024 * 1024:
        raise ValueError("Cada imagem deve ter no máximo 5 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as check:
            check.verify()
        with Image.open(io.BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            size = (512, 512) if kind == "avatar" else (1600, 600)
            image = ImageOps.fit(image, size, method=Image.Resampling.LANCZOS)
            filename = f"{user_id}-{kind}.webp"
            temporary = ULVRA_UPLOAD_ROOT / f".{user_id}-{kind}-{secrets.token_hex(6)}.tmp"
            image.save(temporary, format="WEBP", quality=86, method=6)
            os.replace(temporary, ULVRA_UPLOAD_ROOT / filename)
            return filename
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("O arquivo selecionado não é uma imagem válida.")


@app.get("/api/ulvra/auth/status")
def ulvra_auth_status():
    if not session.get("ulvra_csrf"):
        session["ulvra_csrf"] = secrets.token_urlsafe(32)
    account = ulvra_account_for_session()
    return jsonify({"authenticated": bool(account), "csrf": session["ulvra_csrf"], "user": ulvra_public_account(account)})


@app.post("/api/ulvra/auth/register")
def ulvra_register():
    if not ulvra_csrf_valid():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name", "")).split())
    username = str(data.get("username", "")).strip().lower()
    if len(name) < 2 or len(name) > 80:
        return jsonify({"error": "O nome deve ter entre 2 e 80 caracteres."}), 400
    if not re.fullmatch(r"[a-z0-9][a-z0-9._]{1,22}[a-z0-9]", username):
        return jsonify({"error": "O usuário deve ter de 3 a 24 caracteres, começar e terminar com letra ou número e usar apenas letras, números, ponto ou sublinhado."}), 400
    password = secrets.token_urlsafe(24)
    salt = secrets.token_bytes(16)
    try:
        with user_db() as db:
            cursor = db.execute(
                """INSERT INTO ulvra_accounts
                   (username, email, display_name, password_hash, password_salt, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (username, f"{username}@ulvra.org", name, hash_access_password(password, salt), salt.hex(), utc_now())
            )
            user_id = cursor.lastrowid
            account = db.execute(
                """SELECT id, username, email, display_name, bio, avatar_filename,
                          banner_filename, session_version, created_at
                   FROM ulvra_accounts WHERE id = ?""", (user_id,)
            ).fetchone()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Esse nome de usuário já está em uso. Escolha outro."}), 409
    session.clear()
    session.permanent = True
    session["ulvra_user_id"] = user_id
    session["ulvra_session_version"] = account["session_version"]
    session["ulvra_csrf"] = secrets.token_urlsafe(32)
    return jsonify({"ok": True, "generated_password": password, "csrf": session["ulvra_csrf"],
                    "user": ulvra_public_account(account), "next": "/register/profile"}), 201


@app.post("/api/ulvra/auth/login")
def ulvra_login():
    if not ulvra_csrf_valid():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    data = request.get_json(silent=True) or {}
    identity = str(data.get("identity", "")).strip().lower()
    password = data.get("password", "")
    if not identity or not isinstance(password, str) or not password:
        return jsonify({"error": "Informe seu usuário ou e-mail e sua senha."}), 400
    ip = request.remote_addr or "unknown"
    key = "ulvra:" + ip
    now = time.time()
    attempts = [stamp for stamp in login_attempts.get(key, []) if now - stamp < 600]
    if len(attempts) >= 8:
        login_attempts[key] = attempts
        return jsonify({"error": "Muitas tentativas. Aguarde alguns minutos e tente novamente."}), 429
    with user_db() as db:
        account = db.execute(
            """SELECT id, username, email, display_name, password_hash, password_salt,
                      bio, avatar_filename, banner_filename, session_version, created_at
               FROM ulvra_accounts WHERE username = ? OR email = ?""", (identity, identity)
        ).fetchone()
    valid = False
    if account:
        try:
            valid = hmac.compare_digest(
                hash_access_password(password, bytes.fromhex(account["password_salt"])),
                account["password_hash"]
            )
        except (TypeError, ValueError):
            valid = False
    if not valid:
        attempts.append(now)
        login_attempts[key] = attempts
        return jsonify({"error": "Usuário, e-mail ou senha incorretos."}), 401
    login_attempts.pop(key, None)
    session.clear()
    session.permanent = True
    session["ulvra_user_id"] = account["id"]
    session["ulvra_session_version"] = account["session_version"]
    session["ulvra_csrf"] = secrets.token_urlsafe(32)
    return jsonify({"ok": True, "csrf": session["ulvra_csrf"], "user": ulvra_public_account(account), "next": "/"})


@app.post("/api/ulvra/profile")
def ulvra_update_profile():
    if not ulvra_csrf_valid():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    account = ulvra_account_for_session()
    if not account:
        return jsonify({"error": "Entre na sua conta novamente."}), 401
    bio = " ".join(request.form.get("bio", "").split())
    if len(bio) > 160:
        return jsonify({"error": "A biografia deve ter até 160 caracteres."}), 400
    try:
        avatar = save_ulvra_image(request.files.get("avatar"), account["id"], "avatar")
        banner = save_ulvra_image(request.files.get("banner"), account["id"], "banner")
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    with user_db() as db:
        if avatar:
            db.execute("UPDATE ulvra_accounts SET avatar_filename = ? WHERE id = ?", (avatar, account["id"]))
        if banner:
            db.execute("UPDATE ulvra_accounts SET banner_filename = ? WHERE id = ?", (banner, account["id"]))
        db.execute("UPDATE ulvra_accounts SET bio = ? WHERE id = ?", (bio, account["id"]))
        updated = db.execute(
            """SELECT id, username, email, display_name, bio, avatar_filename,
                      banner_filename, session_version, created_at
               FROM ulvra_accounts WHERE id = ?""", (account["id"],)
        ).fetchone()
    return jsonify({"ok": True, "user": ulvra_public_account(updated)})


@app.get("/api/ulvra/media/<int:user_id>/<kind>")
def ulvra_profile_media(user_id, kind):
    if kind not in ("avatar", "banner"):
        return "", 404
    column = "avatar_filename" if kind == "avatar" else "banner_filename"
    with user_db() as db:
        row = db.execute(f"SELECT {column} AS filename FROM ulvra_accounts WHERE id = ?", (user_id,)).fetchone()
    if not row or not row["filename"]:
        return "", 404
    path = ULVRA_UPLOAD_ROOT / row["filename"]
    if not path.is_file():
        return "", 404
    response = send_file(path, mimetype="image/webp", conditional=True, max_age=3600)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.post("/api/ulvra/auth/logout")
def ulvra_logout():
    if not ulvra_csrf_valid():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    session.clear()
    return jsonify({"ok": True, "next": "/login"})



@app.before_request
def enforce_site_access():
    # O Abyssd é público. As rotas administrativas aplicam
    # sua própria proteção com @admin_required.
    if request.path.startswith(("/api/auth/", "/api/public/users", "/api/users/")):
        return jsonify({"error": "O sistema de contas de usuários foi desativado."}), 410
    return None




@app.get("/api/auth/status")
def access_status():
    if not session.get("access_csrf"):
        session["access_csrf"] = secrets.token_urlsafe(32)
    user = None
    pending = False
    pending_state = session.get("pending_access_user_id")
    if pending_state:
        with user_db() as db:
            row = db.execute(
                "SELECT display_name, status, session_version, avatar_filename FROM access_users WHERE id = ?",
                (pending_state,),
            ).fetchone()
        if not row or row["session_version"] != session.get("pending_access_session_version"):
            session.pop("pending_access_user_id", None)
            session.pop("pending_access_session_version", None)
            pending_state = None
        elif row["status"] == "approved":
            session.pop("pending_access_user_id", None)
            session.pop("pending_access_session_version", None)
            session["access_user_id"] = pending_state
            session["access_session_version"] = row["session_version"]
            session.permanent = True
            user = {"name": row["display_name"], "avatar": user_avatar_url(pending_state, row["avatar_filename"])}
        elif row["status"] == "pending":
            pending = True
        else:
            session.pop("pending_access_user_id", None)
            session.pop("pending_access_session_version", None)
            return jsonify({
                "authenticated": False,
                "pending": False,
                "rejected": True,
                "message": "Este cadastro não foi aprovado. Entre em contato com o administrador.",
                "csrf": session["access_csrf"],
            })
    if not user:
        user_id = session.get("access_user_id")
        if user_id:
            with user_db() as db:
                row = db.execute(
                    "SELECT display_name, session_version, avatar_filename FROM access_users WHERE id = ? AND status = 'approved'",
                    (user_id,),
                ).fetchone()
            if row and row["session_version"] == session.get("access_session_version"):
                user = {"name": row["display_name"], "avatar": user_avatar_url(user_id, row["avatar_filename"])}
    return jsonify({
        "authenticated": bool(user or session.get("abyssd_admin")),
        "pending": pending,
        "user": user,
        "csrf": session["access_csrf"],
    })

@app.post("/api/auth/register")
def access_register():
    if not valid_user_csrf():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403

    name = request.form.get("name", "")
    if not isinstance(name, str):
        return jsonify({"error": "Informe um nome válido."}), 400
    name = " ".join(name.split())
    if len(name) < 2 or len(name) > 40:
        return jsonify({"error": "O nome deve ter entre 2 e 40 caracteres."}), 400

    avatar_upload = request.files.get("avatar")
    if not avatar_upload or not avatar_upload.filename:
        return jsonify({"error": "A foto de perfil é obrigatória.", "code": "missing_avatar"}), 400
    avatar_data = None
    if avatar_upload and avatar_upload.filename:
        try:
            raw_avatar = avatar_upload.stream.read(5 * 1024 * 1024 + 1)
            if len(raw_avatar) > 5 * 1024 * 1024:
                return jsonify({"error": "A foto deve ter no máximo 5 MB."}), 413
            with Image.open(io.BytesIO(raw_avatar)) as check:
                check.verify()
            with Image.open(io.BytesIO(raw_avatar)) as source:
                image = ImageOps.exif_transpose(source)
                has_alpha = "A" in image.getbands() or "transparency" in image.info
                image = image.convert("RGBA" if has_alpha else "RGB")
                image.thumbnail((512, 512), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, format="WEBP", quality=86, method=6)
                avatar_data = output.getvalue()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            return jsonify({"error": "O arquivo selecionado não é uma imagem válida."}), 400
        except Exception:
            app.logger.exception("Falha ao processar foto de perfil")
            return jsonify({"error": "Não foi possível processar essa foto."}), 400

    password = secrets.token_urlsafe(24)
    fingerprint = password_fingerprint(password)
    salt = secrets.token_bytes(16)
    password_hash = hash_access_password(password, salt)
    avatar_filename = None
    try:
        with user_db() as db:
            cursor = db.execute(
                """INSERT INTO access_users
                   (display_name, password_hash, password_salt, password_fingerprint, status, created_at)
                   VALUES (?, ?, ?, ?, 'pending', ?)""",
                (name, password_hash, salt.hex(), fingerprint, utc_now()),
            )
            user_id = cursor.lastrowid
            if avatar_data:
                avatar_filename = f"{user_id}.webp"
                avatar_path = USER_AVATAR_ROOT / avatar_filename
                temp_path = USER_AVATAR_ROOT / f".{user_id}-{secrets.token_hex(6)}.uploading"
                temp_path.write_bytes(avatar_data)
                os.replace(temp_path, avatar_path)
                db.execute(
                    "UPDATE access_users SET avatar_filename = ? WHERE id = ?",
                    (avatar_filename, user_id),
                )
    except sqlite3.IntegrityError:
        return jsonify({"error": "Essa senha já está cadastrada. Tente novamente."}), 409
    return jsonify({
        "ok": True,
        "message": "Cadastro enviado. Guarde a senha abaixo. O acesso será liberado após a aprovação do administrador.",
        "generated_password": password,
    }), 201


@app.post("/api/auth/avatar")
def update_user_avatar():
    if not valid_user_csrf():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403

    user_id = session.get("access_user_id")
    if not user_id:
        return jsonify({"error": "Entre novamente para alterar sua foto."}), 401

    upload = request.files.get("avatar")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione uma imagem."}), 400

    try:
        raw_avatar = upload.stream.read(5 * 1024 * 1024 + 1)
        if not raw_avatar:
            return jsonify({"error": "O arquivo selecionado está vazio."}), 400
        if len(raw_avatar) > 5 * 1024 * 1024:
            return jsonify({"error": "A foto deve ter no máximo 5 MB."}), 413

        with Image.open(io.BytesIO(raw_avatar)) as check:
            check.verify()
        with Image.open(io.BytesIO(raw_avatar)) as source:
            image = ImageOps.exif_transpose(source)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            image.save(output, format="WEBP", quality=86, method=6)
            avatar_data = output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return jsonify({"error": "O arquivo selecionado não é uma imagem válida."}), 400
    except Exception:
        app.logger.exception("Falha ao processar nova foto de perfil")
        return jsonify({"error": "Não foi possível processar essa foto."}), 400

    with user_db() as db:
        account = db.execute(
            "SELECT avatar_filename FROM access_users WHERE id = ? AND status = 'approved'",
            (user_id,),
        ).fetchone()
        if not account:
            return jsonify({"error": "Conta não encontrada ou sem autorização."}), 403
        filename = account["avatar_filename"] or f"{user_id}.webp"
        avatar_path = USER_AVATAR_ROOT / filename
        temp_path = USER_AVATAR_ROOT / f".{user_id}-{secrets.token_hex(6)}.uploading"
        temp_path.write_bytes(avatar_data)
        os.replace(temp_path, avatar_path)
        db.execute(
            "UPDATE access_users SET avatar_filename = ? WHERE id = ?",
            (filename, user_id),
        )

    return jsonify({
        "ok": True,
        "user_id": user_id,
        "avatar": user_avatar_url(user_id, filename),
        "message": "Foto de perfil atualizada.",
    })


@app.get("/api/public/users")
def public_users():
    with user_db() as db:
        rows = db.execute(
            """SELECT id, display_name, avatar_filename, status
               FROM access_users
               WHERE status IN ('approved', 'blocked')
               ORDER BY id DESC"""
        ).fetchall()
    return jsonify({
        "users": [
            {
                "id": row["id"],
                "name": row["display_name"],
                "status": row["status"],
                "avatar": user_avatar_url(row["id"], row["avatar_filename"]),
            }
            for row in rows
        ]
    })


@app.get("/api/users/<int:user_id>/avatar")
def public_user_avatar(user_id):
    with user_db() as db:
        row = db.execute(
            "SELECT avatar_filename FROM access_users WHERE id = ? AND status IN ('approved', 'blocked')",
            (user_id,),
        ).fetchone()
    if not row or not row["avatar_filename"]:
        return "", 404
    avatar_path = USER_AVATAR_ROOT / row["avatar_filename"]
    if not avatar_path.is_file():
        return "", 404
    response = send_file(avatar_path, mimetype="image/webp", conditional=True, max_age=0)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/auth/login")
def access_login():
    if not valid_user_csrf():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    if not isinstance(password, str) or not password:
        return jsonify({"error": "Informe sua senha."}), 400
    fingerprint = password_fingerprint(password)
    with user_db() as db:
        account = db.execute(
            "SELECT id, password_hash, password_salt, status, session_version FROM access_users WHERE password_fingerprint = ?",
            (fingerprint,),
        ).fetchone()
        # Compatibilidade caso a chave de sessão tenha sido regenerada:
        # o hash scrypt continua válido mesmo quando o fingerprint HMAC muda.
        if not account:
            candidates = db.execute(
                "SELECT id, password_hash, password_salt, status, session_version FROM access_users"
            ).fetchall()
            for candidate_account in candidates:
                try:
                    candidate_salt = bytes.fromhex(candidate_account["password_salt"])
                    candidate_hash = hash_access_password(password, candidate_salt)
                    if hmac.compare_digest(candidate_hash, candidate_account["password_hash"]):
                        account = candidate_account
                        db.execute(
                            "UPDATE access_users SET password_fingerprint = ? WHERE id = ?",
                            (fingerprint, account["id"]),
                        )
                        break
                except (TypeError, ValueError):
                    continue
    if not account:
        return jsonify({"error": "Senha não encontrada."}), 401
    try:
        salt = bytes.fromhex(account["password_salt"])
        candidate = hash_access_password(password, salt)
        valid = hmac.compare_digest(candidate, account["password_hash"])
    except (TypeError, ValueError):
        valid = False
    if not valid:
        return jsonify({"error": "Senha incorreta."}), 401
    if account["status"] == "pending":
        session.clear()
        session["pending_access_user_id"] = account["id"]
        session["pending_access_session_version"] = account["session_version"]
        session["access_csrf"] = secrets.token_urlsafe(32)
        session.permanent = True
        return jsonify({
            "ok": True,
            "pending": True,
            "message": "Cadastro aguardando aprovação do administrador.",
        }), 202
    if account["status"] == "blocked":
        return jsonify({
            "error": "ESSA CONTA FOI BRUTALMENTE BLOQUEADA.",
            "code": "account_blocked",
        }), 403
    if account["status"] != "approved":
        return jsonify({"error": "Este acesso não está autorizado. Entre em contato com o administrador."}), 403
    session.clear()
    session.permanent = True
    session["access_user_id"] = account["id"]
    session["access_session_version"] = account["session_version"]
    session["access_csrf"] = secrets.token_urlsafe(32)
    return jsonify({"ok": True, "message": "Acesso liberado.", "csrf": session["access_csrf"]})

@app.post("/api/auth/recovery/request")
def request_password_recovery():
    if not valid_user_csrf():
        return jsonify({"error": "Sessão inválida. Atualize a página."}), 403
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name", "")).split())[:40]
    if len(name) < 2:
        return jsonify({"error": "Informe o nome usado no cadastro."}), 400
    with user_db() as db:
        matches = db.execute(
            "SELECT id FROM access_users WHERE display_name = ? COLLATE NOCASE",
            (name,),
        ).fetchall()
        if len(matches) != 1:
            return jsonify({"error": "Não foi possível localizar uma conta única com esse nome. Confira o nome com o administrador."}), 404
        user_id = matches[0]["id"]
        active = db.execute(
            "SELECT id, status FROM password_recovery_requests WHERE user_id = ? AND status IN ('pending','approved') AND expires_at > ? ORDER BY id DESC LIMIT 1",
            (user_id, utc_now()),
        ).fetchone()
        if active and active["status"] == "pending":
            return jsonify({"error": "Sua solicitação já foi enviada e ainda aguarda a aprovação do administrador. Use o código anterior ou aguarde a análise."}), 409
        if active and active["status"] == "approved":
            # Permite reiniciar a recuperação caso a senha gerada anteriormente tenha sido perdida.
            # O código aprovado anterior deixa de ser válido e exige nova aprovação.
            db.execute(
                "UPDATE password_recovery_requests SET status = 'expired' WHERE id = ?",
                (active["id"],),
            )
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz!@#$%&*+-=?"
        code = "".join(secrets.choice(alphabet) for _ in range(27))
        code_hash = hmac.new(app.config["SECRET_KEY"].encode(), code.encode(), hashlib.sha256).hexdigest()
        now = datetime.now(timezone.utc)
        expires = now.timestamp() + 3600
        expires_at = datetime.fromtimestamp(expires, timezone.utc).isoformat()
        db.execute(
            "INSERT INTO password_recovery_requests (user_id, code_hash, created_at, expires_at, status) VALUES (?, ?, ?, ?, 'pending')",
            (user_id, code_hash, now.isoformat(), expires_at),
        )
    phone = re.sub(r"\D", "", os.environ.get("ABYSSD_ADMIN_WHATSAPP", ""))
    message = "Olá, solicito a recuperação da minha conta no Abyssd. Meu código de verificação é: " + code
    whatsapp_url = "https://wa.me/" + phone + "?text=" + __import__("urllib.parse", fromlist=["quote"]).quote(message) if phone else None
    return jsonify({"ok": True, "code": code, "whatsapp_url": whatsapp_url, "expires_in": 3600})


@app.post("/api/auth/recovery/status")
def password_recovery_status():
    # A recuperação é autorizada pelo código secreto de 27 caracteres,
    # não pela sessão CSRF do navegador.
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name", "")).split())[:40]
    code = str(data.get("code", "")).strip()
    if len(code) != 27:
        return jsonify({"error": "Código inválido."}), 400
    code_hash = hmac.new(app.config["SECRET_KEY"].encode(), code.encode(), hashlib.sha256).hexdigest()
    with user_db() as db:
        row = db.execute(
            """SELECT r.status, r.expires_at, r.code_hash FROM password_recovery_requests r
               JOIN access_users u ON u.id = r.user_id
               WHERE u.display_name = ? COLLATE NOCASE
               ORDER BY r.id DESC LIMIT 1""",
            (name,),
        ).fetchone()
    if not row or row["expires_at"] <= utc_now():
        return jsonify({"approved": False, "expired": True})
    if not hmac.compare_digest(row["code_hash"], code_hash):
        return jsonify({"error": "Código não confere."}), 403
    return jsonify({"approved": row["status"] == "approved", "expired": row["status"] in ("expired", "rejected", "used")})


@app.post("/api/auth/recovery/complete")
def complete_password_recovery():
    # A recuperação é autorizada pelo código secreto de 27 caracteres,
    # não pela sessão CSRF do navegador.
    data = request.get_json(silent=True) or {}
    name = " ".join(str(data.get("name", "")).split())[:40]
    code = str(data.get("code", "")).strip()
    if len(code) != 27:
        return jsonify({"error": "Código de recuperação inválido."}), 400
    code_hash = hmac.new(app.config["SECRET_KEY"].encode(), code.encode(), hashlib.sha256).hexdigest()
    with user_db() as db:
        row = db.execute(
            """SELECT r.id AS request_id, r.user_id, r.code_hash, r.status, r.expires_at
               FROM password_recovery_requests r JOIN access_users u ON u.id = r.user_id
               WHERE u.display_name = ? COLLATE NOCASE
               ORDER BY r.id DESC LIMIT 1""",
            (name,),
        ).fetchone()
        if not row or row["status"] != "approved" or row["expires_at"] <= utc_now() or not hmac.compare_digest(row["code_hash"], code_hash):
            return jsonify({"error": "Código inválido, expirado ou ainda não aprovado pelo administrador."}), 403
        generated_password = secrets.token_urlsafe(24)
        salt = secrets.token_bytes(16)
        password_hash = hash_access_password(generated_password, salt)
        fingerprint = password_fingerprint(generated_password)
        try:
            db.execute(
                """UPDATE access_users SET password_hash = ?, password_salt = ?,
                   password_fingerprint = ?, session_version = session_version + 1
                   WHERE id = ?""",
                (password_hash, salt.hex(), fingerprint, row["user_id"]),
            )
        except sqlite3.IntegrityError:
            return jsonify({"error": "Não foi possível gerar uma credencial única. Tente novamente."}), 409
        db.execute(
            "UPDATE password_recovery_requests SET status = 'used' WHERE id = ?",
            (row["request_id"],),
        )
    session.clear()
    session["access_csrf"] = secrets.token_urlsafe(32)
    return jsonify({
        "ok": True,
        "message": "Nova senha gerada com sucesso.",
        "generated_password": generated_password,
        "csrf": session["access_csrf"],
    })


@app.post("/api/auth/logout")
def access_logout():
    if not valid_user_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    session.clear()
    return jsonify({"ok": True})


def admin_required(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not session.get("abyssd_admin"):
            return jsonify({"error": "Acesso administrativo necessário."}), 401
        return function(*args, **kwargs)
    return wrapped


@app.get("/api/admin/users")
@admin_required
def admin_list_users():
    with user_db() as db:
        rows = db.execute(
            """SELECT id, display_name, status, created_at
               FROM access_users ORDER BY
               CASE status WHEN 'pending' THEN 0 WHEN 'approved' THEN 1 ELSE 2 END,
               id DESC"""
        ).fetchall()
    return jsonify({"users": [dict(row) for row in rows]})


@app.get("/api/admin/recovery-requests")
@admin_required
def admin_recovery_requests():
    with user_db() as db:
        rows = db.execute(
            """SELECT r.id, r.user_id, u.display_name, r.created_at, r.expires_at
               FROM password_recovery_requests r JOIN access_users u ON u.id = r.user_id
               WHERE r.status = 'pending' AND r.expires_at > ?
               ORDER BY r.id DESC""",
            (utc_now(),),
        ).fetchall()
    return jsonify({"requests": [dict(row) for row in rows]})


@app.post("/api/admin/recovery-requests/<int:request_id>/review")
@admin_required
def admin_review_recovery(request_id):
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    data = request.get_json(silent=True) or {}
    action = str(data.get("action", "approve")).lower()
    if action == "reject":
        with user_db() as db:
            row = db.execute(
                "SELECT status, expires_at FROM password_recovery_requests WHERE id = ?",
                (request_id,),
            ).fetchone()
            if not row or row["status"] != "pending" or row["expires_at"] <= utc_now():
                return jsonify({"error": "Solicitação inexistente ou expirada."}), 404
            db.execute(
                "UPDATE password_recovery_requests SET status = 'rejected' WHERE id = ?",
                (request_id,),
            )
        return jsonify({"ok": True, "message": "Solicitação negada. A pessoa já pode gerar um novo código."})
    if action != "approve":
        return jsonify({"error": "Ação inválida."}), 400
    code = str(data.get("code", "")).strip()
    if len(code) != 27:
        return jsonify({"error": "Informe o código de 27 caracteres recebido pelo WhatsApp."}), 400
    code_hash = hmac.new(app.config["SECRET_KEY"].encode(), code.encode(), hashlib.sha256).hexdigest()
    with user_db() as db:
        row = db.execute(
            "SELECT code_hash, expires_at, status FROM password_recovery_requests WHERE id = ?",
            (request_id,),
        ).fetchone()
        if not row or row["status"] != "pending" or row["expires_at"] <= utc_now():
            return jsonify({"error": "Solicitação inexistente ou expirada."}), 404
        if not hmac.compare_digest(row["code_hash"], code_hash):
            return jsonify({"error": "O código não confere."}), 403
        db.execute("UPDATE password_recovery_requests SET status = 'approved' WHERE id = ?", (request_id,))
    return jsonify({"ok": True, "message": "Código confirmado. A pessoa já pode redefinir a senha."})


@app.post("/api/admin/users/<int:user_id>/<action>")
@admin_required
def admin_review_user(user_id, action):
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    if action == "delete":
        with user_db() as db:
            row = db.execute(
                "SELECT avatar_filename FROM access_users WHERE id = ?", (user_id,)
            ).fetchone()
            if not row:
                return jsonify({"error": "Cadastro não encontrado."}), 404
            db.execute("DELETE FROM access_users WHERE id = ?", (user_id,))
        if row["avatar_filename"]:
            (USER_AVATAR_ROOT / row["avatar_filename"]).unlink(missing_ok=True)
        return jsonify({"ok": True, "message": "Usuário removido permanentemente do sistema."})

    transitions = {
        "approve": "approved",
        "reject": "rejected",
        "block": "blocked",
        "reactivate": "approved",
    }
    status = transitions.get(action)
    if not status:
        return jsonify({"error": "Ação inválida."}), 400
    with user_db() as db:
        cursor = db.execute(
            """UPDATE access_users
               SET status = ?, session_version = session_version + 1, reviewed_at = ?
               WHERE id = ?""",
            (status, utc_now(), user_id),
        )
        if cursor.rowcount == 0:
            return jsonify({"error": "Cadastro não encontrado."}), 404
    return jsonify({"ok": True, "message": "Status do acesso atualizado."})



@app.get("/")
def index():
    if not ulvra_account_for_session():
        return redirect("/login")
    return send_from_directory(ROOT, "index.html")


@app.get("/register")
def register_page():
    if ulvra_account_for_session():
        return redirect("/register/profile")
    return send_from_directory(ROOT, "register.html")


@app.get("/login")
def login_page():
    if ulvra_account_for_session():
        return redirect("/")
    return send_from_directory(ROOT, "login.html")


@app.get("/register/profile")
def profile_setup_page():
    if not ulvra_account_for_session():
        return redirect("/register")
    return send_from_directory(ROOT, "profile-setup.html")


@app.get("/assets/<path:filename>")
def portal_assets(filename):
    return send_from_directory(ROOT / "assets", filename)


@app.get("/abyssd")
@app.get("/abyssd/")
def abyssd_index():
    return send_from_directory(ROOT / "abyssd", "index.html")



def load_admin_auth():
    try:
        return json.loads(AUTH_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def admin_required(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        if not session.get("abyssd_admin"):
            return jsonify({"error": "Acesso administrativo necessário."}), 401
        return function(*args, **kwargs)
    return wrapped


def valid_admin_csrf():
    supplied = request.headers.get("X-CSRF-Token", "")
    expected = session.get("admin_csrf", "")
    return bool(supplied and expected and hmac.compare_digest(supplied, expected))


@app.get("/abyssd/admin")
def abyssd_admin_page():
    return send_from_directory(ROOT / "abyssd", "admin.html")


@app.get("/api/admin/status")
def admin_status():
    if not session.get("admin_csrf"):
        session["admin_csrf"] = secrets.token_urlsafe(32)
    return jsonify({"authenticated": bool(session.get("abyssd_admin")), "configured": bool(load_admin_auth()), "csrf": session["admin_csrf"]})


@app.post("/api/admin/login")
def admin_login():
    if not valid_admin_csrf():
        return jsonify({"error": "Sessão inválida. Atualize a página e tente novamente."}), 403
    data = request.get_json(silent=True) or {}
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    auth = load_admin_auth()
    if not auth or not isinstance(password, str):
        return jsonify({"error": "Credenciais inválidas ou administrador não configurado."}), 401
    try:
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(auth["salt"]), int(auth["iterations"])).hex()
        valid = hmac.compare_digest(candidate, auth["password_hash"])
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        return jsonify({"error": "Senha incorreta."}), 401
    session.clear()
    session.permanent = True
    session["abyssd_admin"] = True
    session["admin_csrf"] = secrets.token_urlsafe(32)
    return jsonify({"ok": True, "csrf": session["admin_csrf"]})


@app.post("/api/admin/logout")
@admin_required
def admin_logout():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    session.clear()
    return jsonify({"ok": True})


@app.get("/api/admin/image")
@admin_required
def admin_image_status():
    return jsonify({"has_image": DISPLAY_IMAGE.is_file()})


@app.post("/api/admin/image")
@admin_required
def admin_upload_image():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione um arquivo de imagem."}), 400
    try:
        upload.stream.seek(0)
        with Image.open(upload.stream) as check:
            check.verify()
        upload.stream.seek(0)
        with Image.open(upload.stream) as source:
            image = ImageOps.exif_transpose(source)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            temp_path = INSTANCE_ROOT / ("display-image-" + secrets.token_hex(8) + ".uploading")
            image.save(temp_path, format="WEBP", quality=90, method=6)
        os.replace(temp_path, DISPLAY_IMAGE)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return jsonify({"error": "O arquivo não é uma imagem válida ou é grande demais."}), 400
    except Exception:
        app.logger.exception("Falha ao processar imagem administrativa")
        return jsonify({"error": "Não foi possível processar essa imagem."}), 400
    return jsonify({"ok": True, "message": "Imagem atualizada."})


@app.delete("/api/admin/image")
@admin_required
def admin_delete_image():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    DISPLAY_IMAGE.unlink(missing_ok=True)
    return jsonify({"ok": True, "message": "Imagem removida."})


@app.get("/api/admin/background")
@admin_required
def admin_background_status():
    video_path = next((p for p in (SITE_BACKGROUND_VIDEO.with_suffix(".mp4"), SITE_BACKGROUND_VIDEO.with_suffix(".webm")) if p.is_file()), None)
    return jsonify({"has_image": SITE_BACKGROUND.is_file(), "has_video": video_path is not None, "has_music": SITE_BACKGROUND_MUSIC.is_file()})


@app.post("/api/admin/background")
@admin_required
def admin_upload_background():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione um arquivo de imagem."}), 400
    try:
        upload.stream.seek(0)
        with Image.open(upload.stream) as check:
            check.verify()
        upload.stream.seek(0)
        with Image.open(upload.stream) as source:
            image = ImageOps.exif_transpose(source)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            temp_path = INSTANCE_ROOT / ("site-background-" + secrets.token_hex(8) + ".uploading")
            image.save(temp_path, format="WEBP", quality=88, method=6)
        os.replace(temp_path, SITE_BACKGROUND)
        SITE_BACKGROUND_VIDEO.with_suffix(".mp4").unlink(missing_ok=True)
        SITE_BACKGROUND_VIDEO.with_suffix(".webm").unlink(missing_ok=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return jsonify({"error": "O arquivo não é uma imagem válida ou é grande demais."}), 400
    except Exception:
        app.logger.exception("Falha ao processar imagem de fundo")
        return jsonify({"error": "Não foi possível processar essa imagem."}), 400
    return jsonify({"ok": True, "message": "Imagem de fundo atualizada."})


@app.post("/api/admin/background/video")
@admin_required
def admin_upload_background_video():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    upload = request.files.get("video")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione um vídeo MP4, WebM ou MKV."}), 400
    suffix = Path(upload.filename).suffix.lower()
    if suffix not in (".mp4", ".webm", ".mkv"):
        return jsonify({"error": "Formato não aceito. Use MP4, WebM ou MKV."}), 400
    if request.content_length and request.content_length > 210 * 1024 * 1024:
        return jsonify({"error": "O vídeo ultrapassa o limite de 200 MB."}), 413

    token = secrets.token_hex(8)
    temp_path = INSTANCE_ROOT / ("site-background-video-" + token + ".uploading")
    converted_path = INSTANCE_ROOT / ("site-background-video-" + token + "-converted.mp4")
    target = SITE_BACKGROUND_VIDEO.with_suffix(".mp4" if suffix == ".mkv" else suffix)
    try:
        upload.save(temp_path)
        if not temp_path.is_file() or temp_path.stat().st_size == 0:
            raise ValueError("O arquivo de vídeo está vazio.")

        if suffix == ".mkv":
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                temp_path.unlink(missing_ok=True)
                return jsonify({"error": "Para usar MKV, o servidor precisa ter o FFmpeg instalado. Instale o pacote ffmpeg e tente novamente."}), 503
            try:
                subprocess.run(
                    [
                        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(temp_path), "-map", "0:v:0", "-an", "-sn", "-dn",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                        str(converted_path),
                    ],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    timeout=600,
                )
            except subprocess.TimeoutExpired:
                raise ValueError("A conversão do MKV demorou demais. Tente um vídeo menor.")
            except subprocess.CalledProcessError as error:
                detail = error.stderr.decode("utf-8", errors="replace")[-500:]
                app.logger.warning("FFmpeg não conseguiu converter o MKV: %s", detail)
                raise ValueError("Não foi possível converter esse MKV. Verifique se o arquivo contém vídeo válido.")
            if not converted_path.is_file() or converted_path.stat().st_size == 0:
                raise ValueError("A conversão do MKV não gerou um vídeo válido.")
            os.replace(converted_path, target)
        else:
            os.replace(temp_path, target)

        SITE_BACKGROUND.unlink(missing_ok=True)
        SITE_BACKGROUND_VIDEO.with_suffix(".mp4" if target.suffix == ".webm" else ".webm").unlink(missing_ok=True)
    except ValueError as error:
        temp_path.unlink(missing_ok=True)
        converted_path.unlink(missing_ok=True)
        return jsonify({"error": str(error)}), 400
    except Exception:
        temp_path.unlink(missing_ok=True)
        converted_path.unlink(missing_ok=True)
        app.logger.exception("Falha ao salvar vídeo de fundo")
        return jsonify({"error": "Não foi possível salvar o vídeo. Verifique o arquivo e tente novamente."}), 400
    finally:
        temp_path.unlink(missing_ok=True)
        converted_path.unlink(missing_ok=True)
    return jsonify({"ok": True, "message": "Vídeo de fundo atualizado. O MKV, quando enviado, foi convertido para MP4 compatível com navegadores."})


@app.post("/api/admin/background/music")
@admin_required
def admin_upload_background_music():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    upload = request.files.get("music")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione um arquivo de áudio ou vídeo."}), 400
    if request.content_length and request.content_length > 210 * 1024 * 1024:
        return jsonify({"error": "O arquivo ultrapassa o limite de 200 MB."}), 413

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return jsonify({"error": "O servidor precisa ter FFmpeg instalado para converter o arquivo enviado."}), 503

    token = secrets.token_hex(8)
    temp_path = INSTANCE_ROOT / ("site-background-music-" + token + ".uploading")
    converted_path = INSTANCE_ROOT / ("site-background-music-" + token + ".mp3")
    try:
        upload.save(temp_path)
        if not temp_path.is_file() or temp_path.stat().st_size == 0:
            raise ValueError("O arquivo enviado está vazio.")
        try:
            subprocess.run(
                [
                    ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(temp_path), "-map", "0:a:0", "-vn", "-sn", "-dn",
                    "-map_metadata", "-1", "-codec:a", "libmp3lame",
                    "-b:a", "192k", "-ar", "44100", "-ac", "2",
                    str(converted_path),
                ],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                timeout=600,
            )
        except subprocess.TimeoutExpired:
            raise ValueError("A conversão demorou demais. Tente um arquivo menor.")
        except subprocess.CalledProcessError as error:
            detail = error.stderr.decode("utf-8", errors="replace")[-500:]
            app.logger.warning("FFmpeg não conseguiu extrair áudio: %s", detail)
            raise ValueError("Não foi possível extrair áudio desse arquivo. Verifique se ele contém uma faixa de áudio válida.")
        if not converted_path.is_file() or converted_path.stat().st_size == 0:
            raise ValueError("A conversão não gerou um arquivo de áudio válido.")
        os.replace(converted_path, SITE_BACKGROUND_MUSIC)
    except ValueError as error:
        return jsonify({"error": str(error)}), 400
    except Exception:
        app.logger.exception("Falha ao salvar música de fundo")
        return jsonify({"error": "Não foi possível processar o arquivo enviado."}), 400
    finally:
        temp_path.unlink(missing_ok=True)
        converted_path.unlink(missing_ok=True)
    return jsonify({"ok": True, "message": "Música de fundo atualizada e convertida para MP3."})


@app.delete("/api/admin/background/music")
@admin_required
def admin_delete_background_music():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    SITE_BACKGROUND_MUSIC.unlink(missing_ok=True)
    return jsonify({"ok": True, "message": "Música de fundo removida."})


@app.get("/api/site-background-music")
def site_background_music():
    if not SITE_BACKGROUND_MUSIC.is_file():
        return "", 404
    response = send_file(SITE_BACKGROUND_MUSIC, mimetype="audio/mpeg", conditional=True)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.delete("/api/admin/background")
@admin_required
def admin_delete_background():
    if not valid_admin_csrf():
        return jsonify({"error": "Token de segurança inválido."}), 403
    SITE_BACKGROUND.unlink(missing_ok=True)
    SITE_BACKGROUND_VIDEO.with_suffix(".mp4").unlink(missing_ok=True)
    SITE_BACKGROUND_VIDEO.with_suffix(".webm").unlink(missing_ok=True)
    return jsonify({"ok": True, "message": "Fundo removido."})


@app.get("/api/site-background")
def site_background():
    if not SITE_BACKGROUND.is_file():
        return "", 404
    response = send_file(SITE_BACKGROUND, mimetype="image/webp", conditional=True)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/site-background-video")
def site_background_video():
    video_path = next((p for p in (SITE_BACKGROUND_VIDEO.with_suffix(".mp4"), SITE_BACKGROUND_VIDEO.with_suffix(".webm")) if p.is_file()), None)
    if video_path is None:
        return "", 404
    mimetype = "video/mp4" if video_path.suffix == ".mp4" else "video/webm"
    response = send_file(video_path, mimetype=mimetype, conditional=True)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/hero-image")
def hero_image():
    if not DISPLAY_IMAGE.is_file():
        return "", 404
    response = send_file(DISPLAY_IMAGE, mimetype="image/webp", conditional=True)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health():
    return jsonify({"status": "ok", "service": "Abyssd.io"})


@app.get("/api/search")
def api_search():
    query = (request.args.get("q") or "").strip()
    if len(query) < 2 or len(query) > 160:
        return jsonify({"error": "A pesquisa deve ter entre 2 e 160 caracteres."}), 400
    platform = (request.args.get("platform") or "all").strip().lower()
    if platform not in ("all", "youtube", "soundcloud", "tiktok"):
        return jsonify({"error": "Plataforma de pesquisa inválida."}), 400
    try:
        results = search_tiktok_videos(query) if platform == "tiktok" else search_media(query, platform=platform)
        return jsonify({"results": results})
    except Exception:
        app.logger.exception("Falha na pesquisa")
        return jsonify({"error": "Não foi possível pesquisar agora. Tente novamente."}), 502


@app.post("/api/inspect")
def api_inspect():
    data = request.get_json(silent=True) or {}
    try:
        url = validate_media_url(data.get("url", ""))
        parsed_url = urlsplit(url)
        source_host = (parsed_url.hostname or "").lower().removeprefix("www.")
        if source_host == "instagram.com" and parsed_url.path.strip("/").count("/") == 0:
            raise ValueError("O Instagram não libera a listagem completa de perfis públicos pelo extrator atual. Use o link direto de um Reel ou publicação.")
        collection_items = list_media_from_url(url, limit=12, start=1)
        if collection_items:
            first = collection_items[0]
            try:
                media = inspect_media(first["url"])
            except Exception:
                media = dict(first)
                media["heights"] = []
            media["platform"] = first.get("platform") or media.get("platform")
            if media.get("platform") == "tiktok":
                profile_match = re.search(r"tiktok\.com/@([A-Za-z0-9._]{2,30})", url, re.I)
                if profile_match:
                    media["creator_username"] = profile_match.group(1)
                    media["creator_profile_url"] = f"https://www.tiktok.com/@{profile_match.group(1)}"
            return jsonify({
                "media": media,
                "items": collection_items,
                "next_start": 13 if len(collection_items) == 12 else None,
            })
        media = inspect_media(url)
        creator_profile_url = media.get("creator_profile_url")
        if creator_profile_url:
            creator_items = list_media_from_url(creator_profile_url, limit=12, start=1)
            if creator_items:
                return jsonify({
                    "media": media,
                    "items": creator_items,
                    "next_start": 13 if len(creator_items) == 12 else None,
                })
        return jsonify({"media": media, "items": []})
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        app.logger.exception("Falha ao consultar URL")
        return jsonify({"error": "Não foi possível consultar esse conteúdo."}), 502



@app.post("/api/link-collection")
def api_link_collection():
    data = request.get_json(silent=True) or {}
    try:
        url = validate_media_url(data.get("url", ""))
        start = max(1, int(data.get("start", 1)))
        items = list_media_from_url(url, limit=12, start=start)
        return jsonify({
            "items": items,
            "count": len(items),
            "next_start": start + len(items) if len(items) == 12 else None,
        })
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        app.logger.exception("Falha ao consultar coleção da URL")
        return jsonify({"error": "Não foi possível carregar os itens desse perfil ou playlist."}), 502


@app.get("/api/creator-videos")
def api_creator_videos():
    username = (request.args.get("username") or "").strip()
    profile_url = (request.args.get("profile_url") or "").strip()
    try:
        start = int(request.args.get("start", "1"))
        limit = int(request.args.get("limit", "12"))
        if start < 1 or limit < 1 or limit > 24:
            raise ValueError("Paginação inválida.")

        if profile_url:
            profile_url = validate_media_url(profile_url)
            parsed = urlsplit(profile_url)
            host = (parsed.hostname or "").lower().removeprefix("www.")
            platform = (
                "youtube" if host in ("youtube.com", "m.youtube.com", "music.youtube.com")
                else "soundcloud" if host == "soundcloud.com" or host.endswith(".soundcloud.com")
                else "tiktok" if host.endswith("tiktok.com")
                else "instagram" if host in ("instagram.com", "m.instagram.com")
                else "unknown"
            )
            if platform == "tiktok":
                match = re.search(r"tiktok\.com/@([A-Za-z0-9._]{2,30})", profile_url, re.I)
                if not match:
                    raise ValueError("Perfil TikTok inválido.")
                return jsonify(list_creator_videos(match.group(1), start=start, limit=limit))
            if platform in ("youtube", "soundcloud"):
                videos = list_media_from_url(profile_url, limit=limit, start=start)
                creator_name = videos[0].get("uploader") if videos else parsed.path.strip("/").split("/")[0]
                return jsonify({
                    "creator": {
                        "username": parsed.path.strip("/").split("/")[0],
                        "name": creator_name or "Criador",
                        "profile_url": profile_url,
                        "avatar": None,
                    },
                    "videos": videos,
                    "next_start": start + len(videos) if len(videos) == limit else None,
                })
            if platform == "instagram":
                return jsonify({
                    "creator": {
                        "username": parsed.path.strip("/").split("/")[0],
                        "name": username or parsed.path.strip("/").split("/")[0] or "Criador",
                        "profile_url": profile_url,
                        "avatar": None,
                    },
                    "videos": [],
                    "next_start": None,
                    "message": "O Instagram não forneceu uma listagem pública de vídeos para este perfil. Você ainda pode abrir o perfil original.",
                })
            raise ValueError("Plataforma de criador não compatível.")

        return jsonify(list_creator_videos(username, start=start, limit=limit))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception:
        app.logger.exception("Falha ao consultar vídeos do criador")
        return jsonify({"error": "Não foi possível carregar os vídeos públicos desse perfil."}), 502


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
