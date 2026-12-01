#!/usr/bin/env python3
"""Gera e configura automaticamente a senha administrativa do Abyssd.io."""

import hashlib
import json
import os
import secrets
import string
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance"
AUTH_FILE = INSTANCE / "admin_auth.json"
SESSION_KEY_FILE = INSTANCE / "session_secret"

PASSWORD_LENGTH = 32
PBKDF2_ITERATIONS = 310_000
ALPHABET = string.ascii_letters + string.digits + "!@#$%&*+-_"


def write_private_file(path: Path, content: str) -> None:
    """Grava um arquivo de configuração com permissão restrita."""
    temporary = path.with_name(path.name + ".tmp")
    try:
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    INSTANCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    INSTANCE.chmod(0o700)

    # Não troca uma senha existente sem uma ação explícita do administrador.
    if AUTH_FILE.exists():
        print("O administrador do Abyssd.io já está configurado.")
        print('Para trocar a senha, execute: python3 "configurar_admin.py"')
        return 1

    password = "".join(secrets.choice(ALPHABET) for _ in range(PASSWORD_LENGTH))
    salt = secrets.token_bytes(32)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    ).hex()

    auth_data = {
        "algorithm": "pbkdf2_sha256",
        "iterations": PBKDF2_ITERATIONS,
        "salt": salt.hex(),
        "password_hash": password_hash,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    # A chave da sessão é criada aqui para deixar a configuração completa.
    if not SESSION_KEY_FILE.exists():
        write_private_file(SESSION_KEY_FILE, secrets.token_urlsafe(48))
    else:
        SESSION_KEY_FILE.chmod(0o600)

    write_private_file(AUTH_FILE, json.dumps(auth_data, indent=2) + "\n")

    print("\n" + "=" * 58)
    print("ABYSSD.IO | SENHA ADMINISTRATIVA")
    print("=" * 58)
    print("\n" + password + "\n")
    print("Guarde esta senha. Ela será exibida somente nesta execução.")
    print("A senha original não foi salva. O servidor armazenou apenas")
    print("o hash PBKDF2 e o salt em instance/admin_auth.json.")
    print("\nAcesse: /abyssd/admin")
    print("=" * 58 + "\n")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except OSError as error:
        print(f"Erro ao configurar o administrador: {error}", file=sys.stderr)
        raise SystemExit(1)
