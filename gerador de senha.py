#!/usr/bin/env python3
"""Gera uma senha aleatória para a administração do Abyssd.io."""
import secrets
import string

LENGTH = 32
ALPHABET = string.ascii_letters + string.digits + "!@#$%&*+-_"
password = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))

print("\nSenha administrativa gerada:\n")
print(password)
print("\nGuarde essa senha em um local seguro. Ela não é salva por este programa.\n")
