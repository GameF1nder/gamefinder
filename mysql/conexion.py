"""Configuración privada de MySQL y TLS verificado fuera de loopback."""
from urllib.parse import urlsplit, unquote
import ssl
import pymysql


class _DatabaseTLSContext(ssl.SSLContext):
    """Identidad explícita del servidor tras un proxy TCP, bajo una CA privada."""

    def wrap_socket(self, sock, server_side=False, do_handshake_on_connect=True,
                    suppress_ragged_eofs=True, server_hostname=None, session=None):
        return super().wrap_socket(
            sock, server_side=server_side,
            do_handshake_on_connect=do_handshake_on_connect,
            suppress_ragged_eofs=suppress_ragged_eofs,
            server_hostname=self.database_server_name, session=session)


def _proxy_tls(config):
    name = config['MYSQL_TLS_SERVER_NAME']
    ca = config.get('MYSQL_SSL_CA')
    if not ca or not isinstance(name, str) or not name.strip() or name != name.strip():
        raise ValueError('La identidad TLS explícita requiere un nombre y una CA de confianza')
    context = _DatabaseTLSContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    context.check_hostname = True
    context.load_verify_locations(cafile=ca)
    context.database_server_name = name
    return context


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
    if disabled and config.get('MYSQL_TLS_SERVER_NAME'):
        raise ValueError('La identidad TLS explícita requiere TLS activado')
    options.update(charset='utf8mb4', autocommit=False, connect_timeout=10,
                   read_timeout=30, write_timeout=30, local_infile=False,
                   cursorclass=pymysql.cursors.DictCursor,
                   init_command="SET time_zone = '+00:00'")
    if disabled:
        options['ssl_disabled'] = True
    elif config.get('MYSQL_TLS_SERVER_NAME'):
        # PyMySQL reemplaza un SSLContext si también recibe ssl_ca/ssl_verify_*.
        # El contexto ya exige cadena de confianza e identidad verificadas.
        options['ssl'] = _proxy_tls(config)
    else:
        options.update(ssl_verify_cert=True, ssl_verify_identity=True)
        if config.get('MYSQL_SSL_CA'):
            options['ssl_ca'] = config['MYSQL_SSL_CA']
    return pymysql.connect(**options)
