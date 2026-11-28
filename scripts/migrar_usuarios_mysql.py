"""Auditoría por defecto. Las escrituras SQL requieren una opción explícita."""
import argparse
import json
import os
import sys
from getpass import getpass
from pathlib import Path

from dotenv import dotenv_values
from pymongo import MongoClient

from mysql.conexion import conectar
from mysql.migracion import MigrationError, prepare_snapshot, create_schema, import_payload


def ask_phrase(confirm=False):
    if not sys.stdin.isatty():
        raise MigrationError('la_frase_requiere_terminal_interactiva')
    phrase = getpass('Frase privada del respaldo (mínimo 16 caracteres): ')
    if confirm and phrase != getpass('Repite la frase privada: '):
        raise MigrationError('las_frases_no_coinciden')
    return phrase


def read_snapshot(config):
    uri = config.get('MONGO_URL') or config.get('MONGODB_URI')
    if not uri:
        raise MigrationError('falta_configurar_origen_mongodb')
    with MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=5000) as client:
        database = client[config.get('MONGO_DB_NAME', 'GameFinder')]
        return {name: list(database[name].find({}, {'_id': 1} if name == 'juegos' else None))
                for name in ('usuarios', 'calificaciones', 'sesiones', 'registros', 'juegos')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', default='.env.mysql', help='Archivo privado con la configuración')
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--crear-esquema', action='store_true', help='Prepara tablas en una base vacía o reanuda su preparación')
    actions.add_argument('--aplicar', action='store_true', help='Importa en las tablas preparadas y vacías')
    actions.add_argument('--auditar-destino', action='store_true', help='Revisa el esquema Railway existente sin escribir')
    actions.add_argument('--adaptar-esquema-existente', action='store_true', help='Amplía las cinco tablas Railway reconocidas sin reemplazarlas')
    actions.add_argument('--respaldar', metavar='ARCHIVO', help='Lee MongoDB y crea un respaldo cifrado sin escribir en bases de datos')
    actions.add_argument('--verificar-respaldo', metavar='ARCHIVO', help='Descifra y valida un respaldo sin conectar a bases de datos')
    actions.add_argument('--aplicar-respaldo', metavar='ARCHIVO', help='Importa el respaldo en MySQL preparado y vacío; no vuelve a leer MongoDB')
    args = parser.parse_args()
    config = {key: value for file in (Path('.env'), Path(args.env_file))
              for key, value in dotenv_values(file).items() if value is not None and value != ''}
    config.update(os.environ)
    try:
        if args.respaldar:
            from mysql.respaldo import write_backup
            phrase = ask_phrase(confirm=True)
            snapshot = read_snapshot(config)
            result = write_backup(args.respaldar, snapshot, phrase, config.get('MONGO_DB_NAME', 'GameFinder'))
            print(json.dumps({'modo':'respaldado_y_verificado', **result}))
            return 0
        archived = None
        if args.verificar_respaldo or args.aplicar_respaldo:
            from mysql.respaldo import read_backup
            archived = read_backup(args.verificar_respaldo or args.aplicar_respaldo, ask_phrase())['snapshot']
            if args.verificar_respaldo:
                _, summary = prepare_snapshot(archived)
                print(json.dumps({'modo':'respaldo_verificado', **summary}))
                return 0
        if args.crear_esquema or args.auditar_destino or args.adaptar_esquema_existente:
            connection = conectar(config)
            try:
                from mysql.railway_existente import inspect, prepare
                if args.crear_esquema:
                    create_schema(connection)
                    result = {'modo': 'esquema_preparado'}
                elif args.auditar_destino:
                    result = {'modo': 'auditoria_destino', **inspect(connection)[0]}
                else:
                    result = {'modo': 'esquema_existente_adaptado', **prepare(connection)}
            finally:
                connection.close()
            print(json.dumps(result))
            return 0
        payload, summary = prepare_snapshot(archived if archived is not None else read_snapshot(config))
        if args.aplicar or args.aplicar_respaldo:
            connection = conectar(config)
            try:
                import_payload(connection, payload, summary)
            finally:
                connection.close()
        print(json.dumps({'modo': 'aplicado_desde_respaldo' if args.aplicar_respaldo else ('aplicado' if args.aplicar else 'auditoria'), **summary}))
        return 0
    except KeyboardInterrupt:
        print(json.dumps({'error':'operacion_cancelada'}))
        return 130
    except MigrationError as error:
        print(json.dumps({'error': str(error)}))
        return 1
    except Exception as error:
        code = error.args[0] if error.args and isinstance(error.args[0], int) else None
        print(json.dumps({'error': type(error).__name__, 'codigo': code}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
