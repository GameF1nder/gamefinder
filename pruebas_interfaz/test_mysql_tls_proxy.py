"""Handshakes TLS reales: CA privada e identidad MySQL tras un proxy TCP."""
import shutil
import socket
import ssl
import subprocess
import threading

import pytest

pymysql = pytest.importorskip('pymysql')
from mysql.conexion import conectar


@pytest.fixture(scope='module')
def certificates(tmp_path_factory):
    if not shutil.which('openssl'):
        pytest.skip('openssl es necesario para generar certificados sintéticos')
    directory = tmp_path_factory.mktemp('mysql-proxy-tls')
    def run(*args):
        subprocess.run(['openssl', *map(str,args)], check=True, capture_output=True)
    for ca in ('trusted','other'):
        run('req','-x509','-newkey','rsa:2048','-nodes','-days','1',
            '-subj','/CN=CA-sintetica-'+ca,'-keyout',directory/(ca+'.key'),'-out',directory/(ca+'.pem'))
    run('req','-new','-newkey','rsa:2048','-nodes','-subj','/CN=MySQL_Identidad_Sintetica',
        '-keyout',directory/'server.key','-out',directory/'server.csr')
    run('x509','-req','-days','1','-in',directory/'server.csr',
        '-CA',directory/'trusted.pem','-CAkey',directory/'trusted.key','-CAcreateserial','-out',directory/'server.pem')
    return directory


def context(config, monkeypatch):
    captured = {}
    def capture(**kwargs):
        captured.update(kwargs)
        return pymysql.connections.Connection(defer_connect=True, **kwargs)
    monkeypatch.setattr(pymysql,'connect',capture)
    connection = conectar(config)
    return connection.ctx, captured


def handshake(client_context, directory):
    server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_context.load_cert_chain(directory/'server.pem',directory/'server.key')
    client, server = socket.socketpair()
    client.settimeout(5)
    server.settimeout(5)
    def serve():
        try:
            with server_context.wrap_socket(server,server_side=True) as secured:
                secured.sendall(b'ok')
        except OSError:
            pass  # Los casos negativos rechazan deliberadamente el handshake.
        finally:
            server.close()
    thread = threading.Thread(target=serve,daemon=True)
    thread.start()
    try:
        with client_context.wrap_socket(client,server_hostname='proxy.example.com') as secured:
            assert secured.recv(2) == b'ok'
            return secured.getpeercert()
    finally:
        client.close()
        thread.join(timeout=6)
        assert not thread.is_alive()


def config(directory):
    return {'MYSQL_HOST':'proxy.example.com','MYSQL_PORT':'51404','MYSQL_DATABASE':'sintetica',
            'MYSQL_USER':'sintetico','MYSQL_PASSWORD':'solo-pruebas',
            'MYSQL_TLS':'required','MYSQL_SSL_CA':str(directory/'trusted.pem'),
            'MYSQL_TLS_SERVER_NAME':'MySQL_Identidad_Sintetica'}


def test_verifica_certificado_real_sin_cambiar_destino_tcp(certificates,monkeypatch):
    ctx, options = context(config(certificates),monkeypatch)
    assert options['host'] == 'proxy.example.com' and options['port'] == 51404
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    assert ctx.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert not any(key in options for key in ('ssl_ca','ssl_verify_cert','ssl_verify_identity'))
    assert handshake(ctx,certificates)['subject'][0][0][1] == 'MySQL_Identidad_Sintetica'


def test_rechaza_identidad_incorrecta_aunque_ca_sea_correcta(certificates,monkeypatch):
    values = {**config(certificates),'MYSQL_TLS_SERVER_NAME':'Otra_identidad'}
    ctx, _ = context(values,monkeypatch)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(ctx,certificates)


def test_rechaza_certificado_firmado_por_otra_ca(certificates,monkeypatch):
    values = {**config(certificates),'MYSQL_SSL_CA':str(certificates/'other.pem')}
    ctx, _ = context(values,monkeypatch)
    with pytest.raises(ssl.SSLCertVerificationError):
        handshake(ctx,certificates)


def test_no_cambia_identidad_sin_ca_explicita(certificates,monkeypatch):
    values = config(certificates)
    values.pop('MYSQL_SSL_CA')
    with pytest.raises(ValueError):
        conectar(values)


def test_no_admite_identidad_con_tls_desactivado(certificates):
    values = {**config(certificates),'MYSQL_HOST':'127.0.0.1','MYSQL_TLS':'disabled'}
    with pytest.raises(ValueError):
        conectar(values)
