"""Extensión aditiva del esquema compartido por el usuario; nunca reemplaza tablas."""
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

from mysql.migracion import COLUMNS, VERSION, MigrationError

BASE = {
    'usuarios': {'id': 'char(24)', 'nombre': 'varchar(100)', 'correo': 'varchar(255)',
                 'contrasena_hash': 'varchar(255)', 'fecha_registro': 'datetime(3)'},
    'preferencias': {'usuario_id': 'char(24)', 'precio_min': 'decimal(10,2)', 'precio_max': 'decimal(10,2)'},
    'generos': {'id': 'int', 'nombre': 'varchar(100)'},
    'preferencias_generos': {'usuario_id': 'char(24)', 'genero_id': 'int'},
    'lista_deseados': {'usuario_id': 'char(24)', 'juego_id': 'char(24)', 'fecha_agregado': 'datetime(3)'},
}
ADDITIONS = {
    'usuarios': {'rol': "VARCHAR(32) NOT NULL DEFAULT 'usuario'", 'activo': 'BOOLEAN NOT NULL DEFAULT TRUE'},
    # NULL conserva asociaciones anteriores sin inventar un orden histórico.
    'preferencias_generos': {'posicion': 'SMALLINT UNSIGNED NULL'},
}
ADDITION_TYPES = {'rol': 'varchar(32)', 'activo': 'tinyint(1)', 'posicion': 'smallint unsigned'}


def source():
    directory = Path(__file__).parent
    sql = (directory / 'ampliacion_railway.sql').read_text()
    identity = sql + (directory / 'esquema_railway_base.sql').read_text() + json.dumps(ADDITIONS, sort_keys=True)
    return sql, hashlib.sha256(identity.encode()).hexdigest()


def inspect(connection):
    """Solo metadatos y conteos; no devuelve cuentas ni hashes."""
    with connection.cursor() as cursor:
        cursor.execute('SELECT TABLE_NAME, ENGINE, TABLE_COLLATION FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE()')
        tables = {row['TABLE_NAME']: row for row in cursor.fetchall()}
        if not set(BASE).issubset(tables):
            raise MigrationError('faltan_tablas_base_railway')
        if set(tables) - {*COLUMNS, 'migraciones_usuarios'}:
            raise MigrationError('tablas_sin_modelar_en_destino')
        cursor.execute('SELECT TABLE_NAME,COLUMN_NAME,COLUMN_TYPE,IS_NULLABLE,COLLATION_NAME,COLUMN_DEFAULT,EXTRA '
                       'FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE()')
        columns = {}
        for row in cursor.fetchall():
            columns.setdefault(row['TABLE_NAME'], {})[row['COLUMN_NAME']] = row
        for table, expected in BASE.items():
            actual = columns[table]
            if set(actual) - (set(expected) | set(ADDITIONS.get(table, {}))):
                raise MigrationError('columnas_sin_modelar_en_destino')
            if tables[table]['ENGINE'] != 'InnoDB' or tables[table]['TABLE_COLLATION'] != 'utf8mb4_0900_ai_ci':
                raise MigrationError('motor_o_collation_incompatible')
            for name, kind in expected.items():
                row = actual.get(name)
                if not row or row['COLUMN_TYPE'].lower() != kind or row['IS_NULLABLE'] != 'NO':
                    raise MigrationError('columnas_base_incompatibles')
                if kind.startswith(('char', 'varchar')) and row['COLLATION_NAME'] != 'utf8mb4_0900_ai_ci':
                    raise MigrationError('collation_columna_incompatible')
            for name in set(actual) - set(expected):
                row = actual[name]
                if row['COLUMN_TYPE'].lower() != ADDITION_TYPES[name]:
                    raise MigrationError('columna_adicional_incompatible')
                if row['IS_NULLABLE'] != ('YES' if name == 'posicion' else 'NO'):
                    raise MigrationError('columna_adicional_incompatible')
                if name in ('rol', 'activo') and str(row['COLUMN_DEFAULT']) != ('usuario' if name == 'rol' else '1'):
                    raise MigrationError('valor_predeterminado_incompatible')
            if 'auto_increment' not in actual.get('id', {}).get('EXTRA', '') and table == 'generos':
                raise MigrationError('generos_sin_autoincremento')
        cursor.execute('SELECT TABLE_NAME,INDEX_NAME,COLUMN_NAME,SEQ_IN_INDEX FROM information_schema.STATISTICS '
                       'WHERE TABLE_SCHEMA=DATABASE() AND NON_UNIQUE=0 ORDER BY TABLE_NAME,INDEX_NAME,SEQ_IN_INDEX')
        indexes = {}
        for row in cursor.fetchall():
            indexes.setdefault((row['TABLE_NAME'], row['INDEX_NAME']), []).append(row['COLUMN_NAME'])
        for table, keys in {
            'usuarios': {('id',), ('correo',)}, 'preferencias': {('usuario_id',)},
            'generos': {('id',), ('nombre',)}, 'preferencias_generos': {('usuario_id', 'genero_id')},
            'lista_deseados': {('usuario_id', 'juego_id')},
        }.items():
            if {tuple(v) for (t, _), v in indexes.items() if t == table} != keys:
                raise MigrationError('claves_unicas_incompatibles')
        cursor.execute('SELECT k.TABLE_NAME,k.COLUMN_NAME,k.REFERENCED_TABLE_NAME,k.REFERENCED_COLUMN_NAME,r.DELETE_RULE '
                       'FROM information_schema.KEY_COLUMN_USAGE k JOIN information_schema.REFERENTIAL_CONSTRAINTS r '
                       'ON k.CONSTRAINT_SCHEMA=r.CONSTRAINT_SCHEMA AND k.CONSTRAINT_NAME=r.CONSTRAINT_NAME AND k.TABLE_NAME=r.TABLE_NAME '
                       'WHERE k.TABLE_SCHEMA=DATABASE()')
        foreign = {(r['TABLE_NAME'], r['COLUMN_NAME'], r['REFERENCED_TABLE_NAME'], r['REFERENCED_COLUMN_NAME'], r['DELETE_RULE'])
                   for r in cursor.fetchall() if r['TABLE_NAME'] in BASE}
        if foreign != {
            ('preferencias','usuario_id','usuarios','id','CASCADE'),
            ('preferencias_generos','usuario_id','preferencias','usuario_id','CASCADE'),
            ('preferencias_generos','genero_id','generos','id','CASCADE'),
            ('lista_deseados','usuario_id','usuarios','id','CASCADE'),
        }:
            raise MigrationError('relaciones_base_incompatibles')
        cursor.execute('SELECT c.CHECK_CLAUSE,t.ENFORCED FROM information_schema.CHECK_CONSTRAINTS c '
                       'JOIN information_schema.TABLE_CONSTRAINTS t ON c.CONSTRAINT_SCHEMA=t.CONSTRAINT_SCHEMA '
                       'AND c.CONSTRAINT_NAME=t.CONSTRAINT_NAME WHERE t.TABLE_SCHEMA=DATABASE() AND t.TABLE_NAME=%s', ('preferencias',))
        checks = {re.sub(r'[\s`()]+', '', r['CHECK_CLAUSE']).lower() for r in cursor.fetchall() if r['ENFORCED'] == 'YES'}
        if checks != {'precio_min>=0', 'precio_max>=precio_min'}:
            raise MigrationError('restricciones_presupuesto_incompatibles')
        counts = {}
        for table in sorted(tables):
            cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
            counts[table] = cursor.fetchone()['n']
    return {'perfil': 'railway_existente_v1', 'filas': counts}, columns


def prepare(connection):
    # Bloqueo por sesión: DDL confirma automáticamente y no es una transacción.
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK(CONCAT('gf_migracion_', LEFT(SHA2(DATABASE(),256),40)),0) AS acquired")
        if cursor.fetchone()['acquired'] != 1:
            raise MigrationError('migracion_en_curso')
    try:
        report, columns = inspect(connection)
        sql, digest = source()
        statements = [s for s in sql.split(';') if s.strip()]
        with connection.cursor() as cursor:
            if 'migraciones_usuarios' in report['filas']:
                cursor.execute('SELECT estado,esquema_sha256 FROM migraciones_usuarios WHERE version=%s', (VERSION,))
                marker = cursor.fetchone()
                if not marker or marker['estado'] != 'preparado' or marker['esquema_sha256'] != digest:
                    raise MigrationError('esquema_incompatible_o_ya_aplicado')
            else:
                if set(report['filas']) != set(BASE) or any(set(columns[t]) != set(BASE[t]) for t in BASE):
                    raise MigrationError('ampliacion_preexistente_sin_identificar')
                cursor.execute(statements[-1])
                cursor.execute('INSERT INTO migraciones_usuarios (version,estado,esquema_sha256,resumen) VALUES (%s,%s,%s,%s)',
                               (VERSION, 'preparado', digest, json.dumps({'perfil': 'railway_existente_v1'})))
                connection.commit()
            for table, additions in ADDITIONS.items():
                for name, definition in additions.items():
                    if name not in columns[table]:
                        cursor.execute(f'ALTER TABLE `{table}` ADD COLUMN `{name}` {definition}')
            for statement in statements[:-1]:
                cursor.execute(statement)
        connection.commit()
        return inspect(connection)[0]
    finally:
        with connection.cursor() as cursor:
            cursor.execute("SELECT RELEASE_LOCK(CONCAT('gf_migracion_', LEFT(SHA2(DATABASE(),256),40)))")


def validate_payload(payload):
    """Rechaza pérdidas por límites y precisión, sin redondear ni inventar fechas."""
    for row in payload['usuarios']:
        if len(row[1]) > 100:
            raise MigrationError('nombre_excede_limite_railway')
    for table, index in (('usuarios', 4), ('lista_deseados', 2)):
        for row in payload[table]:
            date = row[index]
            if date is None or date.microsecond % 1000:
                raise MigrationError('fecha_incompatible_con_datetime3')
    for _, low, high in payload['preferencias']:
        for value in (low, high):
            amount = Decimal(str(value))
            if amount > Decimal('99999999.99') or amount != amount.quantize(Decimal('0.01')):
                raise MigrationError('importe_incompatible_con_decimal10_2')
