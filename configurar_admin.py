#!/usr/bin/env python3
"""Configura a senha administrativa do Abyssd.io sem armazenar a senha original."""
import getpass
import hashlib
import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance"
AUTH_FILE = INSTANCE / "admin_auth.json"
SESSION_KEY_FILE = INSTANCE / "session_secret"
ITERATIONS = 310_000


def main():
    INSTANCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    password = getpass.getpass("Cole a senha gerada: ")
    confirmation = getpass.getpass("Confirme a senha: ")
    if len(password) < 20:
        raise SystemExit("A senha precisa ter pelo menos 20 caracteres.")
    if password != confirmation:
        raise SystemExit("As senhas não conferem.")

    salt = secrets.token_bytes(32)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, ITERATIONS
    ).hex()
    data = {
        "algorithm": "pbkdf2_sha256",
        "iterations": ITERATIONS,
        "salt": salt.hex(),
        "password_hash": password_hash,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    AUTH_FILE.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    AUTH_FILE.chmod(0o600)

    if not SESSION_KEY_FILE.exists():
        SESSION_KEY_FILE.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        SESSION_KEY_FILE.chmod(0o600)

    print("\nSenha administrativa configurada.")
    print("A senha original não foi gravada. Apenas o hash e o salt foram armazenados.")
    print("Reinicie o servidor do Abyssd.io para aplicar a configuração, se ele já estiver ativo.")


if __name__ == "__main__":
    main()
