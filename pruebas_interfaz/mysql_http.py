"""Base SQL local descartable del servidor React/HTTP. Nunca admite Railway."""
import os
import uuid
from pathlib import Path
from dotenv import dotenv_values
from mysql.conexion import conectar
from mysql.migracion import COLUMNS
from mysql.railway_existente import prepare


class SQLHTTPFixture:
    def __init__(self, path):
        values = {k:v for k,v in dotenv_values(path).items() if v}
        if (values.get('MYSQL_HOST') not in ('127.0.0.1','localhost','::1') or
                values.get('MYSQL_PUBLIC_URL') or values.get('MYSQL_URL') or
                not values.get('MYSQL_DATABASE','').startswith('gamefinder_test_')):
            raise RuntimeError('El servidor React requiere MySQL local y una base de pruebas')
        self.config = values
        self.name = 'gamefinder_test_http_' + uuid.uuid4().hex
        self.created = False

    def start(self):
        admin = conectar(self.config)
        try:
            with admin.cursor() as cursor:
                cursor.execute(f'CREATE DATABASE `{self.name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci')
            self.created = True
        finally:
            admin.close()
        try:
            connection = conectar({**self.config,'MYSQL_DATABASE':self.name})
            try:
                with connection.cursor() as cursor:
                    for statement in (Path(__file__).resolve().parents[1]/'mysql/esquema_railway_base.sql').read_text().split(';'):
                        if statement.strip():
                            cursor.execute(statement)
                connection.commit()
                prepare(connection)
            finally:
                connection.close()
            for key,value in self.config.items():
                os.environ[key] = value
            for key in ('MYSQL_PUBLIC_URL','MYSQL_URL','MYSQL_SSL_CA','MYSQL_TLS_SERVER_NAME'):
                os.environ[key] = self.config.get(key,'')
            os.environ['MYSQL_DATABASE'] = self.name
            os.environ['USERS_STORE'] = 'mysql'
        except Exception:
            self.close()
            raise

    def reset(self):
        if not self.created:
            raise RuntimeError('Fixture SQL no iniciada')
        connection = conectar({**self.config,'MYSQL_DATABASE':self.name})
        try:
            with connection.cursor() as cursor:
                for table in reversed(COLUMNS):
                    cursor.execute(f'DELETE FROM `{table}`')
            connection.commit()
        finally:
            connection.close()

    def close(self):
        if self.created:
            admin = conectar(self.config)
            try:
                with admin.cursor() as cursor:
                    cursor.execute(f'DROP DATABASE `{self.name}`')
                self.created = False
            finally:
                admin.close()
