#!/usr/bin/env python3
"""Backend web do Abyssd.io."""
from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import threading
import time
import json
import hmac
import hashlib
import urllib.request
import warnings
from functools import wraps

from PIL import Image, ImageOps, UnidentifiedImageError
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from urllib.parse import urlsplit

from flask import Flask, jsonify, request, send_file, send_from_directory, session
from abyssd import download_media, inspect_media, search_media

ROOT = Path(__file__).resolve().parent
TEMP_ROOT = ROOT / "downloads" / "temp"
INSTANCE_ROOT = ROOT / "instance"
AUTH_FILE = INSTANCE_ROOT / "admin_auth.json"
SESSION_KEY_FILE = INSTANCE_ROOT / "session_secret"
DISPLAY_IMAGE = INSTANCE_ROOT / "display-image.webp"
SITE_BACKGROUND = INSTANCE_ROOT / "site-background.webp"
SITE_BACKGROUND_VIDEO = INSTANCE_ROOT / "site-background-video"
SITE_BACKGROUND_MUSIC = INSTANCE_ROOT / "site-background-music.mp3"
INSTANCE_ROOT.mkdir(parents=True, exist_ok=True)
if not SESSION_KEY_FILE.exists():
    SESSION_KEY_FILE.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    try:
        SESSION_KEY_FILE.chmod(0o600)
    except OSError:
        pass
TEMP_ROOT.mkdir(parents=True, exist_ok=True)
HOST = os.environ.get("ABYSSD_HOST", "127.0.0.1")
PORT = int(os.environ.get("ABYSSD_PORT", "9393"))
MAX_ACTIVE_JOBS = max(1, min(int(os.environ.get("ABYSSD_MAX_JOBS", "2")), 4))
JOB_TTL_SECONDS = int(os.environ.get("ABYSSD_JOB_TTL", "600"))
ALLOWED_HOSTS = ("youtube.com", "youtu.be", "soundcloud.com", "tiktok.com", "instagram.com")

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config.update(MAX_CONTENT_LENGTH=220 * 1024 * 1024, SECRET_KEY=SESSION_KEY_FILE.read_text(encoding="utf-8").strip(), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("ABYSSD_COOKIE_SECURE", "0") == "1", PERMANENT_SESSION_LIFETIME=7200)
Image.MAX_IMAGE_PIXELS = 40_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)
login_attempts = {}
executor = ThreadPoolExecutor(max_workers=MAX_ACTIVE_JOBS)
jobs = {}
jobs_lock = threading.RLock()
ERASED_MODEL_LOCK = threading.Lock()
ERASED_MODEL_SESSION = None
ERASED_UPSCALE_LOCK = threading.Lock()
ERASED_UPSCALE_SESSION = None
ERASED_UPSCALE_MODEL_DIR = INSTANCE_ROOT / "models"
ERASED_UPSCALE_MODEL_PATH = ERASED_UPSCALE_MODEL_DIR / "real-esrgan-x4plus.onnx"
ERASED_UPSCALE_MODEL_URL = "https://huggingface.co/skillsafe-ai/realesrgan-x4plus/resolve/main/model.onnx"
ERASED_UPSCALE_MODEL_SHA256 = "4851ec156207d271f5328605d0582eeb851e656227da8aca093ced9e60789291"


def load_erased_upscale_session():
    """Baixa uma única vez e mantém o Real-ESRGAN carregado no servidor."""
    global ERASED_UPSCALE_SESSION
    if ERASED_UPSCALE_SESSION is not None:
        return ERASED_UPSCALE_SESSION

    ERASED_UPSCALE_MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if not ERASED_UPSCALE_MODEL_PATH.is_file():
        temporary_path = ERASED_UPSCALE_MODEL_PATH.with_suffix(".onnx.downloading")
        try:
            request_model = urllib.request.Request(
                ERASED_UPSCALE_MODEL_URL,
                headers={"User-Agent": "ULVRA-Erased/1.0"},
            )
            digest = hashlib.sha256()
            with urllib.request.urlopen(request_model, timeout=120) as response, temporary_path.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    output.write(chunk)
            if digest.hexdigest() != ERASED_UPSCALE_MODEL_SHA256:
                raise ValueError("A verificação de integridade do modelo Real-ESRGAN falhou.")
            os.replace(temporary_path, ERASED_UPSCALE_MODEL_PATH)
        except Exception:
            temporary_path.unlink(missing_ok=True)
            raise

    actual_digest = hashlib.sha256(ERASED_UPSCALE_MODEL_PATH.read_bytes()).hexdigest()
    if actual_digest != ERASED_UPSCALE_MODEL_SHA256:
        ERASED_UPSCALE_MODEL_PATH.unlink(missing_ok=True)
        raise ValueError("O arquivo local do modelo Real-ESRGAN está corrompido.")

    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = max(1, min(os.cpu_count() or 1, 2))
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    ERASED_UPSCALE_SESSION = ort.InferenceSession(
        str(ERASED_UPSCALE_MODEL_PATH),
        sess_options=options,
        providers=["CPUExecutionProvider"],
    )
    return ERASED_UPSCALE_SESSION


def upscale_erased_image(image, scale, session):
    """Executa Real-ESRGAN em blocos para limitar o pico de memória."""
    import numpy as np

    rgb = image.convert("RGB")
    width, height = rgb.size
    source = np.asarray(rgb, dtype=np.uint8)
    # Não aloca o quadro 4x inteiro: processa e grava diretamente no resultado final.
    output_width = width * scale
    output_height = height * scale
    output = Image.new("RGB", (output_width, output_height))
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name
    tile_size = 64
    overlap = 8

    for top in range(0, height, tile_size):
        bottom = min(top + tile_size, height)
        ext_top = max(0, top - overlap)
        ext_bottom = min(height, bottom + overlap)
        for left in range(0, width, tile_size):
            right = min(left + tile_size, width)
            ext_left = max(0, left - overlap)
            ext_right = min(width, right + overlap)
            tile = source[ext_top:ext_bottom, ext_left:ext_right]
            tensor = np.transpose(tile.astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
            predicted = session.run([output_name], {input_name: tensor})[0][0]
            predicted = np.clip(np.transpose(predicted, (1, 2, 0)), 0.0, 1.0)
            crop_top = (top - ext_top) * 4
            crop_bottom = crop_top + (bottom - top) * 4
            crop_left = (left - ext_left) * 4
            crop_right = crop_left + (right - left) * 4
            tile_result = Image.fromarray(
                (predicted[crop_top:crop_bottom, crop_left:crop_right] * 255.0)
                .round().astype(np.uint8),
                mode="RGB",
            )
            if scale == 2:
                tile_result = tile_result.resize(
                    (tile_result.width // 2, tile_result.height // 2),
                    Image.Resampling.LANCZOS,
                )
            output.paste(tile_result, (left * scale, top * scale))

    if "A" in image.getbands():
        alpha = image.getchannel("A").resize(
            (output_width, output_height), Image.Resampling.LANCZOS
        )
        output.putalpha(alpha)
    return output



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
        raise ValueError("Fonte não suportada. Use YouTube, SoundCloud, TikTok ou Instagram.")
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


@app.get("/ErasedBackend")
@app.get("/ErasedBackend/")
def erased_backend_index():
    return send_from_directory(ROOT / "ErasedBackend", "index.html")


@app.get("/ErasedBackend/<path:filename>")
def erased_backend_static(filename):
    return send_from_directory(ROOT / "ErasedBackend", filename)


@app.post("/api/erased/remove")
def erased_remove_background():
    global ERASED_MODEL_SESSION

    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione uma imagem para continuar."}), 400

    image_data = upload.stream.read(15 * 1024 * 1024 + 1)
    if not image_data:
        return jsonify({"error": "O arquivo enviado está vazio."}), 400
    if len(image_data) > 15 * 1024 * 1024:
        return jsonify({"error": "A imagem ultrapassa o limite de 15 MB."}), 413

    try:
        with Image.open(BytesIO(image_data)) as source:
            image_format = source.format
            width, height = source.size
            source.verify()
        if image_format not in ("PNG", "JPEG", "WEBP"):
            return jsonify({"error": "Formato não aceito. Envie PNG, JPG ou WEBP."}), 400
        if width * height > 25_000_000:
            return jsonify({"error": "A imagem possui resolução acima do limite de 25 megapixels."}), 400
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return jsonify({"error": "O arquivo enviado não é uma imagem válida."}), 400

    try:
        from rembg import new_session, remove

        # Uma sessão compartilhada evita baixar e carregar o modelo a cada imagem.
        # O lock também impede duas inferências pesadas simultâneas neste servidor.
        with ERASED_MODEL_LOCK:
            if ERASED_MODEL_SESSION is None:
                ERASED_MODEL_SESSION = new_session("isnet-general-use")
            output = remove(image_data, session=ERASED_MODEL_SESSION)

        with Image.open(BytesIO(output)) as result_image:
            result_image.load()
            if result_image.format != "PNG":
                normalized = BytesIO()
                result_image.convert("RGBA").save(normalized, format="PNG")
                output = normalized.getvalue()

        response = send_file(
            BytesIO(output),
            mimetype="image/png",
            as_attachment=True,
            download_name="imagem-sem-fundo.png",
        )
        response.headers["Cache-Control"] = "no-store"
        return response
    except ImportError:
        app.logger.exception("Dependência rembg indisponível")
        return jsonify({"error": "O mecanismo de remoção ainda não está instalado no servidor."}), 503
    except Exception:
        app.logger.exception("Falha na remoção de fundo")
        return jsonify({"error": "Não foi possível remover o fundo desta imagem. Tente outra imagem."}), 500


@app.post("/api/erased/upscale")
def erased_upscale_image():
    upload = request.files.get("image")
    if not upload or not upload.filename:
        return jsonify({"error": "Selecione uma imagem para continuar."}), 400

    try:
        scale = int(request.form.get("scale", "2"))
    except (TypeError, ValueError):
        return jsonify({"error": "Ampliação inválida. Escolha 2x ou 4x."}), 400
    if scale not in (2, 4):
        return jsonify({"error": "Ampliação inválida. Escolha 2x ou 4x."}), 400

    image_data = upload.stream.read(15 * 1024 * 1024 + 1)
    if not image_data:
        return jsonify({"error": "O arquivo enviado está vazio."}), 400
    if len(image_data) > 15 * 1024 * 1024:
        return jsonify({"error": "A imagem ultrapassa o limite de 15 MB."}), 413

    try:
        with Image.open(BytesIO(image_data)) as source:
            source.load()
            image = ImageOps.exif_transpose(source).copy()
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            image_format = source.format
        if image_format not in ("PNG", "JPEG", "WEBP"):
            return jsonify({"error": "Formato não aceito. Envie PNG, JPG ou WEBP."}), 400
        width, height = image.size
        if width * height > 500_000:
            return jsonify({"error": "Para proteger a memória do servidor, o limite temporário é de 500 mil pixels. Reduza a imagem e tente novamente."}), 400
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        return jsonify({"error": "O arquivo enviado não é uma imagem válida."}), 400

    try:
        with ERASED_UPSCALE_LOCK:
            session_model = load_erased_upscale_session()
            result_image = upscale_erased_image(image, scale, session_model)
        output = BytesIO()
        result_image.save(output, format="PNG", optimize=True)
        output.seek(0)
        response = send_file(
            output, mimetype="image/png", as_attachment=True,
            download_name=f"imagem-melhorada-{scale}x.png",
        )
        response.headers["Cache-Control"] = "no-store"
        return response
    except ImportError:
        app.logger.exception("ONNX Runtime indisponível para o Real-ESRGAN")
        return jsonify({"error": "O ONNX Runtime não está disponível no servidor."}), 503
    except Exception:
        app.logger.exception("Falha ao melhorar a qualidade da imagem")
        return jsonify({"error": "Não foi possível melhorar esta imagem. Tente uma imagem menor."}), 500


@app.get("/api/erased/health")
def erased_health():
    return jsonify({"status": "ok", "service": "Erased", "processor": "isnet-general-use"})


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
    ip = request.remote_addr or "unknown"
    now = time.time()
    attempts = [stamp for stamp in login_attempts.get(ip, []) if now - stamp < 900]
    if len(attempts) >= 5:
        return jsonify({"error": "Muitas tentativas. Aguarde 15 minutos."}), 429
    data = request.get_json(silent=True) or {}
    password = data.get("password", "")
    auth = load_admin_auth()
    if not auth or not isinstance(password, str):
        attempts.append(now)
        login_attempts[ip] = attempts
        return jsonify({"error": "Credenciais inválidas ou administrador não configurado."}), 401
    try:
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(auth["salt"]), int(auth["iterations"])).hex()
        valid = hmac.compare_digest(candidate, auth["password_hash"])
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        attempts.append(now)
        login_attempts[ip] = attempts
        return jsonify({"error": "Senha incorreta."}), 401
    login_attempts.pop(ip, None)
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
    if platform not in ("all", "youtube", "soundcloud"):
        return jsonify({"error": "Plataforma de pesquisa inválida."}), 400
    try:
        return jsonify({"results": search_media(query, platform=platform)})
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
