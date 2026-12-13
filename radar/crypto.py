"""Versleuteling van je gegevens (AES-256-GCM met een sleutel uit je wachtwoord).

Hetzelfde formaat wordt in de web-app gebruikt (WebCrypto), zodat de app de bestanden kan
openen en je statussen versleuteld kan terugschrijven.
"""

from __future__ import annotations

import base64
import gzip
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ITERATIONS = 210_000


def _b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text)


def _key(password: str, salt: bytes, iterations: int) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=iterations)
    return kdf.derive(password.encode("utf-8"))


def encrypt_json(obj, password: str, compress: bool = True) -> dict:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if compress:
        raw = gzip.compress(raw, mtime=0)
    salt, iv = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt, ITERATIONS)).encrypt(iv, raw, None)
    return {
        "v": 1,
        "kdf": "PBKDF2-SHA256",
        "iter": ITERATIONS,
        "salt": _b64e(salt),
        "iv": _b64e(iv),
        "z": "gzip" if compress else "",
        "ct": _b64e(ct),
    }


def decrypt_json(envelope: dict, password: str):
    key = _key(password, _b64d(envelope["salt"]), int(envelope.get("iter", ITERATIONS)))
    raw = AESGCM(key).decrypt(_b64d(envelope["iv"]), _b64d(envelope["ct"]), None)
    if envelope.get("z") == "gzip":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))
