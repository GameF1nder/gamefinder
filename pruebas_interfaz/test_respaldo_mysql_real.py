"""Recuperación de una copia cifrada en MySQL real local y descartable."""
import json
import os

import bcrypt
from dotenv import dotenv_values

from mysql.conexion import conectar
from mysql.railway_existente import prepare
from mysql.respaldo import write_backup
from pruebas_interfaz.test_mysql_real import sql, count
from pruebas_interfaz.test_mysql_railway_existente import railway
from pruebas_interfaz.test_preparacion_mysql import source


def test_importa_archivo_cifrado_verificado_y_no_relee_mongo(railway,source,tmp_path,monkeypatch,capsys):
    from scripts import migrar_usuarios_mysql as cli
    prepare(railway)
    railway.commit()
    railway.autocommit(True)
    path=tmp_path/'cuentas.gfbak'
    phrase='Frase exclusiva de recuperacion sintetica 123!'
    write_backup(path,source,phrase,'origen_sintetico')
    monkeypatch.setattr('sys.argv',['migrar','--aplicar-respaldo',str(path)])
    monkeypatch.setattr(cli,'ask_phrase',lambda confirm=False:phrase)
    def forbidden(*args):
        raise AssertionError('La importación debe utilizar solamente el archivo respaldado')
    monkeypatch.setattr(cli,'read_snapshot',forbidden)
    values=dict(dotenv_values(os.environ['MYSQL_TEST_ENV']))
    database=railway.db.decode() if isinstance(railway.db,bytes) else railway.db
    monkeypatch.setattr(cli,'conectar',lambda config:conectar({**values,'MYSQL_DATABASE':database}))
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)['modo'] == 'aplicado_desde_respaldo'
    with railway.cursor() as cursor:
        cursor.execute('SELECT id,contrasena_hash FROM usuarios')
        user=cursor.fetchone()
        assert user['id'] == str(source['usuarios'][0]['_id'])
        assert user['contrasena_hash'] == source['usuarios'][0]['contrasenaHash']
        assert bcrypt.checkpw(b'ClaveSoloPruebas123!',user['contrasena_hash'].encode())
        cursor.execute('SELECT juego_id FROM lista_deseados')
        assert cursor.fetchone()['juego_id'] == str(source['juegos'][0]['_id'])
    assert count(railway,'calificaciones') == 1
    assert cli.main() == 1
    assert json.loads(capsys.readouterr().out)['error'] == 'esquema_incompatible_o_ya_aplicado'
    assert count(railway,'usuarios') == 1
