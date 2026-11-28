"""Respaldo cifrado con datos sintéticos; no requiere MongoDB ni Railway."""
import copy
import hashlib
import json

import pytest
from bson import ObjectId
from mysql.migracion import MigrationError, prepare_snapshot
from mysql.respaldo import MAGIC, read_backup, write_backup
from pruebas_interfaz.test_preparacion_mysql import source

PHRASE = 'Frase larga exclusiva de pruebas sinteticas 123!'


def test_cifra_y_verifica_bson_sin_mutar_origen(source,tmp_path):
    original=copy.deepcopy(source)
    path=tmp_path/'cuentas.gfbak'
    result=write_backup(path,source,PHRASE,'origen_sintetico')
    encoded=path.read_bytes()
    assert encoded.startswith(MAGIC)
    assert source['usuarios'][0]['correo'].encode() not in encoded
    assert source['usuarios'][0]['contrasenaHash'].encode() not in encoded
    assert source == original
    restored=read_backup(path,PHRASE)
    assert restored['database'] == 'origen_sintetico'
    assert restored['snapshot'] == source
    assert isinstance(restored['snapshot']['usuarios'][0]['_id'],ObjectId)
    assert result['filas']['usuarios'] == 1
    assert hashlib.sha256(encoded).hexdigest() == result['sha256']


def test_frase_incorrecta_y_alteracion_rechazan_archivo(source,tmp_path):
    path=tmp_path/'cuentas.gfbak'
    write_backup(path,source,PHRASE,'origen_sintetico')
    with pytest.raises(MigrationError,match='respaldo_invalido_o_frase_incorrecta'):
        read_backup(path,'Otra frase completamente distinta 123!')
    data=bytearray(path.read_bytes())
    data[-20] ^= 1
    path.write_bytes(data)
    with pytest.raises(MigrationError,match='respaldo_invalido_o_frase_incorrecta'):
        read_backup(path,PHRASE)


def test_no_sobrescribe_respaldo_ni_crea_archivo_con_frase_corta(source,tmp_path):
    path=tmp_path/'cuentas.gfbak'
    with pytest.raises(MigrationError):
        write_backup(path,source,'corta','origen_sintetico')
    assert not path.exists()
    write_backup(path,source,PHRASE,'origen_sintetico')
    before=path.read_bytes()
    with pytest.raises(FileExistsError):
        write_backup(path,source,PHRASE,'origen_sintetico')
    assert path.read_bytes() == before


def test_dos_copias_utilizan_salt_y_nonce_distintos(source,tmp_path):
    first,second=tmp_path/'uno.gfbak',tmp_path/'dos.gfbak'
    write_backup(first,source,PHRASE,'origen_sintetico')
    write_backup(second,source,PHRASE,'origen_sintetico')
    assert first.read_bytes() != second.read_bytes()
    assert read_backup(first,PHRASE)['snapshot'] == read_backup(second,PHRASE)['snapshot']


def test_rechaza_archivos_ajenos_y_truncados(tmp_path):
    path=tmp_path/'ajeno.gfbak'
    for content in (b'archivo ajeno',MAGIC+b'corto'):
        path.write_bytes(content)
        with pytest.raises(MigrationError,match='formato_de_respaldo_invalido'):
            read_backup(path,PHRASE)


def test_cli_respaldar_no_conecta_mysql_y_no_publica_datos(source,tmp_path,monkeypatch,capsys):
    from scripts import migrar_usuarios_mysql as cli
    path=tmp_path/'cli.gfbak'
    monkeypatch.setattr('sys.argv',['migrar','--respaldar',str(path)])
    monkeypatch.setattr(cli,'ask_phrase',lambda confirm=False: PHRASE)
    monkeypatch.setattr(cli,'read_snapshot',lambda config: source)
    def forbidden(*args):
        raise AssertionError('No debe conectar a MySQL para respaldar')
    monkeypatch.setattr(cli,'conectar',forbidden)
    assert cli.main() == 0
    output=capsys.readouterr().out
    assert json.loads(output)['modo'] == 'respaldado_y_verificado'
    assert source['usuarios'][0]['correo'] not in output and PHRASE not in output
    assert source['usuarios'][0]['contrasenaHash'] not in output


def test_cli_verificar_es_offline(source,tmp_path,monkeypatch,capsys):
    from scripts import migrar_usuarios_mysql as cli
    path=tmp_path/'offline.gfbak'
    write_backup(path,source,PHRASE,'origen_sintetico')
    monkeypatch.setattr('sys.argv',['migrar','--verificar-respaldo',str(path)])
    monkeypatch.setattr(cli,'ask_phrase',lambda confirm=False: PHRASE)
    def forbidden(*args):
        raise AssertionError('La verificación del archivo debe ser offline')
    monkeypatch.setattr(cli,'conectar',forbidden)
    monkeypatch.setattr(cli,'read_snapshot',forbidden)
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out)['modo'] == 'respaldo_verificado'


def test_cli_aplicar_respaldo_usa_copia_archivada_y_no_relee_mongo(source,tmp_path,monkeypatch,capsys):
    from scripts import migrar_usuarios_mysql as cli
    path=tmp_path/'aplicar.gfbak'
    write_backup(path,source,PHRASE,'origen_sintetico')
    monkeypatch.setattr('sys.argv',['migrar','--aplicar-respaldo',str(path)])
    monkeypatch.setattr(cli,'ask_phrase',lambda confirm=False: PHRASE)
    def forbidden(*args):
        raise AssertionError('No debe volver a leer MongoDB')
    monkeypatch.setattr(cli,'read_snapshot',forbidden)
    class Target:
        closed=False
        def close(self): self.closed=True
    target=Target()
    monkeypatch.setattr(cli,'conectar',lambda config:target)
    def apply(connection,payload,summary):
        assert connection is target
        assert payload == prepare_snapshot(source)[0]
        assert summary['filas']['usuarios'] == 1
    monkeypatch.setattr(cli,'import_payload',apply)
    assert cli.main() == 0 and target.closed
    assert json.loads(capsys.readouterr().out)['modo'] == 'aplicado_desde_respaldo'


def test_cli_rechaza_frase_incorrecta_antes_de_conectar_mysql(source,tmp_path,monkeypatch,capsys):
    from scripts import migrar_usuarios_mysql as cli
    path=tmp_path/'invalido.gfbak'
    write_backup(path,source,PHRASE,'origen_sintetico')
    monkeypatch.setattr('sys.argv',['migrar','--aplicar-respaldo',str(path)])
    monkeypatch.setattr(cli,'ask_phrase',lambda confirm=False:'Otra frase sin permiso 12345')
    def forbidden(*args):
        raise AssertionError('No debe conectar a bases de datos')
    monkeypatch.setattr(cli,'conectar',forbidden)
    monkeypatch.setattr(cli,'read_snapshot',forbidden)
    assert cli.main() == 1
    assert json.loads(capsys.readouterr().out)['error'] == 'respaldo_invalido_o_frase_incorrecta'


def test_frase_se_pide_oculta_y_con_confirmacion(monkeypatch):
    from scripts import migrar_usuarios_mysql as cli
    monkeypatch.setattr(cli.sys.stdin,'isatty',lambda:True)
    values=iter([PHRASE,PHRASE])
    monkeypatch.setattr(cli,'getpass',lambda prompt:next(values))
    assert cli.ask_phrase(confirm=True) == PHRASE
    values=iter([PHRASE,'otra'])
    monkeypatch.setattr(cli,'getpass',lambda prompt:next(values))
    with pytest.raises(MigrationError,match='las_frases_no_coinciden'):
        cli.ask_phrase(confirm=True)


def test_no_admite_frases_en_entrada_no_interactiva(monkeypatch):
    from scripts import migrar_usuarios_mysql as cli
    monkeypatch.setattr(cli.sys.stdin,'isatty',lambda:False)
    with pytest.raises(MigrationError,match='terminal_interactiva'):
        cli.ask_phrase()
