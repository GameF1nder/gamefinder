"""Respaldo cifrado de documentos BSON, sin contraseñas en argumentos o archivos planos."""
import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

from bson import json_util
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from mysql.migracion import MigrationError, prepare_snapshot

MAGIC = b'GameFinderBackup\x00v1\x00'
AAD = b'GameFinder:usuarios:BSON:AES256GCM:Scrypt:v1'
MAX_BYTES = 256 * 1024 * 1024
JSON_OPTIONS = json_util.JSONOptions(json_mode=json_util.JSONMode.CANONICAL, tz_aware=True)


def _key(phrase, salt):
    if not isinstance(phrase, str) or len(phrase) < 16:
        raise MigrationError('la_frase_del_respaldo_requiere_16_caracteres')
    return Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(phrase.encode('utf-8'))


def _decode(data, phrase):
    offset = len(MAGIC)
    if len(data) > MAX_BYTES or len(data) < offset + 16 + 12 + 16 or not data.startswith(MAGIC):
        raise MigrationError('formato_de_respaldo_invalido')
    salt, nonce = data[offset:offset+16], data[offset+16:offset+28]
    key = _key(phrase, salt)
    try:
        raw = AESGCM(key).decrypt(nonce, data[offset+28:], AAD)
        document = json_util.loads(raw.decode('utf-8'), json_options=JSON_OPTIONS)
    except (InvalidTag, ValueError, UnicodeError):
        raise MigrationError('respaldo_invalido_o_frase_incorrecta') from None
    if (not isinstance(document, dict) or document.get('version') != 1 or
            not isinstance(document.get('snapshot'), dict) or
            not isinstance(document.get('database'), str) or
            not isinstance(document.get('created_at'), datetime)):
        raise MigrationError('contenido_de_respaldo_invalido')
    # Se valida el contenido antes de cualquier conexión al destino.
    prepare_snapshot(document['snapshot'])
    return document


def read_backup(path, phrase):
    with Path(path).expanduser().open('rb') as file:
        data = file.read(MAX_BYTES + 1)
    return _decode(data, phrase)


def write_backup(path, snapshot, phrase, database):
    _, summary = prepare_snapshot(snapshot)
    metadata = {'version':1, 'created_at':datetime.now(timezone.utc),
                'database':database, 'snapshot':snapshot}
    raw = json_util.dumps(metadata, json_options=JSON_OPTIONS, ensure_ascii=False).encode('utf-8')
    if len(raw) + len(MAGIC) + 44 > MAX_BYTES:
        raise MigrationError('respaldo_excede_limite_256_mib')
    salt, nonce = os.urandom(16), os.urandom(12)
    encrypted = MAGIC + salt + nonce + AESGCM(_key(phrase, salt)).encrypt(nonce, raw, AAD)
    target = Path(path).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    # Creación exclusiva: jamás sobrescribe otro respaldo.
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    fd = os.open(target, flags, 0o600)
    with os.fdopen(fd, 'wb') as file:
        file.write(encrypted)
        file.flush()
        os.fsync(file.fileno())
    verified = read_backup(target, phrase)
    if json_util.dumps(verified['snapshot'], json_options=JSON_OPTIONS) != json_util.dumps(snapshot, json_options=JSON_OPTIONS):
        raise MigrationError('verificacion_de_respaldo_fallida')
    return {'sha256':hashlib.sha256(encrypted).hexdigest(), **summary}
