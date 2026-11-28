"""MySQL real local. Cada prueba crea y retira únicamente su propia base."""
import os
import uuid

import pytest

pymysql = pytest.importorskip('pymysql')
from dotenv import dotenv_values
from mysql.conexion import conectar
from mysql.migracion import create_schema, import_payload, prepare_snapshot, MigrationError
from pruebas_interfaz.test_preparacion_mysql import source


@pytest.fixture
def sql():
    path = os.getenv('MYSQL_TEST_ENV')
    if not path:
        pytest.skip('MYSQL_TEST_ENV requiere una configuración privada de MySQL local')
    config = dict(dotenv_values(path))
    if (config.get('MYSQL_HOST') not in ('localhost', '127.0.0.1', '::1')
            or config.get('MYSQL_PUBLIC_URL') or config.get('MYSQL_URL')
            or not config.get('MYSQL_DATABASE', '').startswith('gamefinder_test_')):
        pytest.fail('Las pruebas requieren un servidor local y una base de pruebas')
    admin = conectar(config)
    name = 'gamefinder_test_' + uuid.uuid4().hex
    with admin.cursor() as cursor:
        cursor.execute(f'CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_cs')
    connection = None
    try:
        connection = conectar({**config, 'MYSQL_DATABASE': name})
        yield connection
    finally:
        if connection:
            connection.close()
        with admin.cursor() as cursor:
            cursor.execute(f'DROP DATABASE `{name}`')
        admin.close()


def count(connection, table):
    with connection.cursor() as cursor:
        cursor.execute(f'SELECT COUNT(*) AS n FROM `{table}`')
        return cursor.fetchone()['n']


def test_importacion_real_conserva_datos_y_rechaza_repeticion(sql, source):
    create_schema(sql)
    create_schema(sql)
    payload, summary = prepare_snapshot(source)
    import_payload(sql, payload, summary)
    with sql.cursor() as cursor:
        cursor.execute('SELECT id,nombre,correo,contrasena_hash,rol,activo FROM usuarios')
        user = cursor.fetchone()
        assert user['id'] == str(source['usuarios'][0]['_id'])
        assert user['contrasena_hash'] == source['usuarios'][0]['contrasenaHash']
        assert user['rol'] == 'admin' and user['activo'] == 1
        cursor.execute('SELECT juego_id FROM lista_deseados WHERE usuario_id=%s', (user['id'],))
        assert cursor.fetchone()['juego_id'] == str(source['juegos'][0]['_id'])
        cursor.execute('SELECT puntaje FROM calificaciones')
        assert float(cursor.fetchone()['puntaje']) == 4.5
        cursor.execute('SELECT estado FROM migraciones_usuarios')
        assert cursor.fetchone()['estado'] == 'aplicado'
    with pytest.raises(MigrationError):
        import_payload(sql, payload, summary)
    assert count(sql, 'usuarios') == 1 and count(sql, 'calificaciones') == 1


def test_fallo_intermedio_revierte_y_permite_reintentar(sql, source):
    create_schema(sql)
    payload, summary = prepare_snapshot(source)
    correct = payload['calificaciones'][0]
    payload['calificaciones'][0] = (correct[0], 'f' * 24, *correct[2:])
    with pytest.raises(pymysql.IntegrityError):
        import_payload(sql, payload, summary)
    assert count(sql, 'usuarios') == 0
    assert count(sql, 'lista_deseados') == 0
    payload['calificaciones'][0] = correct
    import_payload(sql, payload, summary)
    assert count(sql, 'usuarios') == 1


def test_restricciones_unicidad_permisos_de_referencia_y_media_estrella(sql, source):
    create_schema(sql)
    payload, summary = prepare_snapshot(source)
    import_payload(sql, payload, summary)
    user = payload['usuarios'][0]
    with sql.cursor() as cursor:
        with pytest.raises(pymysql.IntegrityError):
            cursor.execute('INSERT INTO usuarios (id,nombre,correo,contrasena_hash) VALUES (%s,%s,%s,%s)',
                           ('a' * 24, 'Otro usuario sintético', user[2].upper(), user[3]))
        sql.rollback()
        with pytest.raises(pymysql.IntegrityError):
            cursor.execute('INSERT INTO lista_deseados (usuario_id,juego_id) VALUES (%s,%s)', ('f' * 24, 'e' * 24))
        sql.rollback()
        with pytest.raises(pymysql.MySQLError):
            cursor.execute('UPDATE calificaciones SET puntaje=4.3')
        sql.rollback()
    assert count(sql, 'usuarios') == 1


def test_reanuda_preparacion_ddl_incompleta(sql, monkeypatch, source):
    original = pymysql.cursors.DictCursor.execute
    def interrupted(cursor, query, args=None):
        if 'CREATE TABLE IF NOT EXISTS preferencias (' in query:
            raise RuntimeError('Fallo sintético de preparación')
        return original(cursor, query, args)
    with monkeypatch.context() as patch:
        patch.setattr(pymysql.cursors.DictCursor, 'execute', interrupted)
        with pytest.raises(RuntimeError):
            create_schema(sql)
    create_schema(sql)
    payload, summary = prepare_snapshot(source)
    import_payload(sql, payload, summary)
    assert count(sql, 'usuarios') == 1


def test_rechaza_un_esquema_ajeno_sin_modificarlo(sql):
    with sql.cursor() as cursor:
        cursor.execute('CREATE TABLE datos_ajenos (id INT PRIMARY KEY)')
        cursor.execute('INSERT INTO datos_ajenos VALUES (1)')
    sql.commit()
    with pytest.raises(MigrationError):
        create_schema(sql)
    assert count(sql, 'datos_ajenos') == 1


def test_conexion_externa_exige_tls(monkeypatch):
    calls = []
    monkeypatch.setattr(pymysql, 'connect', lambda **kwargs: calls.append(kwargs))
    config = {'MYSQL_HOST': 'mysql.example.com', 'MYSQL_DATABASE': 'destino',
              'MYSQL_USER': 'usuario_sintetico', 'MYSQL_PASSWORD': 'secreto-solo-de-prueba'}
    conectar(config)
    assert calls[0]['ssl_verify_cert'] and calls[0]['ssl_verify_identity']
    with pytest.raises(ValueError):
        conectar({**config, 'MYSQL_TLS': 'disabled'})


def test_mysql_real_con_ca_privada_e_identidad_explicita(sql):
    ca = os.getenv('MYSQL_TEST_SSL_CA')
    name = os.getenv('MYSQL_TEST_TLS_SERVER_NAME')
    if not ca or not name:
        pytest.skip('Se requiere CA local y nombre del certificado para verificar TLS real')
    values = dict(dotenv_values(os.environ['MYSQL_TEST_ENV']))
    database = sql.db.decode() if isinstance(sql.db, bytes) else sql.db
    connection = conectar({**values, 'MYSQL_DATABASE': database, 'MYSQL_TLS': 'required',
                          'MYSQL_SSL_CA': ca, 'MYSQL_TLS_SERVER_NAME': name})
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW SESSION STATUS LIKE 'Ssl_cipher'")
            assert cursor.fetchone()['Value']
            cursor.execute('SELECT DATABASE() AS base')
            assert cursor.fetchone()['base'] == database
    finally:
        connection.close()


def test_cli_audita_por_defecto_sin_conectar_a_mysql(source, monkeypatch, capsys):
    from scripts import migrar_usuarios_mysql as cli
    monkeypatch.setattr('sys.argv', ['migrar_usuarios_mysql'])
    monkeypatch.setattr(cli, 'read_snapshot', lambda config: source)
    def forbidden(config):
        raise AssertionError('La auditoría no debe conectar al destino')
    monkeypatch.setattr(cli, 'conectar', forbidden)
    assert cli.main() == 0
    output = capsys.readouterr().out
    assert 'auditoria' in output
    assert source['usuarios'][0]['correo'] not in output
    assert source['usuarios'][0]['contrasenaHash'] not in output


def test_cli_redacta_errores_de_conexion(source, monkeypatch, capsys):
    from scripts import migrar_usuarios_mysql as cli
    monkeypatch.setattr('sys.argv', ['migrar_usuarios_mysql', '--aplicar'])
    monkeypatch.setattr(cli, 'read_snapshot', lambda config: source)
    def offline(config):
        raise ValueError('valor-privado-sintetico')
    monkeypatch.setattr(cli, 'conectar', offline)
    assert cli.main() == 1
    output = capsys.readouterr().out
    assert 'ValueError' in output and 'valor-privado-sintetico' not in output
