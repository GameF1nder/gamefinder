"""Repositorio SQL de cuentas. Una transacción y conexión privada por operación.

PyMySQL corre en el threadpool, nunca bloquea el event loop de FastAPI.
Los documentos de salida conservan el contrato histórico (ObjectId/camelCase).
"""
import logging
import math
import os
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from bson import ObjectId
from dotenv import dotenv_values
from starlette.concurrency import run_in_threadpool
from app.personas import StoreConflict, StoreUnavailable, StoreValidation

logger = logging.getLogger('gamefinder')


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value is not None else None


def sql_date(value, millis=False):
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    if millis:
        value = value.replace(microsecond=(value.microsecond // 1000) * 1000)
    return value


def budget(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise StoreValidation('Presupuesto inválido')
    amount = Decimal(str(value))
    if not 0 <= amount <= Decimal('99999999.99') or amount != amount.quantize(Decimal('0.01')):
        raise StoreValidation('El presupuesto admite hasta 99.999.999,99 y dos decimales')
    return amount


def review_doc(row):
    if not row:
        return None
    return {'_id': ObjectId(row['id']), 'usuarioId': ObjectId(row['usuario_id']),
            'juegoId': ObjectId(row['juego_id']), 'puntaje': float(row['puntaje']),
            'comentario': row['comentario'], 'fecha': utc(row['fecha']), 'visible': bool(row['visible'])}


class SQLPersonas:
    def __init__(self):
        path = Path(__file__).resolve().parents[2] / '.env.mysql'
        self.config = {k: v for k, v in dotenv_values(path).items() if v}
        self.config.update(os.environ)

    async def _run(self, operation, *args):
        return await run_in_threadpool(self._execute, operation, args)

    @staticmethod
    def _rollback(connection):
        if connection:
            try:
                connection.rollback()
            except Exception as error:
                logger.error('MySQL rollback tipo=%s', type(error).__name__)

    def _execute(self, operation, args):
        import pymysql
        from mysql.conexion import conectar
        connection = None
        try:
            connection = conectar(self.config)
            with connection.cursor() as cursor:
                result = operation(cursor, *args)
            connection.commit()
            return result
        except (StoreValidation, StoreConflict):
            self._rollback(connection)
            raise
        except Exception as error:
            self._rollback(connection)
            code = error.args[0] if error.args and isinstance(error.args[0], int) else None
            if isinstance(error, pymysql.IntegrityError) and code == 1062:
                raise StoreConflict() from None
            if isinstance(error, pymysql.DataError) or code in (3819, 4025):
                raise StoreValidation('Los datos no cumplen los límites del almacenamiento') from None
            logger.error('MySQL operación=%s tipo=%s codigo=%s', operation.__name__, type(error).__name__, code)
            raise StoreUnavailable() from None
        finally:
            if connection:
                try:
                    connection.close()
                except Exception as error:
                    logger.error('MySQL cierre tipo=%s', type(error).__name__)

    def _user(self, cursor, uid=None, email=None, active=False):
        field, value = ('id', str(uid)) if uid is not None else ('correo', email)
        cursor.execute(f'SELECT * FROM usuarios WHERE {field}=%s' + (' AND activo=1' if active else ''), (value,))
        row = cursor.fetchone()
        if not row:
            return None
        uid = row['id']
        doc = {'_id': ObjectId(uid), 'nombre': row['nombre'], 'correo': row['correo'],
               'contrasenaHash': row['contrasena_hash'], 'fechaRegistro': utc(row['fecha_registro']),
               'rol': row['rol'], 'activo': bool(row['activo']), 'preferencias': None, 'listaDeseados': []}
        cursor.execute('SELECT precio_min,precio_max FROM preferencias WHERE usuario_id=%s', (uid,))
        prefs = cursor.fetchone()
        if prefs:
            doc['preferencias'] = {'precioMin': float(prefs['precio_min']), 'precioMax': float(prefs['precio_max'])}
            for table, column in (('generos', 'genero_id'), ('plataformas', 'plataforma_id')):
                cursor.execute(f'SELECT c.nombre FROM preferencias_{table} p JOIN {table} c ON c.id=p.{column} '
                               f'WHERE p.usuario_id=%s ORDER BY p.posicion IS NULL,p.posicion,c.id', (uid,))
                doc['preferencias'][table] = [r['nombre'] for r in cursor.fetchall()]
        cursor.execute('SELECT juego_id,fecha_agregado FROM lista_deseados WHERE usuario_id=%s ORDER BY fecha_agregado,juego_id', (uid,))
        doc['listaDeseados'] = [{'juegoId': ObjectId(r['juego_id']), 'fechaAgregado': utc(r['fecha_agregado'])} for r in cursor.fetchall()]
        return doc

    async def user(self, uid, active=False):
        return await self._run(self._user, uid, None, active)

    async def user_email(self, email, active=False):
        return await self._run(self._user, None, email, active)

    async def users(self, skip, limit):
        def operation(cursor):
            cursor.execute('SELECT id FROM usuarios ORDER BY id LIMIT %s OFFSET %s', (limit, skip))
            ids = [r['id'] for r in cursor.fetchall()]
            return [self._user(cursor, uid) for uid in ids]
        return await self._run(operation)

    def _preferences(self, cursor, uid, prefs):
        cursor.execute('DELETE FROM preferencias WHERE usuario_id=%s', (uid,))
        if prefs is None:
            return
        low, high = budget(prefs.get('precioMin', 0)), budget(prefs.get('precioMax', 999999))
        if low > high:
            raise StoreValidation('El presupuesto mínimo supera al máximo')
        cursor.execute('INSERT INTO preferencias (usuario_id,precio_min,precio_max) VALUES (%s,%s,%s)', (uid, low, high))
        for table, column in (('generos', 'genero_id'), ('plataformas', 'plataforma_id')):
            names = prefs.get(table, [])
            if not isinstance(names, list) or len(names) > 50:
                raise StoreValidation('Preferencias inválidas')
            ids = set()
            for position, name in enumerate(names):
                if not isinstance(name, str) or not name.strip() or len(name) > 100:
                    raise StoreValidation('Preferencias inválidas')
                cursor.execute(f'INSERT INTO {table} (nombre) VALUES (%s) ON DUPLICATE KEY UPDATE id=id', (name,))
                cursor.execute(f'SELECT id,nombre FROM {table} WHERE nombre=%s', (name,))
                catalog = cursor.fetchone()
                if catalog['nombre'] != name or catalog['id'] in ids:
                    raise StoreValidation('Hay preferencias repetidas o nombres equivalentes; revisa tu selección')
                ids.add(catalog['id'])
                cursor.execute(f'INSERT INTO preferencias_{table} (usuario_id,{column},posicion) VALUES (%s,%s,%s)',
                               (uid, catalog['id'], position))

    async def create_user(self, doc):
        def operation(cursor):
            uid = str(doc.get('_id') or ObjectId())
            name, email, hashed = doc['nombre'], doc['correo'], doc['contrasenaHash']
            if not name.strip() or len(name) > 100 or len(email) > 255:
                raise StoreValidation('El nombre o correo excede el límite permitido')
            if not re.fullmatch(r'\$2[aby]\$(?:0[4-9]|[12]\d|3[01])\$[./A-Za-z0-9]{53}', hashed):
                raise StoreValidation('El hash de contraseña debe ser bcrypt válido')
            cursor.execute('INSERT INTO usuarios (id,nombre,correo,contrasena_hash,fecha_registro,rol,activo) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                           (uid, name, email, hashed, sql_date(doc['fechaRegistro'], millis=True), doc.get('rol','usuario'), doc.get('activo',True)))
            self._preferences(cursor, uid, doc.get('preferencias'))
            return self._user(cursor, uid)
        return await self._run(operation)

    async def profile(self, uid, fields):
        def operation(cursor):
            uid_text = str(uid)
            cursor.execute('SELECT id FROM usuarios WHERE id=%s FOR UPDATE', (uid_text,))
            if not cursor.fetchone():
                return None
            name = fields['nombre']
            if not name.strip() or len(name) > 100:
                raise StoreValidation('Nombre inválido')
            cursor.execute('UPDATE usuarios SET nombre=%s WHERE id=%s', (name, uid_text))
            self._preferences(cursor, uid_text, fields.get('preferencias'))
            return self._user(cursor, uid_text)
        return await self._run(operation)

    async def deactivate(self, uid):
        def operation(cursor):
            cursor.execute('UPDATE usuarios SET activo=0 WHERE id=%s', (str(uid),))
            cursor.execute('DELETE FROM sesiones WHERE usuario_id=%s', (str(uid),))
        return await self._run(operation)

    async def delete_user(self, uid):
        def operation(cursor):
            # Las FK eliminan dependencias SQL; registros conserva su actor histórico.
            cursor.execute('DELETE FROM usuarios WHERE id=%s', (str(uid),))
        return await self._run(operation)

    async def add_desired(self, uid, gid, date):
        def operation(cursor):
            cursor.execute('SELECT id FROM usuarios WHERE id=%s FOR UPDATE', (str(uid),))
            if not cursor.fetchone():
                return False
            cursor.execute('SELECT 1 FROM lista_deseados WHERE usuario_id=%s AND juego_id=%s', (str(uid), str(gid)))
            if cursor.fetchone():
                return False
            cursor.execute('INSERT INTO lista_deseados (usuario_id,juego_id,fecha_agregado) VALUES (%s,%s,%s)',
                           (str(uid), str(gid), sql_date(date, millis=True)))
            return True
        return await self._run(operation)

    async def remove_desired(self, uid, gid):
        def operation(cursor):
            cursor.execute('SELECT id FROM usuarios WHERE id=%s FOR UPDATE', (str(uid),))
            exists = cursor.fetchone() is not None
            cursor.execute('DELETE FROM lista_deseados WHERE usuario_id=%s AND juego_id=%s', (str(uid), str(gid)))
            return exists, bool(cursor.rowcount)
        return await self._run(operation)

    async def remove_game_links(self, gid):
        def operation(cursor):
            cursor.execute('DELETE FROM calificaciones WHERE juego_id=%s', (str(gid),))
            cursor.execute('DELETE FROM lista_deseados WHERE juego_id=%s', (str(gid),))
        return await self._run(operation)

    async def create_session(self, doc):
        def operation(cursor):
            cursor.execute('SELECT id FROM usuarios WHERE id=%s AND activo=1 FOR UPDATE', (str(doc['usuarioId']),))
            if not cursor.fetchone():
                raise StoreConflict()
            # Limpieza acotada e indexada: MySQL no tiene el TTL de MongoDB.
            cursor.execute('DELETE FROM sesiones WHERE expira<=UTC_TIMESTAMP(6) LIMIT 1000')
            cursor.execute('INSERT INTO sesiones (id,usuario_id,expira) VALUES (%s,%s,%s)',
                           (doc['_id'], str(doc['usuarioId']), sql_date(doc['expira'])))
        return await self._run(operation)

    async def session(self, sid, uid):
        def operation(cursor):
            cursor.execute('SELECT id FROM sesiones WHERE id=%s AND usuario_id=%s AND expira>UTC_TIMESTAMP(6)', (sid, str(uid)))
            return {'_id': sid} if cursor.fetchone() else None
        return await self._run(operation)

    async def revoke_session(self, sid):
        def operation(cursor):
            cursor.execute('DELETE FROM sesiones WHERE id=%s', (sid,))
        return await self._run(operation)

    async def revoke_sessions(self, uid):
        def operation(cursor):
            cursor.execute('DELETE FROM sesiones WHERE usuario_id=%s', (str(uid),))
        return await self._run(operation)

    async def review(self, rid):
        def operation(cursor):
            cursor.execute('SELECT * FROM calificaciones WHERE id=%s', (str(rid),))
            return review_doc(cursor.fetchone())
        return await self._run(operation)

    async def own_review(self, uid, gid):
        def operation(cursor):
            cursor.execute('SELECT * FROM calificaciones WHERE usuario_id=%s AND juego_id=%s', (str(uid), str(gid)))
            return review_doc(cursor.fetchone())
        return await self._run(operation)

    async def create_review(self, doc):
        def operation(cursor):
            rid = str(doc.get('_id') or ObjectId())
            cursor.execute('INSERT INTO calificaciones (id,usuario_id,juego_id,puntaje,comentario,fecha,visible) VALUES (%s,%s,%s,%s,%s,%s,%s)',
                           (rid,str(doc['usuarioId']),str(doc['juegoId']),doc['puntaje'],doc.get('comentario'),sql_date(doc['fecha']),doc.get('visible',True)))
            return {**doc, '_id': ObjectId(rid)}
        return await self._run(operation)

    async def update_review(self, rid, uid, fields):
        def operation(cursor):
            allowed = {'puntaje':'puntaje','comentario':'comentario','fecha':'fecha','visible':'visible'}
            if not fields or set(fields) - set(allowed):
                raise StoreValidation('Campos de calificación inválidos')
            cursor.execute('SELECT id FROM calificaciones WHERE id=%s AND usuario_id=%s FOR UPDATE', (str(rid),str(uid)))
            if not cursor.fetchone():
                return False
            assignments = ','.join(f'{allowed[key]}=%s' for key in fields)
            values = [sql_date(v) if k == 'fecha' else v for k,v in fields.items()]
            cursor.execute(f'UPDATE calificaciones SET {assignments} WHERE id=%s AND usuario_id=%s', (*values,str(rid),str(uid)))
            return True
        return await self._run(operation)

    async def delete_review(self, rid, uid):
        def operation(cursor):
            cursor.execute('DELETE FROM calificaciones WHERE id=%s AND usuario_id=%s', (str(rid),str(uid)))
            return bool(cursor.rowcount)
        return await self._run(operation)

    async def game_reviews(self, gid, skip, limit):
        def operation(cursor):
            cursor.execute('SELECT * FROM calificaciones WHERE juego_id=%s AND visible=1 ORDER BY fecha DESC,id ASC LIMIT %s OFFSET %s', (str(gid),limit,skip))
            return [review_doc(row) for row in cursor.fetchall()]
        return await self._run(operation)

    async def user_reviews(self, uid, skip, limit):
        def operation(cursor):
            cursor.execute('SELECT * FROM calificaciones WHERE usuario_id=%s ORDER BY fecha DESC,id DESC LIMIT %s OFFSET %s', (str(uid),limit,skip))
            return [review_doc(row) for row in cursor.fetchall()]
        return await self._run(operation)

    async def user_summary(self, uid):
        def operation(cursor):
            cursor.execute('SELECT COUNT(*) AS total,AVG(puntaje) AS promedio FROM calificaciones WHERE usuario_id=%s', (str(uid),))
            stats = cursor.fetchone()
            cursor.execute('SELECT * FROM calificaciones WHERE usuario_id=%s ORDER BY fecha DESC,id DESC LIMIT 3', (str(uid),))
            return {'total':stats['total'],'promedio':float(stats['promedio']) if stats['promedio'] is not None else None,
                    'ultimas':[review_doc(row) for row in cursor.fetchall()]}
        return await self._run(operation)

    async def review_stats(self, ids=None, limit=None):
        def operation(cursor):
            if ids is not None and not ids:
                return []
            args = []
            query = 'SELECT juego_id,COUNT(*) AS total,AVG(puntaje) AS promedio FROM calificaciones WHERE visible=1'
            if ids is not None:
                query += ' AND juego_id IN (' + ','.join(['%s']*len(ids)) + ')'
                args.extend(map(str,ids))
            query += ' GROUP BY juego_id ORDER BY promedio DESC,juego_id'
            if limit is not None:
                query += ' LIMIT %s'
                args.append(limit)
            cursor.execute(query,args)
            return [{'_id':ObjectId(row['juego_id']),'total':row['total'],'promedio':float(row['promedio'])} for row in cursor.fetchall()]
        return await self._run(operation)

    async def audit(self, doc):
        def operation(cursor):
            uid = str(doc['usuarioId'])
            cursor.execute('SELECT id FROM usuarios WHERE id=%s', (uid,))
            existing = cursor.fetchone()
            cursor.execute('INSERT INTO registros (id,usuario_id,actor_original_id,accion,recurso,fecha) VALUES (%s,%s,%s,%s,%s,%s)',
                           (str(doc.get('_id') or ObjectId()),uid if existing else None,uid,doc['accion'],doc['recurso'],sql_date(doc['fecha'])))
        return await self._run(operation)

    async def audits(self, skip, limit):
        def operation(cursor):
            cursor.execute('SELECT * FROM registros ORDER BY fecha DESC,id DESC LIMIT %s OFFSET %s', (limit,skip))
            return [{'_id':ObjectId(r['id']),'usuarioId':ObjectId(r['actor_original_id']),
                     'accion':r['accion'],'recurso':r['recurso'],'fecha':utc(r['fecha'])} for r in cursor.fetchall()]
        return await self._run(operation)

    async def health(self):
        def operation(cursor):
            # Verifica tablas preparadas. El arranque nunca crea ni migra datos.
            from mysql.migracion import COLUMNS, VERSION
            for table, columns in COLUMNS.items():
                cursor.execute(f'SELECT {",".join(columns)} FROM `{table}` LIMIT 0')
            cursor.execute('SELECT estado FROM migraciones_usuarios WHERE version=%s', (VERSION,))
            if not cursor.fetchone():
                raise StoreUnavailable()
        return await self._run(operation)
