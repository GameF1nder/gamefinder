"""Configuración privada de MySQL y TLS verificado fuera de loopback."""
from urllib.parse import urlsplit, unquote
import pymysql


def conectar(config):
    uri = config.get('MYSQL_PUBLIC_URL') or config.get('MYSQL_URL')
    if uri:
        parsed = urlsplit(uri)
        if parsed.scheme != 'mysql' or not parsed.hostname or parsed.query:
            raise ValueError('La URL MySQL debe indicar host, puerto y base, sin opciones de consulta')
        options = {'host': parsed.hostname, 'port': parsed.port or 3306,
                   'user': unquote(parsed.username or ''), 'password': unquote(parsed.password or ''),
                   'database': unquote(parsed.path.lstrip('/'))}
    else:
        options = {'host': config.get('MYSQL_HOST', ''), 'port': int(config.get('MYSQL_PORT') or 3306),
                   'user': config.get('MYSQL_USER', ''), 'password': config.get('MYSQL_PASSWORD', ''),
                   'database': config.get('MYSQL_DATABASE', '')}
    if not all(options[key] for key in ('host', 'user', 'password', 'database')):
        raise ValueError('Falta configurar la conexión privada de MySQL')
    disabled = config.get('MYSQL_TLS', 'required') == 'disabled'
    if disabled and options['host'] not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('La conexión sin TLS está reservada para MySQL local de pruebas')
    options.update(charset='utf8mb4', autocommit=False, connect_timeout=10,
                   read_timeout=30, write_timeout=30, local_infile=False,
                   cursorclass=pymysql.cursors.DictCursor,
                   init_command="SET time_zone = '+00:00'")
    if disabled:
        options['ssl_disabled'] = True
    else:
        options.update(ssl_verify_cert=True, ssl_verify_identity=True)
        if config.get('MYSQL_SSL_CA'):
            options['ssl_ca'] = config['MYSQL_SSL_CA']
    return pymysql.connect(**options)
