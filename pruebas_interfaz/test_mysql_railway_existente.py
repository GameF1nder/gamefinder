"""Esquema Railway facilitado por el usuario; pruebas aisladas en MySQL local."""
import copy
from pathlib import Path

import pytest

from mysql.migracion import COLUMNS, MigrationError, import_payload, prepare_snapshot
from mysql.railway_existente import inspect, prepare
from pruebas_interfaz.test_mysql_real import sql, count
from pruebas_interfaz.test_preparacion_mysql import source


@pytest.fixture
def railway(sql):
    text = Path('mysql/esquema_railway_base.sql').read_text()
    with sql.cursor() as cursor:
        for statement in text.split(';'):
            if statement.strip():
                cursor.execute(statement)
    sql.commit()
    return sql


def test_adapta_e_importa_sin_reemplazar_tablas(railway, source):
    before, _ = inspect(railway)
    assert len(before['filas']) == 5
    prepare(railway)
    prepare(railway)
    payload, summary = prepare_snapshot(source)
    import_payload(railway, payload, summary)
    with railway.cursor() as cursor:
        cursor.execute('SELECT nombre,contrasena_hash,rol,activo FROM usuarios')
        row = cursor.fetchone()
        assert row['nombre'] == source['usuarios'][0]['nombre']
        assert row['contrasena_hash'] == source['usuarios'][0]['contrasenaHash']
        assert row['rol'] == 'admin' and row['activo'] == 1
        cursor.execute('SELECT precio_min,precio_max FROM preferencias')
        assert str(cursor.fetchone()['precio_min']) == '1.00'
        cursor.execute('SELECT puntaje FROM calificaciones')
        assert str(cursor.fetchone()['puntaje']) == '4.5'
    assert set(inspect(railway)[0]['filas']) == {*COLUMNS, 'migraciones_usuarios'}
    with pytest.raises(MigrationError):
        prepare(railway)


def test_preserva_usuarios_y_relaciones_ya_presentes_y_no_los_sobrescribe(railway, source):
    user = source['usuarios'][0]
    uid = str(user['_id'])
    with railway.cursor() as cursor:
        cursor.execute('INSERT INTO usuarios (id,nombre,correo,contrasena_hash) VALUES (%s,%s,%s,%s)',
                       (uid,user['nombre'],user['correo'],user['contrasenaHash']))
        cursor.execute('INSERT INTO preferencias VALUES (%s,10,200)', (uid,))
        cursor.execute("INSERT INTO generos (nombre) VALUES ('RPG')")
        cursor.execute('INSERT INTO preferencias_generos VALUES (%s,LAST_INSERT_ID())', (uid,))
    railway.commit()
    prepare(railway)
    with railway.cursor() as cursor:
        cursor.execute('SELECT rol,activo FROM usuarios WHERE id=%s',(uid,))
        assert cursor.fetchone() == {'rol':'usuario','activo':1}
        cursor.execute('SELECT posicion FROM preferencias_generos')
        assert cursor.fetchone()['posicion'] is None
    payload, summary = prepare_snapshot(source)
    with pytest.raises(MigrationError, match='importacion_exige_tablas_vacias'):
        import_payload(railway, payload, summary)
    assert count(railway,'usuarios') == 1
    assert count(railway,'preferencias_generos') == 1


@pytest.mark.parametrize('defect', ['tipo','relacion','check','unico','tabla'])
def test_rechaza_destino_distinto_antes_de_ddl(railway, defect):
    with railway.cursor() as cursor:
        if defect == 'tipo': cursor.execute('ALTER TABLE usuarios MODIFY nombre VARCHAR(50) NOT NULL')
        if defect == 'relacion': cursor.execute('ALTER TABLE preferencias_generos DROP FOREIGN KEY preferencias_generos_ibfk_2')
        if defect == 'check': cursor.execute('ALTER TABLE preferencias DROP CHECK preferencias_chk_1')
        if defect == 'unico': cursor.execute('ALTER TABLE usuarios DROP INDEX correo')
        if defect == 'tabla': cursor.execute('CREATE TABLE datos_ajenos (id INT)')
    with pytest.raises(MigrationError):
        prepare(railway)
    with railway.cursor() as cursor:
        cursor.execute("SHOW COLUMNS FROM usuarios LIKE 'rol'")
        assert cursor.fetchone() is None
        cursor.execute("SHOW TABLES LIKE 'migraciones_usuarios'")
        assert cursor.fetchone() is None


@pytest.mark.parametrize('defect', ['nombre','fecha_ausente','precision_fecha','decimales','rango'])
def test_rechaza_perdidas_de_precision_antes_de_importar(railway, source, defect):
    prepare(railway)
    doc = copy.deepcopy(source)
    user = doc['usuarios'][0]
    if defect == 'nombre': user['nombre'] = 'a'*101
    if defect == 'fecha_ausente': user.pop('fechaRegistro')
    if defect == 'precision_fecha': user['fechaRegistro'] = user['fechaRegistro'].replace(microsecond=123456)
    if defect == 'decimales': user['preferencias']['precioMin'] = 1.001
    if defect == 'rango': user['preferencias']['precioMax'] = 100000000
    payload, summary = prepare_snapshot(doc)
    with pytest.raises(MigrationError):
        import_payload(railway, payload, summary)
    assert count(railway,'usuarios') == 0
    assert count(railway,'calificaciones') == 0


def test_colisiones_por_acentos_revierten_la_copia(railway, source):
    prepare(railway)
    source['usuarios'][0]['preferencias']['generos'] = ['Acción','Accion']
    payload, summary = prepare_snapshot(source)
    import pymysql
    with pytest.raises(pymysql.IntegrityError):
        import_payload(railway, payload, summary)
    assert count(railway,'usuarios') == 0
    assert count(railway,'generos') == 0


def test_reanuda_ddl_interrumpido(railway, monkeypatch):
    import pymysql
    original = pymysql.cursors.DictCursor.execute
    def interrupted(cursor, query, args=None):
        if query.startswith('ALTER TABLE `preferencias_generos`'):
            raise RuntimeError('Interrupción sintética')
        return original(cursor, query, args)
    with monkeypatch.context() as patch:
        patch.setattr(pymysql.cursors.DictCursor,'execute',interrupted)
        with pytest.raises(RuntimeError):
            prepare(railway)
    prepare(railway)
    report, columns = inspect(railway)
    assert 'posicion' in columns['preferencias_generos']
    assert 'sesiones' in report['filas']


def test_cli_audita_destino_sin_leer_mongo_ni_escribir(railway, monkeypatch, capsys):
    from scripts import migrar_usuarios_mysql as cli
    class Borrowed:
        def cursor(self): return railway.cursor()
        def close(self): pass
    monkeypatch.setattr('sys.argv',['migrar_usuarios_mysql','--auditar-destino'])
    monkeypatch.setattr(cli,'conectar',lambda config: Borrowed())
    def forbidden(config):
        raise AssertionError('No debe leer MongoDB para auditar SQL')
    monkeypatch.setattr(cli,'read_snapshot',forbidden)
    assert cli.main() == 0
    assert 'auditoria_destino' in capsys.readouterr().out
    assert len(inspect(railway)[0]['filas']) == 5


def test_relaciones_nuevas_y_medias_estrellas_se_exigen_en_sql(railway, source):
    import pymysql
    prepare(railway)
    payload, summary = prepare_snapshot(source)
    import_payload(railway,payload,summary)
    with railway.cursor() as cursor:
        with pytest.raises(pymysql.IntegrityError):
            cursor.execute('INSERT INTO preferencias_plataformas VALUES (%s,9999,0)', (payload['usuarios'][0][0],))
        railway.rollback()
        with pytest.raises(pymysql.MySQLError):
            cursor.execute('UPDATE calificaciones SET puntaje=4.3')
        railway.rollback()
    assert count(railway,'calificaciones') == 1
