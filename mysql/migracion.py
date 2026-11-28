"""Transformación validada e importación transaccional en un destino vacío."""
import json
import hashlib
import math
import re
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId

COLUMNS = {
    'usuarios': ('id', 'nombre', 'correo', 'contrasena_hash', 'fecha_registro', 'rol', 'activo'),
    'preferencias': ('usuario_id', 'precio_min', 'precio_max'),
    'generos': ('id', 'nombre'),
    'plataformas': ('id', 'nombre'),
    'preferencias_generos': ('usuario_id', 'genero_id', 'posicion'),
    'preferencias_plataformas': ('usuario_id', 'plataforma_id', 'posicion'),
    'lista_deseados': ('usuario_id', 'juego_id', 'fecha_agregado'),
    'calificaciones': ('id', 'usuario_id', 'juego_id', 'puntaje', 'comentario', 'fecha', 'visible'),
    'sesiones': ('id', 'usuario_id', 'expira'),
    'registros': ('id', 'usuario_id', 'actor_original_id', 'accion', 'recurso', 'fecha'),
}
VERSION = 'usuarios_relacionales_v1'


class MigrationError(ValueError):
    """Solo códigos de diagnóstico, sin valores personales ni credenciales."""


def identifier(value):
    if not ObjectId.is_valid(value):
        raise MigrationError('identificador_mongodb_invalido')
    return str(ObjectId(value))


def text(value, maximum, field):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise MigrationError(field + '_invalido')
    return value


def utc(value, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, datetime):
        raise MigrationError('fecha_invalida')
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def known_fields(doc, fields, collection):
    if not isinstance(doc, dict):
        raise MigrationError(collection + '_documento_invalido')
    if set(doc) - set(fields.split()):
        raise MigrationError(collection + '_campos_sin_modelar')


def prepare_snapshot(snapshot):
    payload = {table: [] for table in COLUMNS}
    users, emails = set(), set()
    catalog_names = {'generos': set(), 'plataformas': set()}
    relations = []
    referenced_games = set()
    for user in snapshot.get('usuarios', []):
        known_fields(user, '_id nombre correo contrasenaHash fechaRegistro preferencias listaDeseados rol activo', 'usuarios')
        uid = identifier(user['_id'])
        email = text(user.get('correo'), 254, 'correo')
        password_hash = text(user.get('contrasenaHash'), 255, 'hash')
        if not re.fullmatch(r'\$2[aby]\$(?:0[4-9]|[12]\d|3[01])\$[./A-Za-z0-9]{53}', password_hash):
            raise MigrationError('hash_bcrypt_invalido')
        if uid in users or email.lower() in emails:
            raise MigrationError('usuarios_duplicados')
        users.add(uid)
        emails.add(email.lower())
        active = user.get('activo', True)
        if not isinstance(active, bool):
            raise MigrationError('activo_invalido')
        payload['usuarios'].append((uid, text(user.get('nombre'), 255, 'nombre'), email,
            password_hash, utc(user.get('fechaRegistro')), text(user.get('rol', 'usuario'), 32, 'rol'), active))
        prefs = user.get('preferencias')
        if prefs is not None:
            known_fields(prefs, 'precioMin precioMax generos plataformas', 'preferencias')
            low, high = prefs.get('precioMin', 0), prefs.get('precioMax', 999999)
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in (low, high)) or not 0 <= low <= high:
                raise MigrationError('presupuesto_invalido')
            payload['preferencias'].append((uid, low, high))
            for category in ('generos', 'plataformas'):
                names = prefs.get(category, [])
                if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
                    raise MigrationError('preferencias_duplicadas_o_invalidas')
                if len(names) != len(set(names)):
                    raise MigrationError('preferencias_duplicadas_o_invalidas')
                for position, name in enumerate(names):
                    name = text(name, 100, category)
                    catalog_names[category].add(name)
                    relations.append((category, uid, name, position))
        desired = set()
        for wish in user.get('listaDeseados', []):
            known_fields(wish, 'juegoId fechaAgregado', 'deseados')
            gid = identifier(wish.get('juegoId'))
            if gid in desired:
                raise MigrationError('deseados_duplicados')
            desired.add(gid)
            referenced_games.add(gid)
            payload['lista_deseados'].append((uid, gid, utc(wish.get('fechaAgregado'))))
    category_ids = {}
    for category, names in catalog_names.items():
        category_ids[category] = {name: index for index, name in enumerate(sorted(names), 1)}
        payload[category] = [(index, name) for name, index in category_ids[category].items()]
    for category, uid, name, position in relations:
        payload['preferencias_' + category].append((uid, category_ids[category][name], position))
    reviewed, review_ids = set(), set()
    for review in snapshot.get('calificaciones', []):
        known_fields(review, '_id usuarioId juegoId puntaje comentario fecha visible', 'calificaciones')
        rid, uid, gid = identifier(review['_id']), identifier(review['usuarioId']), identifier(review['juegoId'])
        score = review.get('puntaje')
        if uid not in users:
            raise MigrationError('calificacion_sin_usuario')
        if (uid, gid) in reviewed or rid in review_ids:
            raise MigrationError('calificacion_duplicada')
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score) or not 0.5 <= score <= 5 or score * 2 != int(score * 2):
            raise MigrationError('puntaje_invalido')
        comment, visible = review.get('comentario'), review.get('visible', True)
        if (comment is not None and not isinstance(comment, str)) or not isinstance(visible, bool):
            raise MigrationError('calificacion_invalida')
        reviewed.add((uid, gid))
        review_ids.add(rid)
        referenced_games.add(gid)
        payload['calificaciones'].append((rid, uid, gid, score, comment, utc(review.get('fecha')), visible))
    session_ids = set()
    for session in snapshot.get('sesiones', []):
        known_fields(session, '_id usuarioId expira', 'sesiones')
        sid, uid = text(session.get('_id'), 128, 'sesion'), identifier(session['usuarioId'])
        if uid not in users or sid in session_ids or not sid.isascii():
            raise MigrationError('sesion_invalida')
        session_ids.add(sid)
        payload['sesiones'].append((sid, uid, utc(session.get('expira'), required=True)))
    for record in snapshot.get('registros', []):
        known_fields(record, '_id usuarioId accion recurso fecha', 'registros')
        actor = identifier(record['usuarioId'])
        payload['registros'].append((identifier(record['_id']), actor if actor in users else None, actor,
            text(record.get('accion'), 100, 'accion'), text(record.get('recurso'), 65535, 'recurso'), utc(record.get('fecha'))))
    existing = {identifier(game['_id']) for game in snapshot.get('juegos', [])}
    summary = {'filas': {table: len(rows) for table, rows in payload.items()},
               'referencias_juegos_ausentes': len(referenced_games - existing)}
    return payload, summary


def schema_source():
    sql = Path(__file__).with_name('esquema.sql').read_text()
    return sql, hashlib.sha256(sql.encode()).hexdigest()


def create_schema(connection):
    sql, digest = schema_source()
    statements = [statement for statement in sql.split(';') if statement.strip()]
    with connection.cursor() as cursor:
        cursor.execute('SHOW TABLES')
        tables = {next(iter(row.values())) for row in cursor.fetchall()}
        if tables:
            if not tables.issubset({*COLUMNS, 'migraciones_usuarios'}) or 'migraciones_usuarios' not in tables:
                raise MigrationError('esquema_ajeno_en_destino')
            cursor.execute('SELECT estado, esquema_sha256 FROM migraciones_usuarios WHERE version=%s', (VERSION,))
            marker = cursor.fetchone()
            if not marker or marker['estado'] != 'preparado' or marker['esquema_sha256'] != digest:
                raise MigrationError('esquema_incompatible_o_ya_aplicado')
            for table in tables - {'migraciones_usuarios'}:
                cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
                if cursor.fetchone()['n']:
                    raise MigrationError('esquema_contiene_datos')
        else:
            cursor.execute(statements[-1])
            cursor.execute('INSERT INTO migraciones_usuarios (version,estado,esquema_sha256,resumen) VALUES (%s,%s,%s,%s)',
                           (VERSION, 'preparado', digest, '{}'))
            connection.commit()
        for statement in statements[:-1]:
            cursor.execute(statement)
    connection.commit()


def import_payload(connection, payload, summary):
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(CONCAT('gf_migracion_', LEFT(SHA2(DATABASE(),256),40)), 0) AS acquired")
        if cursor.fetchone()['acquired'] != 1:
            raise MigrationError('migracion_en_curso')
    try:
        connection.begin()
        with connection.cursor() as cursor:
            cursor.execute('SELECT estado, esquema_sha256 FROM migraciones_usuarios WHERE version=%s FOR UPDATE', (VERSION,))
            marker = cursor.fetchone()
            from mysql.railway_existente import source as railway_source, validate_payload
            if not marker or marker['estado'] != 'preparado' or marker['esquema_sha256'] not in (schema_source()[1], railway_source()[1]):
                raise MigrationError('esquema_incompatible_o_ya_aplicado')
            if marker['esquema_sha256'] == railway_source()[1]:
                validate_payload(payload)
            for table in COLUMNS:
                cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
                if cursor.fetchone()['n']:
                    raise MigrationError('importacion_exige_tablas_vacias')
            for table, columns in COLUMNS.items():
                placeholders = ','.join(['%s'] * len(columns))
                sql = f'INSERT INTO `{table}` ({",".join(columns)}) VALUES ({placeholders})'
                for offset in range(0, len(payload[table]), 500):
                    cursor.executemany(sql, payload[table][offset:offset + 500])
                cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
                if cursor.fetchone()['n'] != len(payload[table]):
                    raise MigrationError('recuento_incorrecto')
            cursor.execute('UPDATE migraciones_usuarios SET estado=%s, aplicada_en=%s, resumen=%s WHERE version=%s',
                           ('aplicado', datetime.now(timezone.utc).replace(tzinfo=None), json.dumps(summary), VERSION))
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(CONCAT('gf_migracion_', LEFT(SHA2(DATABASE(),256),40)))")
